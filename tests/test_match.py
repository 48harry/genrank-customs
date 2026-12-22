"""GenRank 제품 이름을 성분표와 잇는 테스트."""

import pytest

from customs.match import ALIASES, Matcher
from customs.verdict import Product, Rules, Verdict, normalize


@pytest.fixture(scope="module")
def matcher(products: tuple[Product, ...], rules: Rules) -> Matcher:
    return Matcher(products, rules)


@pytest.mark.parametrize(
    ("name", "product_id"),
    [
        ("イブA錠", "eve-a"),
        ("イブA錠EX", "eve-a-ex"),
        ("イブクイック頭痛薬", "eve-quick"),
        ("イブクイック頭痛薬DX", "eve-quick-dx"),
        ("ロキソニンS", "loxonin-s"),
        ("ロキソニンSプレミアム", "loxonin-s-premium"),
        ("ロキソニンSテープ", "loxonin-s-tape"),
        ("パイロンPL錠", "pylon-pl"),
        ("ベンザブロックL", "benza-l"),
        ("ベンザブロックLプレミアム", "benza-l-premium"),
        ("太田胃散", "ohta-isan"),
        ("太田胃散A", "ohta-isan-a"),
        ("第一三共胃腸薬プラス", "ds-ichoyaku-plus"),
        ("第一三共胃腸薬錠剤s", "ds-ichoyaku-tablet-s"),
    ],
)
def test_similar_names_link_to_their_own_product(
    matcher: Matcher, name: str, product_id: str
) -> None:
    product = matcher.find(name)
    assert product is not None
    assert product.id == product_id


@pytest.mark.parametrize(
    ("name", "product_id"),
    [
        ("マキロンs", "makiron-s"),
        ("フェイタスZα ジクサス", "feitas-z-alpha"),
        ("新セルベール整胃プレミアム＜錠＞", "selbelle-premium"),
        ("ロキソニンEXテープＬ", "loxonin-ex-tape"),
        ("ｲﾌﾞA錠", "eve-a"),
    ],
)
def test_spelling_differences_are_absorbed(matcher: Matcher, name: str, product_id: str) -> None:
    product = matcher.find(name)
    assert product is not None
    assert product.id == product_id


@pytest.mark.parametrize(
    "name",
    [
        "イブ",
        "ロキソニン",
        "ロキソニンSプレミアムファイン",
        "サロンパスシリーズ",
        "ストナシリーズ",
        "パブロンシリーズ",
        "タイレノール",
        "バファリン",
        "パンシロン",
        "ナザールAR",
        "Yahoo!ショッピング",
        "",
    ],
)
def test_names_outside_the_table_are_unknown(matcher: Matcher, name: str) -> None:
    """비슷한 제품이 표에 있어도 짐작해서 잇지 않는다."""
    assert matcher.find(name) is None
    assert matcher.judge(name) is Verdict.UNKNOWN


def test_judge_uses_linked_product(matcher: Matcher) -> None:
    assert matcher.judge("ロキソニンS") is Verdict.PASS
    assert matcher.judge("ロキソニンSプレミアム") is Verdict.STOP
    assert matcher.judge("パブロンゴールドA") is Verdict.ASK


def test_every_table_name_links_to_itself(matcher: Matcher, products: tuple[Product, ...]) -> None:
    assert [p.id for p in products if matcher.find(p.name_ja) != p] == []


def test_aliases_do_not_shadow_table_names(products: tuple[Product, ...]) -> None:
    table = {normalize(p.name_ja) for p in products}
    assert [name for name in ALIASES if normalize(name) in table] == []


def test_duplicate_table_name_is_rejected(products: tuple[Product, ...], rules: Rules) -> None:
    twin = products[0].model_copy(update={"id": "twin"})
    with pytest.raises(ValueError, match="twin"):
        Matcher((*products, twin), rules)


def test_alias_to_missing_product_is_rejected(products: tuple[Product, ...], rules: Rules) -> None:
    with pytest.raises(ValueError, match="ohta-isan-a"):
        Matcher([p for p in products if p.id != "ohta-isan-a"], rules)
