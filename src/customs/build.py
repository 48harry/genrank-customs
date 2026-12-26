"""Jinja2로 정적 HTML을 만든다. 실행: python -m customs.build"""

import argparse
import hashlib
import logging
import shutil
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from customs.edition import Answer, Edition, QuestionRecord, latest_edition
from customs.fonts import write_web_fonts
from customs.official import load_official_pages
from customs.photos import FOLDER, Photo, load_photos
from customs.share import Card, draw_card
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
# GitHub의 파일 화면은 영상을 재생하지 않아 README는 사이트에 함께 올린 영상으로 잇는다.
DEMO_VIDEO = ROOT / "video" / "세관-검색대-시연.mp4"
# 질문 페이지의 주소 모양을 확인하지 못해 첫 페이지로 잇는다. docs/api-check.md를 본다.
GENRANK_URL = "https://www.genrank.com/"
HEADLINE_QUESTION = "health-otc-best-pain-relief-ja"
HEADLINE_PREFIX = "eve-"
# 첫 화면에서 고르는 약 종류
KINDS = {
    "pain": "진통제",
    "cold": "감기약",
    "stomach": "위장약",
    "allergy": "알레르기약",
    "patch": "파스",
    "ointment": "연고",
}
# 상자에서 이름을 찾는 예시로 쓸 사진
EXAMPLE_PHOTO = "pabron-gold-a"
# 질문 페이지의 주소이자 짧은 이름
QUESTION_NAMES = {
    "health-otc-best-pain-relief-ja": "두통약",
    "cold-flu-medicines-ja": "감기약",
    "over-counter-medicines-family-medicine-cabinet-ja": "상비약",
    "allergy-medicines-ja": "알레르기약",
    "health-otc-best-digestive-ja": "위장약",
    "health-otc-best-pain-patch-ja": "파스",
}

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


@dataclass(frozen=True)
class Case:
    """첫 화면에 보일 사례."""

    product_id: str
    named: tuple[str, ...]
    total: int

    @property
    def count(self) -> int:
        """이 사례를 말한 AI 수."""
        return len(self.named)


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
    named = tuple(a.name for a in question.answers if any(a.named(i) for i in counts))
    if not named:
        raise ValueError("이브를 말한 AI가 없어 첫 화면 사례를 다시 골라야 한다")
    return Case(max(counts, key=lambda i: counts[i]), named, len(question.answers))


def by_verdict(answer: Answer, entries: Mapping[str, Entry]) -> list[tuple[Verdict, list[Entry]]]:
    """답에 나온 약을 판정별로 모은다. 한 답 안의 순서는 그대로 둔다."""
    named = [entries[m.product_id] for m in answer.mentions if m.product_id]
    groups = [(verdict, [e for e in named if e.verdict is verdict]) for verdict in LABELS]
    return [(verdict, found) for verdict, found in groups if found]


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
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        name = path.relative_to(directory).as_posix()
        digest.update(name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()[:10]


class _Site:
    """페이지를 쓰면서 검색용 파일에 넣을 주소를 모은다."""

    def __init__(self, env: Environment, out_dir: Path, url: str | None) -> None:
        self._env = env
        self._out = out_dir
        self._url = url.rstrip("/") + "/" if url else None
        self._pages: list[str] = []

    def write(self, path: str, template: str, card: Card, **context: object) -> None:
        """path는 앞뒤 / 없는 주소이고 첫 화면은 빈 글자다."""
        address = f"{quote(path)}/" if path else ""
        picture = f"og/{path or 'home'}.png"
        html = self._env.get_template(template).render(
            root="../" * len(path.split("/")) if path else "",
            page_url=self._url and self._url + address,
            picture_url=self._url and self._url + quote(picture),
            **context,
        )
        file = self._out / path / "index.html"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(html, encoding="utf-8", newline="\n")
        self._pages.append(address)
        # 그림은 절대 주소로만 부를 수 있어 배포 주소를 알 때만 만든다.
        if self._url:
            draw_card(card, self._out / picture)

    def write_missing(self) -> None:
        """없는 주소에서 GitHub Pages가 보여 줄 404.html을 쓴다.

        어느 깊이의 주소에서도 열려 링크가 절대 주소여야 하므로, 배포 주소를 알 때만 만든다.
        """
        file = self._out / "404.html"
        file.unlink(missing_ok=True)
        if self._url:
            html = self._env.get_template("missing.html").render(root=self._url, page_url=None)
            file.write_text(html, encoding="utf-8", newline="\n")

    def finish(self) -> int:
        """robots.txt와 sitemap.xml을 쓰고 페이지 수를 돌려준다."""
        robots = "User-agent: *\nAllow: /\n"
        sitemap = self._out / "sitemap.xml"
        sitemap.unlink(missing_ok=True)
        if self._url:
            robots += f"Sitemap: {self._url}sitemap.xml\n"
            urls = "".join(f"<url><loc>{self._url}{p}</loc></url>\n" for p in self._pages)
            sitemap.write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                f"{urls}</urlset>\n",
                encoding="utf-8",
                newline="\n",
            )
        (self._out / "robots.txt").write_text(robots, encoding="utf-8", newline="\n")
        return len(self._pages)


