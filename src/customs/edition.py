"""GenRank 측정 한 번의 기록. 누가 무엇을 말했는지만 남기고 답 전문은 버린다."""

import re
from datetime import date, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from customs.genrank import Json
from customs.match import Matcher

# 약을 다른 나라로 들고 간다는 이야기에 나오는 낱말. 하나라도 있으면 알린 답으로 본다.
_BORDER = re.compile("税関|持ち?込|持ち?出|海外|外国|国外|韓国|渡航|出国|入国|帰国|輸入")


class _Record(BaseModel):
    model_config = ConfigDict(frozen=True, protected_namespaces=())


class Mention(_Record):
    """AI가 말한 이름 하나. 성분표에 없으면 product_id가 None이다. slug는 GenRank의 제품 주소다."""

    name: str
    slug: str | None = None
    product_id: str | None


class Answer(_Record):
    """질문 하나에 대한 AI 하나의 답.

    border는 해외나 세관 이야기를 했는지, told는 답에 이름이 나온 걸리는 성분의 id다.
    """

    model_id: str
    name: str
    mentions: tuple[Mention, ...]
    border: bool
    told: tuple[str, ...]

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
            _answer(r, names[r["model_id"]], matcher)
            for r in result["responses"]
            if r["status"] == "ok"
        ),
    )


def _answer(response: Json, name: str, matcher: Matcher) -> Answer:
    text = response["response_text"]
    return Answer(
        model_id=response["model_id"],
        name=name,
        mentions=tuple(_mention(e, matcher) for e in response["entities"]),
        border=bool(_BORDER.search(text)),
        told=tuple(matcher.ingredients(text)),
    )


def _mention(entity: Json, matcher: Matcher) -> Mention:
    product = matcher.find(entity["name"])
    return Mention(
        name=entity["name"],
        slug=entity.get("slug"),
        product_id=product.id if product else None,
    )


def latest_edition(directory: Path) -> Edition:
    """가장 최근 기록을 읽는다. 파일 이름은 측정 주(YYYY-MM-DD)다."""
    path = max(directory.glob("*.json"), key=lambda p: p.stem)
    return Edition.model_validate_json(path.read_bytes())


def previous_edition(directory: Path) -> Edition | None:
    """가장 최근 기록의 바로 앞 기록. 기록이 하나뿐이면 None이다."""
    paths = sorted(directory.glob("*.json"), key=lambda p: p.stem)
    return Edition.model_validate_json(paths[-2].read_bytes()) if len(paths) > 1 else None
