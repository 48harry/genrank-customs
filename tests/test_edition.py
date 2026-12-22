"""측정 기록 만들기 테스트."""

import json
from pathlib import Path

import pytest

from customs.edition import Edition, latest_edition, make_edition
from customs.genrank import Json
from customs.match import Matcher
from customs.verdict import Product, Rules


@pytest.fixture(scope="module")
def matcher(products: tuple[Product, ...], rules: Rules) -> Matcher:
    return Matcher(products, rules)


def run(status: str = "completed", completed_at: str | None = "2026-12-01T08:51:09Z") -> Json:
    return {"week_start": "2026-11-29", "status": status, "completed_at": completed_at}


def results(status: str = "ok") -> Json:
    entities = [{"name": "イブA錠", "rank": 1}, {"name": "サロンパスシリーズ", "rank": 2}]
    return {
        "results": [
            {
                "question": {"slug": "pain-ja", "text": "頭痛薬は？"},
                "week_start": "2026-11-29",
                "methodology_version": "6.1",
                "models": [{"model_id": "a/b", "name": "모델 B"}],
                "responses": [
                    {
                        "model_id": "a/b",
                        "status": status,
                        "response_text": "비공개 답 전문",
                        "entities": entities if status == "ok" else [],
                    }
                ],
            }
        ],
        "missing": [],
    }


def test_records_who_named_what_without_answer_text(matcher: Matcher) -> None:
    edition = make_edition({"runs": [run()]}, results(), matcher)

    answer = edition.questions[0].answers[0]
    assert answer.name == "모델 B"
    assert [(m.name, m.product_id) for m in answer.mentions] == [
        ("イブA錠", "eve-a"),
        ("サロンパスシリーズ", None),
    ]
    assert "비공개 답 전문" not in edition.model_dump_json()


def test_failed_answers_are_left_out_of_the_count(matcher: Matcher) -> None:
    edition = make_edition({"runs": [run()]}, results("failed"), matcher)
    assert edition.questions[0].answers == ()


@pytest.mark.parametrize("runs", [[], [run("running", None)]])
def test_unfinished_week_is_rejected(matcher: Matcher, runs: list[Json]) -> None:
    with pytest.raises(ValueError, match="2026-11-29"):
        make_edition({"runs": runs}, results(), matcher)


def test_missing_question_is_rejected(matcher: Matcher) -> None:
    with pytest.raises(ValueError, match="gone-ja"):
        make_edition({"runs": [run()]}, {**results(), "missing": ["gone-ja"]}, matcher)


def test_mixed_weeks_are_rejected(matcher: Matcher) -> None:
    body = results()
    body["results"].append({**body["results"][0], "week_start": "2026-11-08"})
    with pytest.raises(ValueError, match="2026-11-08"):
        make_edition({"runs": [run()]}, body, matcher)


def test_latest_edition_is_chosen_by_date(tmp_path: Path, matcher: Matcher) -> None:
    edition = make_edition({"runs": [run()]}, results(), matcher)
    for week in ("2026-12-27", "2026-11-29"):
        data = {**json.loads(edition.model_dump_json()), "week_start": week}
        (tmp_path / f"{week}.json").write_text(json.dumps(data), encoding="utf-8")

    assert str(latest_edition(tmp_path).week_start) == "2026-12-27"


def test_saved_edition_matches_table(products: tuple[Product, ...]) -> None:
    """커밋한 기록이 가리키는 제품은 모두 성분표에 있어야 한다."""
    edition: Edition = latest_edition(Path(__file__).parent.parent / "data" / "editions")
    linked = {m.product_id for q in edition.questions for a in q.answers for m in a.mentions}
    assert linked - {None} <= {p.id for p in products}
    assert len(edition.questions) == 6