def build_site(data_dir: Path, out_dir: Path, site_url: str | None = None) -> None:
    """자료를 읽어 사이트 전체를 다시 만든다. site_url은 배포할 주소다."""
    rules = load_rules(data_dir / "rules.json")
    catalog = load_catalog(data_dir / "products.json")
    edition = latest_edition(data_dir / "editions")
    entries = {p.id: _entry(p, rules) for p in catalog.products}
    photos = {p.product_id: p for p in load_photos(data_dir / "photos.json")}
    if strangers := photos.keys() - entries.keys():
        raise ValueError(f"표에 없는 약의 사진이 있다: {sorted(strangers)}")
    official = {p.product_id: p for p in load_official_pages(data_dir / "official-pages.json")}
    if strangers := official.keys() - entries.keys():
        raise ValueError(f"표에 없는 약의 공식 페이지가 있다: {sorted(strangers)}")

    # 표에서 빠진 약의 옛 판정이 남지 않게 만든 폴더를 비우고 시작한다.
    for name in ("p", "q", "i", "og", "static"):
        shutil.rmtree(out_dir / name, ignore_errors=True)
    version = _write_static(catalog, rules, edition, photos.values(), out_dir / "static")
    shutil.copy(DEMO_VIDEO, out_dir / "demo.mp4")

    env = Environment(
        loader=FileSystemLoader(ROOT / "templates"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["by_verdict"] = by_verdict
    env.globals.update(
        static=f"static/{version}/",
        rules=rules,
        catalog=catalog,
        edition=edition,
        entries=entries,
        photos=photos,
        official=official,
        labels=LABELS,
        source_labels=SOURCE_LABELS,
        genrank_url=GENRANK_URL,
        question_names=QUESTION_NAMES,
    )

    site = _Site(env, out_dir, site_url)
    _write_home(site, edition, entries, rules)
    for question in edition.questions:
        _write_question(site, question, entries)
    for entry in entries.values():
        site.write(
            f"p/{entry.product.id}",
            "product.html",
            Card(entry.product.name_ko, entry.product.name_ja, entry.verdict, entry.label),
            entry=entry,
            namings=_namings(entry.product, catalog, edition),
            similar=[entries[p.id] for p in similar_products(entry.product, catalog.products)],
        )
    for rule in rules.controlled_ingredients:
        site.write(
            f"i/{rule.id}",
            "ingredient.html",
            Card(rule.name_ko, rule.name_ja[0], rule.verdict, LABELS[rule.verdict]),
            rule=rule,
            found=[e for e in entries.values() if any(h.rule is rule for h in e.hits)],
        )
    site.write("about", "about.html", Card("일본 약의 반입 판정을 이렇게 정했다"))
    site.write_missing()
    logger.info("페이지 %d개를 만들었다: %s", site.finish(), out_dir)


def _write_static(
    catalog: Catalog, rules: Rules, edition: Edition, photos: Iterable[Photo], out_dir: Path
) -> str:
    """스타일, 스크립트, 사진, 글꼴을 쓰고 그 내용으로 정한 폴더 이름을 돌려준다."""
    folder = out_dir / "next"
    shutil.copytree(ROOT / "static", folder)
    # 화면에 나올 수 있는 글자는 모두 이 파일들에 있다.
    sources = [*(ROOT / "templates").iterdir(), *(ROOT / "static").glob("*.js"), Path(__file__)]
    texts = [path.read_text(encoding="utf-8") for path in sources]
    texts += [catalog.model_dump_json(), rules.model_dump_json(), edition.model_dump_json()]
    (folder / "photos").mkdir()
    for photo in photos:
        shutil.copy(FOLDER / photo.file, folder / "photos")
        texts.append(photo.model_dump_json())
    write_web_fonts("".join(texts), folder)
    version = content_version(folder)
    folder.rename(out_dir / version)
    return version


def _entry(product: Product, rules: Rules) -> Entry:
    by_id = {c.id: c for c in rules.controlled_ingredients}
    hits = tuple(
        Hit(ingredient, by_id[found])
        for ingredient in product.ingredients
        for found in find_controlled(ingredient.name_ja, rules)
    )
    return Entry(product, judge(product, rules), hits)


def _write_home(site: _Site, edition: Edition, entries: Mapping[str, Entry], rules: Rules) -> None:
    question = next(q for q in edition.questions if q.slug == HEADLINE_QUESTION)
    case = headline_case(question, {i: e.product for i, e in entries.items()})
    star = entries[case.product_id]
    site.write(
        "",
        "home.html",
        Card(
            f"일본어로 두통약을 묻자 AI {case.total}곳 중 {case.count}곳이 이브를 권했다",
            verdict=star.verdict,
            label=star.label,
        ),
        case=case,
        star=star,
        question=question,
        example=entries[EXAMPLE_PHOTO],
        ordered=[e for v in LABELS for e in entries.values() if e.verdict is v],
        kinds=[
            (kind, name, sum(e.product.category == kind for e in entries.values()))
            for kind, name in KINDS.items()
        ],
        client=_client_data(edition, entries, rules),
    )


def _write_question(site: _Site, question: QuestionRecord, entries: Mapping[str, Entry]) -> None:
    name = QUESTION_NAMES[question.slug]
    named = {m.product_id for a in question.answers for m in a.mentions if m.product_id}
    counts = Counter(entries[i].verdict for i in named)
    site.write(
        f"q/{name}",
        "question.html",
        Card(f"{name}, 일본어로 묻자 AI는 이렇게 답했다"),
        name=name,
        question=question,
        answered=sum(bool(a.mentions) for a in question.answers),
        counts=[(v, counts[v]) for v in LABELS if counts[v]],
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


def _namings(product: Product, catalog: Catalog, edition: Edition) -> list[Naming]:
    labels = {q.slug: q.label_ko for q in catalog.questions}
    found = [
        Naming(labels[q.slug], q, tuple(a for a in q.answers if a.named(product.id)))
        for q in edition.questions
    ]
    return [n for n in found if n.answers]


if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("fontTools").setLevel(logging.ERROR)
    parser = argparse.ArgumentParser(description="정적 사이트를 site/에 만든다.")
    parser.add_argument("--site-url", help="배포할 주소. 주면 사이트맵과 og 그림도 만든다.")
    build_site(ROOT / "data", ROOT / "site", parser.parse_args().site_url)
