"""Jinja2로 정적 HTML을 만든다. 실행: python -m customs.build"""

import hashlib
import logging
import shutil
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from customs.edition import Answer, Edition, QuestionRecord, latest_edition
from customs.verdict import (
    Catalog,
    ControlledIngredient,
    Ingredient,
    Product,
    Rules,
    Verdict,
    find_controlled,
    judge,
    load_catalog,
    load_rules,
    normalize,
)

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
# 질문 페이지의 주소 모양을 확인하지 못해 첫 페이지로 잇는다. docs/api-check.md를 본다.
GENRANK_URL = "https://www.genrank.com/"
HEADLINE_QUESTION = "health-otc-best-pain-relief-ja"
HEADLINE_PREFIX = "eve-"
# 첫 화면 X선을 지나가는 상자 수와 그 가운데 걸리는 상자의 자리
BELT_SIZE = 6
BELT_STAR = 4

LABELS = {
    Verdict.STOP: "두고 오세요",
    Verdict.ASK: "세관에 먼저 물어보세요",
    Verdict.UNKNOWN: "확인이 더 필요해요",
    Verdict.PASS: "걸리는 성분이 없어요",
}
SOURCE_LABELS = {
    "maker": "제조사 제품 설명",
    "pmda": "일본 의약품 기구(PMDA) 설명서",
    "third_party": "의약품 정보 사이트",
}
# 상자만 보면 헷갈리는 이름. 이 글자가 함께 든 약끼리 서로 보여 준다.
FAMILIES = (
    "イブ",
    "ロキソニン",
    "バファリン",
    "パブロン",
    "ルル",
    "ベンザブロック",
    "ストナ",
    "パイロン",
    "アレジオン",
    "太田胃散",
    "第一三共胃腸薬",
    "サロンパス",
    "フェイタス",
)
_BASIS_KO = (
    ("(1日量)", " (하루 분량)"),
    ("(1回量)", " (1회 분량)"),
    ("カプセル", "캡슐"),
    ("膏体", "약 바른 면 "),
    ("錠", "정"),
    ("粒", "알"),
    ("包", "포"),
)


@dataclass(frozen=True)
class Hit:
    """제품에서 걸린 성분과 그 근거."""

    ingredient: Ingredient
    rule: ControlledIngredient


@dataclass(frozen=True)
class Entry:
    """화면에 보일 제품 하나."""

    product: Product
    verdict: Verdict
    hits: tuple[Hit, ...]

    @property
    def label(self) -> str:
        """판정 문구."""
        return LABELS[self.verdict]

    @property
    def basis(self) -> str:
        """함량 기준량의 한국어 표기."""
        text = self.product.ingredients_basis or ""
        for before, after in _BASIS_KO:
            text = text.replace(before, after)
        return text

    @property
    def shape(self) -> str:
        """X선 그림에 그릴 내용물. 표에서 알 수 있는 것만 그린다."""
        if self.product.category == "patch":
            return "patch"
        basis = self.product.ingredients_basis or ""
        return "pills" if any(w in basis for w in ("錠", "カプセル", "粒")) else "plain"


@dataclass(frozen=True)
class Case:
    """첫 화면에 보일 사례."""

    product_id: str
    count: int
    total: int


@dataclass(frozen=True)
class Naming:
    """질문 하나에서 이 제품을 말한 AI."""

    label: str
    question: QuestionRecord
    answers: tuple[Answer, ...]


def headline_case(question: QuestionRecord, products: Mapping[str, Product]) -> Case:
    """이브 계열을 말한 AI를 세고, 가장 많이 나온 제품을 고른다.

    한 곳도 없으면 첫 문장이 틀리게 되므로 ValueError를 내 빌드를 멈춘다.
    """
    counts = {
        product_id: sum(a.named(product_id) for a in question.answers)
        for product_id in products
        if product_id.startswith(HEADLINE_PREFIX)
    }
    count = sum(any(a.named(i) for i in counts) for a in question.answers)
    if count == 0:
        raise ValueError("이브를 말한 AI가 없어 첫 화면 사례를 다시 골라야 한다")
    return Case(max(counts, key=lambda i: counts[i]), count, len(question.answers))


def similar_products(product: Product, products: Iterable[Product]) -> list[Product]:
    """이름이 비슷해 헷갈리기 쉬운 다른 제품."""
    name = normalize(product.name_ja)
    families = [f for f in map(normalize, FAMILIES) if f in name]
    return [
        p
        for p in products
        if p.id != product.id and any(f in normalize(p.name_ja) for f in families)
    ]


def content_version(directory: Path) -> str:
    """폴더 내용으로 만든 짧은 값. 파일이 바뀌면 주소도 바뀌어 옛 저장본을 쓰지 않는다."""
    digest = hashlib.sha256()
    for path in sorted(directory.iterdir()):
        digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()[:10]


