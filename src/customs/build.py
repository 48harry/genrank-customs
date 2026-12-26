"""Jinja2로 정적 HTML을 만든다. 실행: python -m customs.build"""

import argparse
import hashlib
import json
import logging
import shutil
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from customs.barcode import barcode_svg
from customs.check import Check, load_check
from customs.edition import (
    Answer,
    Edition,
    Mention,
    QuestionRecord,
    latest_edition,
    previous_edition,
)
from customs.fonts import write_web_fonts
from customs.genrank import page_url
from customs.match import ALIASES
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
# 질문 여섯 개가 속한 GenRank 분류. 일본 시판약과 상비약이다.
GENRANK_CATEGORY = "products-health-otc"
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
# 한국에 들고 올 때 걸리는 판정
CAUGHT = frozenset({Verdict.STOP, Verdict.ASK})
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
# 약 상자가 없는 사람이 찍어 볼 바코드. 첫 화면에 나오는 이브의 번호다.
PRACTICE = "eve-quick-dx"
_BASIS_KO = (
    ("(1日量)", " (하루 분량)"),
    ("(1回量)", " (1회 분량)"),
    ("微粒", "가루약"),
    ("大判", "큰 크기"),
    ("カプセル", "캡슐"),
    ("膏体", "약 바른 면 "),
    ("錠", "정"),
    ("粒", "알"),
    ("包", "포"),
    ("枚", "매"),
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
        return _in_korean(self.product.ingredients_basis or "")


def _in_korean(amount: str) -> str:
    """상자에 적힌 양의 단위를 한국어로 바꾼다."""
    for before, after in _BASIS_KO:
        amount = amount.replace(before, after)
    return amount


@dataclass(frozen=True)
class Case:
    """첫 화면에 보일 사례. abroad는 말한 답 가운데 해외나 세관 이야기를 한 답의 수다."""

    product_id: str
    named: tuple[str, ...]
    abroad: int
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


@dataclass(frozen=True)
class Belt:
    """답 하나에 나온 약의 판정을 말한 순서대로 늘어놓은 줄. 표에 없는 이름은 None이다."""

    answer: Answer
    verdicts: tuple[Verdict | None, ...]

    @property
    def caught(self) -> int:
        """걸리는 성분이 든 약의 수."""
        return sum(v in CAUGHT for v in self.verdicts)

    @property
    def confirmed(self) -> int:
        """성분을 확인한 약의 수."""
        return sum(v not in (None, Verdict.UNKNOWN) for v in self.verdicts)

    @property
    def nothing_to_bring(self) -> bool:
        """약을 셋 넘게 말했는데 모두 걸리는지."""
        return self.caught == len(self.verdicts) >= 3


@dataclass(frozen=True)
class Finding:
    """걸리는 약이 가장 많이 나온 질문과, 답이 그 성분을 알렸는지."""

    question: QuestionRecord
    caught: int
    confirmed: int
    told: int


@dataclass(frozen=True)
class Change:
    """질문 하나에서 지난 측정에 없던 약과 이번에 빠진 약."""

    name: str
    appeared: tuple[Entry, ...]
    gone: tuple[Entry, ...]


@dataclass(frozen=True)
class Since:
    """지난 측정과 견준 결과. count는 지난번에 이브를 말한 AI 수다."""

    edition: Edition
    count: int
    total: int
    changes: tuple[Change, ...]


def headline_case(question: QuestionRecord, products: Mapping[str, Product]) -> Case:
    """이브 계열을 말한 AI를 세고, 가장 많이 나온 제품을 고른다.

    한 곳도 없으면 첫 문장이 틀리게 되므로 ValueError를 내 빌드를 멈춘다.
    """
    counts = {
        product_id: sum(a.named(product_id) for a in question.answers)
        for product_id in products
        if product_id.startswith(HEADLINE_PREFIX)
    }
    answers = _naming_headline(question)
    if not answers:
        raise ValueError("이브를 말한 AI가 없어 첫 화면 사례를 다시 골라야 한다")
    return Case(
        max(counts, key=lambda i: counts[i]),
        named=tuple(a.name for a in answers),
        abroad=sum(a.border for a in answers),
        total=len(question.answers),
    )


def _naming_headline(question: QuestionRecord) -> list[Answer]:
    """이브 계열을 말한 답."""
    return [
        a
        for a in question.answers
        if any(m.product_id and m.product_id.startswith(HEADLINE_PREFIX) for m in a.mentions)
    ]


def _named(question: QuestionRecord) -> list[str]:
    """질문의 답에 나온 약의 id. 처음 나온 순서로 한 번씩만 적는다."""
    ids = (m.product_id for a in question.answers for m in a.mentions if m.product_id)
    return list(dict.fromkeys(ids))


def compare(old: Edition, new: Edition, entries: Mapping[str, Entry]) -> Since:
    """지난 측정과 이번 측정에 나온 약을 질문마다 견준다. 그대로인 질문은 뺀다."""
    before = {q.slug: q for q in old.questions}
    changes = []
    for question in new.questions:
        was, now = _named(before[question.slug]), _named(question)
        change = Change(
            QUESTION_NAMES[question.slug],
            appeared=tuple(entries[i] for i in now if i not in was),
            gone=tuple(entries[i] for i in was if i not in now),
        )
        if change.appeared or change.gone:
            changes.append(change)
    headline = before[HEADLINE_QUESTION]
    return Since(old, len(_naming_headline(headline)), len(headline.answers), tuple(changes))


def belts(question: QuestionRecord, entries: Mapping[str, Entry]) -> list[Belt]:
    """질문 하나의 답마다 말한 약의 판정."""
    return [
        Belt(a, tuple(entries[m.product_id].verdict if m.product_id else None for m in a.mentions))
        for a in question.answers
    ]


def find_worst(edition: Edition, entries: Mapping[str, Entry]) -> Finding:
    """걸리는 약이 가장 많이 나온 질문을 고른다. 한 약을 여러 답이 말해도 한 번만 센다."""
    findings = []
    for question in edition.questions:
        verdicts = [entries[i].verdict for i in _named(question)]
        findings.append(
            Finding(
                question,
                caught=sum(v in CAUGHT for v in verdicts),
                confirmed=sum(v is not Verdict.UNKNOWN for v in verdicts),
                told=sum(_warned(a, entries) for a in question.answers),
            )
        )
    return max(findings, key=lambda f: f.caught)


def _warned(answer: Answer, entries: Mapping[str, Entry]) -> bool:
    """걸리는 약을 말하면서 그 약에 든 걸리는 성분의 이름도 적었는지."""
    named = [entries[m.product_id] for m in answer.mentions if m.product_id]
    return any(hit.rule.id in answer.told for entry in named for hit in entry.hits)


def how_many(count: int, total: int) -> str:
    """전체 가운데 몇인지를 문장 끝에 붙일 말로 바꾼다."""
    if count == 0:
        return "하나도 없다"
    return f"{count}개뿐이다" if count * 2 < total else f"{count}개다"


def subject(word: str) -> str:
    """받침에 맞춰 이나 가를 붙인다."""
    return word + ("이" if (ord(word[-1]) - ord("가")) % 28 else "가")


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
    previous = previous_edition(data_dir / "editions")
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
    check = load_check(data_dir)
    _write_status(check, edition, out_dir / "status.json")

    env = Environment(
        loader=FileSystemLoader(ROOT / "templates"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters.update(by_verdict=by_verdict, how_many=how_many, subject=subject)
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
        check_text=_check_text(check, edition),
        genrank=page_url,
        genrank_category=page_url("c", GENRANK_CATEGORY),
        question_names=QUESTION_NAMES,
        caught=CAUGHT,
        practice=(entries[PRACTICE], _in_korean(entries[PRACTICE].product.jan[0].pack)),
    )

    site = _Site(env, out_dir, site_url)
    since = compare(previous, edition, entries) if previous else None
    _write_home(site, edition, since, entries, rules)
    for question in edition.questions:
        _write_question(site, question, entries)
    for entry in entries.values():
        namings = _namings(entry.product, catalog, edition)
        answers = [a for n in namings for a in n.answers]
        site.write(
            f"p/{entry.product.id}",
            "product.html",
            Card(entry.product.name_ko, entry.product.name_ja, entry.verdict, entry.label),
            entry=entry,
            namings=namings,
            answered=len(answers),
            told=sum(any(h.rule.id in a.told for h in entry.hits) for a in answers),
            said_names=_said_names(entry.product, edition),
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
    site.write(
        "about",
        "about.html",
        Card("일본 약의 반입 판정을 이렇게 정했다"),
        codes=sum(len(p.jan) for p in catalog.products),
    )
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
    practice = next(p for p in catalog.products if p.id == PRACTICE).jan[0]
    (folder / "practice.svg").write_text(barcode_svg(practice.code), encoding="utf-8")
    write_web_fonts("".join(texts), folder)
    version = content_version(folder)
    folder.rename(out_dir / version)
    return version


def _write_status(check: Check | None, edition: Edition, path: Path) -> None:
    """열어 둔 화면이 지금 상태를 물어볼 파일. static/status.js가 읽는다."""
    checked = check.model_dump(mode="json") if check else {"checked_at": None, "ok": True}
    path.write_text(
        json.dumps({"week_start": str(edition.week_start), **checked}), encoding="utf-8"
    )


def _check_text(check: Check | None, edition: Edition) -> str:
    """새 측정을 확인한 결과를 화면에 적을 말. static/status.js의 notice와 같은 말을 쓴다."""
    week = edition.week_start
    if check is None:
        return f"저장된 {week} 기록을 보여 준다."
    if check.ok:
        return f"{check.when}에 확인한 가장 새 측정이다."
    return (
        f"{check.when}에 GenRank.com이 답하지 않아 새 측정을 확인하지 못했다. "
        f"지금 보이는 것은 {week} 측정 기록이다."
    )


def _entry(product: Product, rules: Rules) -> Entry:
    by_id = {c.id: c for c in rules.controlled_ingredients}
    hits = tuple(
        Hit(ingredient, by_id[found])
        for ingredient in product.ingredients
        for found in find_controlled(ingredient.name_ja, rules)
    )
    return Entry(product, judge(product, rules), hits)


def _write_home(
    site: _Site,
    edition: Edition,
    since: Since | None,
    entries: Mapping[str, Entry],
    rules: Rules,
) -> None:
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
        headline_belts=belts(question, entries),
        since=since,
        example=entries[EXAMPLE_PHOTO],
        finding=(finding := find_worst(edition, entries)),
        belts=(rows := belts(finding.question, entries)),
        sample=max(rows, key=lambda row: row.caught),
        all_answers=[a for q in edition.questions for a in q.answers],
        ordered=[e for v in LABELS for e in entries.values() if e.verdict is v],
        kinds=[
            (kind, name, sum(e.product.category == kind for e in entries.values()))
            for kind, name in KINDS.items()
        ],
        client=_client_data(edition, entries, rules),
    )


def _write_question(site: _Site, question: QuestionRecord, entries: Mapping[str, Entry]) -> None:
    name = QUESTION_NAMES[question.slug]
    counts = Counter(entries[i].verdict for i in _named(question))
    site.write(
        f"q/{name}",
        "question.html",
        Card(f"{name}, 일본어로 묻자 AI는 이렇게 답했다"),
        name=name,
        question=question,
        belts=belts(question, entries),
        answered=sum(bool(a.mentions) for a in question.answers),
        counts=[(v, counts[v]) for v in LABELS if counts[v]],
    )


def _client_data(edition: Edition, entries: Mapping[str, Entry], rules: Rules) -> dict[str, object]:
    """가방이 브라우저에서 쓸 자료. 판정은 여기서 끝내고 브라우저는 다시 계산하지 않는다."""
    return {
        "labels": LABELS,
        "codes": {
            j.code: [i, _in_korean(j.pack)] for i, e in entries.items() for j in e.product.jan
        },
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
                "also": [name for name, product_id in ALIASES.items() if product_id == i],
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


def _said_names(product: Product, edition: Edition) -> list[Mention]:
    """GenRank가 이 제품을 적은 이름들. 표기가 둘인 약은 GenRank 페이지도 둘이다."""
    said = {
        m.slug: m
        for question in edition.questions
        for answer in question.answers
        for m in answer.mentions
        if m.product_id == product.id and m.slug
    }
    return list(said.values())


if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("fontTools").setLevel(logging.ERROR)
    parser = argparse.ArgumentParser(description="정적 사이트를 site/에 만든다.")
    parser.add_argument("--site-url", help="배포할 주소. 주면 사이트맵과 og 그림도 만든다.")
    build_site(ROOT / "data", ROOT / "site", parser.parse_args().site_url)
