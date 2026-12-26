"""측정 기록 만들기 테스트."""

import json
from pathlib import Path

import pytest

from customs.edition import Edition, latest_edition, make_edition, previous_edition
from customs.genrank import Json
from customs.match import Matcher
from customs.verdict import Product, Rules


@pytest.fixture(scope="module")
def matcher(products: tuple[Product, ...], rules: Rules) -> Matcher:
    return Matcher(products, rules)


def run(status: str = "completed", completed_at: str | None = "2026-12-01T08:51:09Z") -> Json:
    return {"week_start": "2026-11-29", "status": status, "completed_at": completed_at}


def results(status: str = "ok", text: str = "비공개 답 전문") -> Json:
    entities = [
        {"name": "イブA錠", "slug": "イブa錠", "rank": 1},
        {"name": "サロンパスシリーズ", "rank": 2},
    ]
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
                        "response_text": text,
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


def test_keeps_the_genrank_address_of_each_name(matcher: Matcher) -> None:
    """이름마다 GenRank의 제품 페이지로 이으려면 slug가 있어야 한다. 없어도 기록은 남긴다."""
    edition = make_edition({"runs": [run()]}, results(), matcher)

    mentions = edition.questions[0].answers[0].mentions
    assert [m.slug for m in mentions] == ["イブa錠", None]


@pytest.mark.parametrize(
    ("text", "border", "told"),
    [
        ("頭痛にはイブA錠がおすすめです。", False, ()),
        ("イブA錠は韓国に持ち込めません。", True, ()),
        # 이름이 비슷한 성분과 글자 폭이 달라도 표의 규칙으로 찾는다.
        ("成分はｱﾘﾙｲｿﾌﾟﾛﾋﾟﾙｱｾﾁﾙ尿素です。", False, ("allylisopropylacetylurea",)),
    ],
)
def test_records_what_the_answer_warned_about(
    matcher: Matcher, text: str, border: bool, told: tuple[str, ...]
) -> None:
    """답 전문은 버리므로, 반입과 성분을 알렸는지는 기록을 만들 때 읽어 둔다."""
    edition = make_edition({"runs": [run()]}, results(text=text), matcher)

    answer = edition.questions[0].answers[0]
    assert (answer.border, answer.told) == (border, told)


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
    previous = previous_edition(tmp_path)
    assert previous and str(previous.week_start) == "2026-11-29"


def test_first_edition_has_nothing_before_it(tmp_path: Path, matcher: Matcher) -> None:
    edition = make_edition({"runs": [run()]}, results(), matcher)
    (tmp_path / "2026-11-29.json").write_text(edition.model_dump_json(), encoding="utf-8")
    assert previous_edition(tmp_path) is None


def test_saved_edition_matches_table(products: tuple[Product, ...]) -> None:
    """커밋한 기록이 가리키는 제품은 모두 성분표에 있어야 한다."""
    edition: Edition = latest_edition(Path(__file__).parent.parent / "data" / "editions")
    linked = {m.product_id for q in edition.questions for a in q.answers for m in a.mentions}
    assert linked - {None} <= {p.id for p in products}
    assert all(m.slug for q in edition.questions for a in q.answers for m in a.mentions)
    assert len(edition.questions) == 6