def build_site(data_dir: Path, out_dir: Path) -> None:
    """자료를 읽어 사이트 전체를 다시 만든다."""
    rules = load_rules(data_dir / "rules.json")
    catalog = load_catalog(data_dir / "products.json")
    edition = latest_edition(data_dir / "editions")
    entries = {p.id: _entry(p, rules) for p in catalog.products}

    env = Environment(
        loader=FileSystemLoader(ROOT / "templates"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals.update(
        rules=rules,
        catalog=catalog,
        edition=edition,
        labels=LABELS,
        source_labels=SOURCE_LABELS,
        genrank_url=GENRANK_URL,
    )

    # 표에서 빠진 약의 옛 판정이 남지 않게 만든 폴더를 비우고 시작한다.
    for name in ("p", "static"):
        shutil.rmtree(out_dir / name, ignore_errors=True)
    version = content_version(ROOT / "static")
    env.globals["static"] = f"static/{version}/"
    shutil.copytree(ROOT / "static", out_dir / "static" / version)

    _write(out_dir / "index.html", _home(env, edition, entries, rules))
    for entry in entries.values():
        html = env.get_template("product.html").render(
            root="../../",
            entry=entry,
            namings=_namings(entry.product, catalog, edition),
            similar=[entries[p.id] for p in similar_products(entry.product, catalog.products)],
        )
        _write(out_dir / "p" / entry.product.id / "index.html", html)
    logger.info("페이지 %d개를 만들었다: %s", len(entries) + 1, out_dir)


def _entry(product: Product, rules: Rules) -> Entry:
    by_id = {c.id: c for c in rules.controlled_ingredients}
    hits = tuple(
        Hit(ingredient, by_id[found])
        for ingredient in product.ingredients
        for found in find_controlled(ingredient.name_ja, rules)
    )
    return Entry(product, judge(product, rules), hits)


def _home(env: Environment, edition: Edition, entries: Mapping[str, Entry], rules: Rules) -> str:
    question = next(q for q in edition.questions if q.slug == HEADLINE_QUESTION)
    case = headline_case(question, {i: e.product for i, e in entries.items()})
    return env.get_template("home.html").render(
        root="./",
        case=case,
        star=entries[case.product_id],
        belt=_belt(question, entries, case.product_id),
        question=question,
        entries=entries,
        groups=[(v, [e for e in entries.values() if e.verdict is v]) for v in LABELS],
        client=_client_data(edition, entries, rules),
    )


def _client_data(edition: Edition, entries: Mapping[str, Entry], rules: Rules) -> dict[str, object]:
    """가방이 브라우저에서 쓸 자료. 판정은 여기서 끝내고 브라우저는 다시 계산하지 않는다."""
    return {
        "labels": LABELS,
        "allowance": f"{rules.allowance.text_ko}만 들고 올 수 있다.",
        "ingredients": [
            {
                "id": c.id,
                "ko": c.name_ko,
                "names": [*c.name_ja, *c.name_en, c.name_ko],
                "law": c.law,
                "source": c.source_url,
                "verdict": c.verdict,
            }
            for c in rules.controlled_ingredients
        ],
        "products": {
            i: {
                "ja": e.product.name_ja,
                "ko": e.product.name_ko,
                "verdict": e.verdict,
                "basis": e.basis,
                "source": _source(e.product),
                "hits": [
                    {"id": h.rule.id, "ja": h.ingredient.name_ja, "amount": h.ingredient.amount}
                    for h in e.hits
                ],
                "others": _others(i, edition, entries) if e.verdict is Verdict.STOP else [],
            }
            for i, e in entries.items()
        },
    }


def _source(product: Product) -> dict[str, str] | None:
    if product.source_url is None or product.source_type is None:
        return None
    return {"url": product.source_url, "label": SOURCE_LABELS[product.source_type]}


def _others(product_id: str, edition: Edition, entries: Mapping[str, Entry]) -> list[str]:
    """이 약을 말한 답에 함께 나온 약 가운데 걸리는 성분이 없는 약. 많이 나온 것부터다."""
    together = Counter(
        m.product_id
        for question in edition.questions
        for answer in question.answers
        if answer.named(product_id)
        for m in answer.mentions
        if m.product_id and entries[m.product_id].verdict is Verdict.PASS
    )
    return sorted(together, key=lambda i: (-together[i], i))


def _belt(question: QuestionRecord, entries: Mapping[str, Entry], star: str) -> list[Entry]:
    """X선을 지나갈 상자. 같은 질문에 많이 나온 약부터 고르고 걸리는 상자를 끼운다."""
    named = {m.product_id for a in question.answers for m in a.mentions if m.product_id}
    others = sorted(named - {star}, key=lambda i: (-sum(a.named(i) for a in question.answers), i))[
        : BELT_SIZE - 1
    ]
    return [entries[i] for i in (*others[:BELT_STAR], star, *others[BELT_STAR:])]


def _namings(product: Product, catalog: Catalog, edition: Edition) -> list[Naming]:
    labels = {q.slug: q.label_ko for q in catalog.questions}
    found = [
        Naming(labels[q.slug], q, tuple(a for a in q.answers if a.named(product.id)))
        for q in edition.questions
    ]
    return [n for n in found if n.answers]


def _write(path: Path, html: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8", newline="\n")


if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    build_site(ROOT / "data", ROOT / "site")
