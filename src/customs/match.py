"""GenRank에 나온 제품 이름을 성분표의 제품과 잇는다.

GenRank의 slug는 일본어 이름에서 만든 값이라 성분표의 id와 맞지 않아 이름으로 잇는다.
비슷한 이름을 짐작해서 잇지 않는다. 판정이 다른 약이 이름 한두 글자만 다르기 때문이다.
"""

from collections.abc import Iterable

from customs.verdict import Product, Rules, Verdict, find_controlled, judge, normalize

# 같은 제품인데 GenRank의 표기가 성분표와 다른 것. 근거는 docs/api-check.md에 있다.
# 시리즈나 상표 전체를 가리키는 이름은 제품마다 성분이 달라 넣지 않는다.
ALIASES = {
    "パブロンSゴールドW": "pabron-s-gold-w",
    "パブロンゴールドA": "pabron-gold-a",
    "ペラックT錠": "pelac-t",
    "ストナリニZ": "stonarhini-z",
    "アレジオン眼薬": "alesion-eye",
    "太田胃散A": "ohta-isan-a",
    "新セルベール整胃プレミアム": "selbelle-premium",
    "新セルベール整胃プレミアム＜錠＞": "selbelle-premium",
    "第一三共胃腸薬プラス": "ds-ichoyaku-plus",
    "スクラート胃腸薬S（錠剤）": "sucrate-s",
    "ロキソニンEXテープＬ": "loxonin-ex-tape",
    "クロマイ-P軟膏": "chlomy-p",
}


class Matcher:
    """제품 이름으로 성분표를 찾고 판정한다."""

    def __init__(self, products: Iterable[Product], rules: Rules) -> None:
        self._rules = rules
        self._by_name: dict[str, Product] = {}
        by_id: dict[str, Product] = {}
        for product in products:
            by_id[product.id] = product
            self._add(product.name_ja, product)
        for name, product_id in ALIASES.items():
            if product_id not in by_id:
                raise ValueError(f"별칭 {name}이 가리키는 제품이 성분표에 없다: {product_id}")
            self._add(name, by_id[product_id])

    def _add(self, name: str, product: Product) -> None:
        other = self._by_name.setdefault(normalize(name), product)
        if other != product:
            raise ValueError(f"이름이 겹친다: {name} ({other.id}, {product.id})")

    def find(self, name: str) -> Product | None:
        """이름이 가리키는 제품을 찾는다. 표에 없으면 None이다."""
        return self._by_name.get(normalize(name))

    def ingredients(self, text: str) -> list[str]:
        """글에 이름이 나온 걸리는 성분의 id."""
        return find_controlled(text, self._rules)

    def judge(self, name: str) -> Verdict:
        """이름으로 판정한다. 표에 없으면 unknown이다."""
        product = self.find(name)
        return judge(product, self._rules) if product else Verdict.UNKNOWN
