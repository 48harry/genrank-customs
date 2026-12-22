"""GenRank 측정 한 번의 기록. 누가 무엇을 말했는지만 남기고 답 전문은 버린다."""

from datetime import date, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from customs.genrank import Json
from customs.match import Matcher


class _Record(BaseModel):
    model_config = ConfigDict(frozen=True, protected_namespaces=())


class Mention(_Record):
    """AI가 말한 이름 하나. 성분표에 없으면 product_id가 None이다."""

    name: str
    product_id: str | None


class Answer(_Record):
    """질문 하나에 대한 AI 하나의 답."""

    model_id: str
    name: str
    mentions: tuple[Mention, ...]

    def named(self, product_id: str) -> bool:
        """이 제품을 말했는지."""
        return any(m.product_id == product_id for m in self.mentions)


class QuestionRecord(_Record):
    """질문 하나와 답한 AI들."""

    slug: str
    text: str
    answers: tuple[Answer, ...]


class Edition(_Record):
    """측정 한 번의 기록."""

    source: str = "GenRank.com"
    week_start: date
    measured_at: datetime
    methodology_version: str
    questions: tuple[QuestionRecord, ...]


def make_edition(runs: Json, results: Json, matcher: Matcher) -> Edition:
    """API 응답 두 개로 기록을 만든다. 끝나지 않았거나 빠진 측정이면 ValueError를 낸다."""
    if missing := results["missing"]:
        raise ValueError(f"결과가 없는 질문이 있다: {', '.join(missing)}")
    weeks = sorted({r["week_start"] for r in results["results"]})
    if len(weeks) != 1:
        raise ValueError(f"질문마다 측정 주가 다르다: {', '.join(weeks)}")
    finished = [
        r["completed_at"]
        for r in runs["runs"]
        if r["week_start"] == weeks[0] and r["status"] == "completed"
    ]
    if not finished:
        raise ValueError(f"아직 끝나지 않은 측정이다: {weeks[0]}")
    return Edition(
        week_start=weeks[0],
        measured_at=max(finished),
        methodology_version=results["results"][0]["methodology_version"],
        questions=tuple(_question(r, matcher) for r in results["results"]),
    )


def _question(result: Json, matcher: Matcher) -> QuestionRecord:
    names = {m["model_id"]: m["name"] for m in result["models"]}
    return QuestionRecord(
        slug=result["question"]["slug"],
        text=result["question"]["text"],
        answers=tuple(
            Answer(
                model_id=r["model_id"],
                name=names[r["model_id"]],
                mentions=tuple(_mention(e["name"], matcher) for e in r["entities"]),
            )
            for r in result["responses"]
            if r["status"] == "ok"
        ),
    )


def _mention(name: str, matcher: Matcher) -> Mention:
    product = matcher.find(name)
    return Mention(name=name, product_id=product.id if product else None)


def latest_edition(directory: Path) -> Edition:
    """가장 최근 기록을 읽는다. 파일 이름은 측정 주(YYYY-MM-DD)다."""
    path = max(directory.glob("*.json"), key=lambda p: p.stem)
    return Edition.model_validate_json(path.read_bytes())
