"""정적 페이지 테스트. 원본 자료로 사이트 전체를 한 번 만들어 확인한다."""

import re
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

import pytest

from customs.build import build_site, headline_case, similar_products
from customs.edition import latest_edition
from customs.verdict import Product, Rules, judge

DATA = Path(__file__).parent.parent / "data"
LABELS = {
    "stop": "두고 오세요",
    "ask": "세관에 먼저 물어보세요",
    "pass": "걸리는 성분이 없어요",
    "unknown": "확인이 더 필요해요",
}


class Page(HTMLParser):
    """링크, id, 판정, 보이는 글자를 모은다."""

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.links: list[str] = []
        self.ids: set[str] = set()
        self.tags: list[str] = []
        self.verdict = ""
        self.html = path.read_text(encoding="utf-8")
        self.feed(self.html)
        self.text = " ".join(unescape(re.sub(r"<[^>]+>", " ", self.html)).split())

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        self.tags.append(tag)
        self.links += [v for k in ("href", "src") if (v := values.get(k))]
        if element_id := values.get("id"):
            self.ids.add(element_id)
        if verdict := values.get("data-page-verdict"):
            self.verdict = verdict

    def first(self, pattern: str) -> str:
        found = re.search(pattern, self.html, re.S)
        return found.group(1).strip() if found else ""


@pytest.fixture(scope="session")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("site")
    build_site(DATA, out)
    return out


@pytest.fixture(scope="session")
def pages(site: Path) -> dict[str, Page]:
    return {p.parent.relative_to(site).as_posix(): Page(p) for p in site.rglob("index.html")}


def test_one_page_per_product(pages: dict[str, Page], products: tuple[Product, ...]) -> None:
    assert set(pages) == {".", *(f"p/{p.id}" for p in products)}


def test_home_shows_the_case_in_plain_html(pages: dict[str, Page]) -> None:
    text = pages["."].text
    for expected in (
        "일본 AI 6곳 중 4곳이 두통약으로 이브를 권했다",
        "이브는 한국에 못 들고 온다",
        "알릴이소프로필아세틸우레아 60mg",
        "마약류 관리법 시행령 별표 5 제54호",
        "측정 주 2026-11-29",
        "출처: GenRank.com",
    ):
        assert expected in text


def test_home_lists_every_product(pages: dict[str, Page], products: tuple[Product, ...]) -> None:
    assert [p.id for p in products if f"p/{p.id}/" not in pages["."].links] == []


def test_product_page_shows_verdict_and_evidence(
    pages: dict[str, Page], products: tuple[Product, ...], rules: Rules
) -> None:
    laws = {c.id: c.law for c in rules.controlled_ingredients}
    for product in products:
        page = pages[f"p/{product.id}"]
        verdict = judge(product, rules)
        assert page.verdict == verdict, product.id
        assert LABELS[verdict] in page.text
        assert product.name_ja in page.text
        assert all(i.name_ja in page.text for i in product.ingredients), product.id
        assert all(laws[c] in page.text for c in product.controlled), product.id
        assert product.source_url is None or product.source_url in page.links, product.id


def test_unconfirmed_product_never_claims_nothing_was_found(
    pages: dict[str, Page], products: tuple[Product, ...]
) -> None:
    for product in products:
        if product.verdict == "unknown":
            # 비슷한 이름의 약 목록에는 다른 약의 판정이 나올 수 있어 본문만 본다.
            main = pages[f"p/{product.id}"].first(r'<section class="result".*?>(.*?)</section>')
            assert main
            assert LABELS["pass"] not in main


def test_every_page_has_its_own_title_and_description(pages: dict[str, Page]) -> None:
    titles = {p.first(r"<title>(.*?)</title>") for p in pages.values()}
    descriptions = {p.first(r'<meta name="description" content="(.*?)"') for p in pages.values()}
    assert len(titles) == len(descriptions) == len(pages)
    assert "" not in titles | descriptions


def test_every_page_states_the_limit_and_source(pages: dict[str, Page]) -> None:
    for path, page in pages.items():
        assert "최종 판단은 세관이 한다" in page.text, path
        assert "출처: GenRank.com" in page.text, path
        assert "2026-12-22" in page.text, path


def test_forbidden_wording_is_absent(pages: dict[str, Page]) -> None:
    banned = ("통과", "안전", "AI 기반", "한눈에", "인사이트", "스마트", "%의 AI")
    found = {(path, word) for path, page in pages.items() for word in banned if word in page.text}
    assert found == set()


def test_pages_read_without_scripts(pages: dict[str, Page]) -> None:
    assert [path for path, page in pages.items() if "script" in page.tags] == []


def test_internal_links_resolve(site: Path, pages: dict[str, Page]) -> None:
    by_file = {(site / path / "index.html").resolve(): page for path, page in pages.items()}
    broken = []
    for path, page in pages.items():
        for link in page.links:
            if link.startswith("https://"):
                continue
            target, _, anchor = link.partition("#")
            file = (site / path / target).resolve()
            if target == "" or target.endswith("/"):
                file /= "index.html"
            if not file.is_file() or (anchor and anchor not in by_file[file].ids):
                broken.append((path, link))
    assert broken == []


def test_rebuild_removes_pages_of_dropped_products(tmp_path: Path) -> None:
    old = tmp_path / "p" / "old-drug" / "index.html"
    old.parent.mkdir(parents=True)
    old.write_text("옛 판정", encoding="utf-8")

    build_site(DATA, tmp_path)

    assert not old.exists()


@pytest.mark.parametrize(
    ("product_id", "similar"),
    [
        ("loxonin-s", "loxonin-s-premium"),
        ("pylon-pl", "pylon-pl-gold"),
        ("eve-a", "eve-quick-dx"),
        ("ohta-isan", "ohta-isan-a"),
    ],
)
def test_similar_products(products: tuple[Product, ...], product_id: str, similar: str) -> None:
    product = next(p for p in products if p.id == product_id)
    found = [p.id for p in similar_products(product, products)]
    assert similar in found
    assert product_id not in found


def test_unrelated_names_are_not_similar(products: tuple[Product, ...]) -> None:
    allegra = next(p for p in products if p.id == "allegra-fx")
    assert similar_products(allegra, products) == []


def test_headline_needs_a_mention_to_build(products: tuple[Product, ...]) -> None:
    """다음 측정에서 이브가 사라지면 틀린 첫 문장을 내보내지 않고 빌드를 멈춘다."""
    edition = latest_edition(DATA / "editions")
    pain = edition.questions[0]
    empty = pain.model_copy(
        update={"answers": tuple(a.model_copy(update={"mentions": ()}) for a in pain.answers)}
    )
    with pytest.raises(ValueError, match="첫 화면"):
        headline_case(empty, {p.id: p for p in products})


def test_unconfirmed_page_tells_what_to_do_per_ingredient(
    pages: dict[str, Page], rules: Rules
) -> None:
    """상자에서 찾은 성분마다 규칙의 판정을 그대로 안내해야 한다."""
    guide = pages["p/gaster-10"].first(r'<ul class="look">(.*?)</ul>')
    rows = re.findall(r"<li>(.*?)</li>", guide, re.S)
    assert len(rows) == len(rules.controlled_ingredients)
    for row, rule in zip(rows, rules.controlled_ingredients, strict=True):
        assert rule.name_ko in row
        assert LABELS[rule.verdict] in row
