"""판정 테스트. 원본 표의 69개 전부와 성분 이름 겹침을 확인한다."""

from collections import Counter

import pytest

from customs.verdict import Product, Rules, Verdict, find_controlled, judge


def make(*ingredients: str, verdict: str = "pass", source_type: str | None = "maker") -> Product:
    return Product.model_validate(
        {
            "id": "sample",
            "name_ja": "見本",
            "name_ko": "견본",
            "category": "cold",
            "ingredients_basis": None,
            "reason_ko": "",
            "source_url": None,
            "checked_at": None,
            "discontinued": False,
            "note_ko": "",
            "ingredients": [{"name_ja": name, "amount": ""} for name in ingredients],
            "controlled": [],
            "verdict": verdict,
            "source_type": source_type,
        }
    )


def test_table_controlled_matches_ingredients(products: tuple[Product, ...], rules: Rules) -> None:
    """손으로 적은 controlled가 성분 이름에서 찾은 것과 같아야 한다."""
    wrong = {
        p.id: (p.controlled, found)
        for p in products
        if set(p.controlled)
        != (found := {c for i in p.ingredients for c in find_controlled(i.name_ja, rules)})
    }
    assert wrong == {}


def test_table_verdict_matches_judgement(products: tuple[Product, ...], rules: Rules) -> None:
    wrong = {p.id: (p.verdict, v) for p in products if (v := judge(p, rules)) != p.verdict}
    assert wrong == {}


def test_table_counts(products: tuple[Product, ...], rules: Rules) -> None:
    assert Counter(judge(p, rules) for p in products) == {
        Verdict.STOP: 6,
        Verdict.ASK: 13,
        Verdict.PASS: 31,
        Verdict.UNKNOWN: 19,
    }


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [
        ("loxonin-s", "loxonin-s-premium", ("pass", "stop")),
        ("pylon-pl", "pylon-pl-gold", ("pass", "ask")),
        ("bufferin-luna-j", "bufferin-premium", ("pass", "stop")),
        ("ds-ichoyaku-plus", "ds-ichoyaku-tablet-s", ("pass", "unknown")),
    ],
)
def test_similar_names_get_their_own_verdict(
    products: tuple[Product, ...], rules: Rules, left: str, right: str, expected: tuple[str, str]
) -> None:
    by_id = {p.id: p for p in products}
    assert (judge(by_id[left], rules), judge(by_id[right], rules)) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ジヒドロコデインリン酸塩", ["dihydrocodeine"]),
        ("コデインリン酸塩水和物", ["codeine"]),
        ("Dihydrocodeine Phosphate", ["dihydrocodeine"]),
        ("디히드로코데인인산염", ["dihydrocodeine"]),
        ("ジヒドロコデインリン酸塩、コデインリン酸塩", ["dihydrocodeine", "codeine"]),
        ("ｼﾞﾋﾄﾞﾛｺﾃﾞｲﾝﾘﾝ酸塩", ["dihydrocodeine"]),
        ("ジヒドロ\nコデイン リン酸塩", ["dihydrocodeine"]),
        ("アリルイソプロピルアセチル尿素", ["allylisopropylacetylurea"]),
        ("ブロムワレリル尿素", ["bromovalerylurea"]),
        ("デキストロメトルファン臭化水素酸塩水和物", ["dextromethorphan"]),
        ("アセトアミノフェン", []),
        ("", []),
    ],
)
def test_find_controlled(rules: Rules, text: str, expected: list[str]) -> None:
    assert find_controlled(text, rules) == expected


def test_removed_long_name_does_not_join_its_neighbours(rules: Rules) -> None:
    """긴 이름을 지운 자리의 앞뒤가 붙어 없는 성분이 생기면 안 된다."""
    assert find_controlled("コデジヒドロコデインイン", rules) == ["dihydrocodeine"]


def test_strictest_verdict_wins(rules: Rules) -> None:
    product = make("ジヒドロコデインリン酸塩", "アリルイソプロピルアセチル尿素")
    assert judge(product, rules) is Verdict.STOP


def test_controlled_ingredient_overrides_recorded_pass(rules: Rules) -> None:
    assert judge(make("コデインリン酸塩"), rules) is Verdict.ASK


@pytest.mark.parametrize(
    "product",
    [
        make(),
        make("ロラタジン", source_type="third_party"),
        make("ロラタジン", source_type=None),
        make("ロラタジン", verdict="unknown"),
        make("ロラタジン", verdict="stop"),
    ],
    ids=["성분 없음", "제삼자 자료", "출처 없음", "표가 확인 필요", "표의 금지 근거를 못 찾음"],
)
def test_nothing_found_is_not_pass_without_evidence(product: Product, rules: Rules) -> None:
    assert judge(product, rules) is Verdict.UNKNOWN
