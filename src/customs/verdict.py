"""성분에서 반입 판정을 계산한다. 원본은 data/의 products.json과 rules.json이다."""

import unicodedata
from datetime import date
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class Verdict(StrEnum):
    """화면에 보일 판정."""

    STOP = "stop"
    ASK = "ask"
    PASS = "pass"
    UNKNOWN = "unknown"


class _Record(BaseModel):
    model_config = ConfigDict(frozen=True)


class ControlledIngredient(_Record):
    """걸리는 성분 하나와 법령 근거."""

    id: str
    name_ko: str
    name_ja: tuple[str, ...] = Field(min_length=1)
    name_en: tuple[str, ...]
    law: str
    class_ko: str
    verdict: Verdict
    source_url: str

    @property
    def names(self) -> tuple[str, ...]:
        """글자를 맞춘 모든 이름."""
        return tuple(normalize(n) for n in (*self.name_ja, *self.name_en, self.name_ko))


class Allowance(_Record):
    """자가 사용으로 들고 올 수 있는 양."""

    text_ko: str
    source_urls: tuple[str, ...] = Field(min_length=1)


class Rules(_Record):
    """rules.json에서 판정과 화면에 쓰는 부분."""

    checked_at: date
    controlled_ingredients: tuple[ControlledIngredient, ...] = Field(min_length=1)
    allowance: Allowance
    caution_page: str
    disclaimer_ko: str
    open_questions: tuple[str, ...]


class Ingredient(_Record):
    """제품에 든 성분 하나."""

    name_ja: str
    amount: str | None = None


class Barcode(_Record):
    """상자 바코드 번호 하나. 포장 크기마다 번호가 다르다."""

    code: str
    pack: str
    source_url: str


class Product(_Record):
    """성분표의 제품 하나. verdict와 controlled는 손으로 적힌 값이다."""

    id: str
    name_ja: str
    name_ko: str
    category: str
    ingredients_basis: str | None
    ingredients: tuple[Ingredient, ...]
    controlled: tuple[str, ...]
    verdict: Verdict
    reason_ko: str
    source_url: str | None
    source_type: str | None
    checked_at: date | None
    discontinued: bool
    jan: tuple[Barcode, ...] = ()
    note_ko: str


class Question(_Record):
    """GenRank 질문과 화면에 쓸 한국어 이름."""

    slug: str
    label_ko: str


class Catalog(_Record):
    """products.json 전체."""

    checked_at: date
    questions: tuple[Question, ...]
    products: tuple[Product, ...]


# 전체 성분을 적었다고 볼 수 있는 출처. 제삼자 사이트만으로는 pass를 주지 않는다.
_OFFICIAL_SOURCES = frozenset({"maker", "pmda"})


def load_rules(path: Path) -> Rules:
    """판정 규칙을 읽는다."""
    return Rules.model_validate_json(path.read_bytes())


def load_catalog(path: Path) -> Catalog:
    """성분표 파일 전체를 읽는다."""
    return Catalog.model_validate_json(path.read_bytes())


def load_products(path: Path) -> tuple[Product, ...]:
    """성분표의 제품만 읽는다."""
    return load_catalog(path).products


def normalize(text: str) -> str:
    """글자 폭과 대소문자를 맞추고 공백과 줄바꿈을 뺀다."""
    return "".join(unicodedata.normalize("NFKC", text).split()).casefold()


def find_controlled(text: str, rules: Rules) -> list[str]:
    """글에서 걸리는 성분의 id를 규칙 순서대로 찾는다.

    コデイン은 ジヒドロコデイン 안에도 들어 있어서, 긴 이름부터 찾고 찾은 자리는 지운다.
    """
    rest = normalize(text)
    found: set[str] = set()
    names = [(name, c.id) for c in rules.controlled_ingredients for name in c.names]
    for name, ingredient_id in sorted(names, key=lambda pair: len(pair[0]), reverse=True):
        if name in rest:
            found.add(ingredient_id)
            # 앞뒤 글자가 붙어 다른 이름이 되지 않게 구분 글자를 남긴다.
            rest = rest.replace(name, "\n")
    return [c.id for c in rules.controlled_ingredients if c.id in found]


def judge(product: Product, rules: Rules) -> Verdict:
    """성분 이름에서 판정을 다시 계산한다.

    걸리는 성분이 있으면 표에 적힌 값과 상관없이 가장 엄한 판정을 쓴다. 하나도 없을 때는
    성분표가 빠짐없는지 이름만으로 알 수 없으므로, 표가 pass로 확인했고 공식 출처가 있을
    때만 pass다.
    """
    found = {c for i in product.ingredients for c in find_controlled(i.name_ja, rules)}
    verdicts = {c.verdict for c in rules.controlled_ingredients if c.id in found}
    for strict in (Verdict.STOP, Verdict.ASK):
        if strict in verdicts:
            return strict
    confirmed = (
        product.verdict is Verdict.PASS
        and bool(product.ingredients)
        and product.source_type in _OFFICIAL_SOURCES
    )
    return Verdict.PASS if confirmed else Verdict.UNKNOWN
