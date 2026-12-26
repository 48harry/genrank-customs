"""정적 페이지 테스트. 원본 자료로 사이트 전체를 한 번 만들어 확인한다."""

import filecmp
import json
import re
import shutil
from collections import Counter
from datetime import date
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

import pytest
from PIL import Image

from customs.build import (
    QUESTION_NAMES,
    build_site,
    content_version,
    headline_case,
    how_many,
    similar_products,
)
from customs.edition import latest_edition
from customs.fonts import letters
from customs.photos import load_photos
from customs.verdict import Product, Rules, Verdict, judge

STATIC = Path(__file__).parent.parent / "static"
SITE_URL = "https://example.test/customs/"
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
        shown = re.sub(r"<script.*?</script>", " ", self.html, flags=re.S)
        self.text = " ".join(unescape(re.sub(r"<[^>]+>", " ", shown)).split())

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
def site(tmp_path_factory: pytest.TempPathFactory, fixed_data: Path) -> Path:
    out = tmp_path_factory.mktemp("site")
    build_site(fixed_data, out, SITE_URL)
    return out


@pytest.fixture(scope="session")
def pages(site: Path) -> dict[str, Page]:
    return {p.parent.relative_to(site).as_posix(): Page(p) for p in site.rglob("index.html")}


def test_every_planned_page_exists(
    pages: dict[str, Page], products: tuple[Product, ...], rules: Rules
) -> None:
    assert set(pages) == {
        ".",
        "about",
        *(f"p/{p.id}" for p in products),
        *(f"q/{name}" for name in ("두통약", "감기약", "상비약", "알레르기약", "위장약", "파스")),
        *(f"i/{c.id}" for c in rules.controlled_ingredients),
    }


def test_home_shows_the_case_in_plain_html(pages: dict[str, Page]) -> None:
    text = pages["."].text
    for expected in (
        "일본어로 두통약을 묻자 AI 6곳 중 4곳이 이브를 권했다",
        "이브는 한국에 못 들고 온다",
        "알릴이소프로필아세틸우레아, 2정에 60mg",
        "마약류 관리법 시행령 별표 5 제54호",
        "측정 주 2026-11-29",
        "출처: GenRank.com",
    ):
        assert expected in text


def test_first_section_tells_the_use_and_the_source(pages: dict[str, Page]) -> None:
    """무엇을 하는 곳인지, 제목의 숫자가 언제 어디서 나왔는지는 바로 옆에서 보여야 한다."""
    first = pages["."].first(r"<main>\s*<section>(.*?)</section>")
    for expected in ("약을 사거나 짐을 싸기 전에", "측정 주 2026-11-29", "출처: GenRank.com"):
        assert expected in first


def test_first_screen_tells_that_no_answer_warned(pages: dict[str, Page]) -> None:
    """이브를 권한 답이 한국에 못 들고 온다는 말도 했는지는 제목 바로 아래에서 보여야 한다."""
    first = " ".join(pages["."].first(r"<main>\s*<section>(.*?)</section>").split())
    assert "이브를 권한 답 4개 가운데 해외나 세관을 말한 답은 하나도 없다" in first


def genrank(kind: str, slug: str) -> str:
    return f"https://www.genrank.com/ja-jp/{kind}/{quote(slug, safe='')}"


def test_every_number_links_to_the_genrank_page_it_came_from(
    pages: dict[str, Page], fixed_data: Path
) -> None:
    """숫자를 본 사람이 GenRank의 같은 질문과 제품에서 바로 맞춰 볼 수 있어야 한다."""
    category = genrank("c", "products-health-otc")
    assert [path for path, page in pages.items() if category not in page.links] == []

    edition = latest_edition(fixed_data / "editions")
    for question in edition.questions:
        page = pages[f"q/{QUESTION_NAMES[question.slug]}"]
        assert genrank("q", question.slug) in page.links
        for mention in (m for a in question.answers for m in a.mentions):
            assert mention.slug
            # 표에 없는 이름은 우리 페이지가 없어 답 옆에서 바로 GenRank로 잇는다.
            target = pages[f"p/{mention.product_id}"] if mention.product_id else page
            assert genrank("e", mention.slug) in target.links, mention.name
            assert genrank("q", question.slug) in target.links, mention.name

    pain = genrank("q", "health-otc-best-pain-relief-ja")
    for section in ("why", "answers"):
        assert pain in pages["."].first(rf'<section id="{section}">(.*?)</section>')


def check(data: Path, ok: bool) -> None:
    text = json.dumps({"checked_at": "2026-12-27T01:17:32Z", "ok": ok})
    (data / "check.json").write_text(text, encoding="utf-8")


@pytest.mark.parametrize(
    ("ok", "expected"),
    [
        (True, "12월 27일 10:17에 확인한 가장 새 측정이다"),
        (False, "12월 27일 10:17에 GenRank.com이 답하지 않아 새 측정을 확인하지 못했다"),
    ],
)
def test_pages_tell_when_genrank_last_answered(
    tmp_path: Path, fixed_data: Path, ok: bool, expected: str
) -> None:
    """API가 답하지 않은 날에도 화면만 보고 옛 기록을 보는 까닭을 알 수 있어야 한다."""
    data = tmp_path / "data"
    shutil.copytree(fixed_data, data)
    check(data, ok)

    build_site(data, tmp_path / "site")

    for path in ("", "p/eve-a", "about"):
        assert expected in Page(tmp_path / "site" / path / "index.html").text
    assert json.loads((tmp_path / "site" / "status.json").read_text(encoding="utf-8")) == {
        "week_start": "2026-11-29",
        "checked_at": "2026-12-27T01:17:32Z",
        "ok": ok,
    }


def test_site_without_a_check_says_it_shows_the_saved_record(
    site: Path, pages: dict[str, Page]
) -> None:
    assert "저장된 2026-11-29 기록을 보여 준다" in pages["."].text
    assert json.loads((site / "status.json").read_text(encoding="utf-8"))["checked_at"] is None


def test_pages_do_not_call_them_japanese_ai(pages: dict[str, Page]) -> None:
    """일본어로 물은 것이고, 여섯 곳 가운데 일본 회사의 AI는 하나뿐이다."""
    assert [path for path, page in pages.items() if "일본 AI" in page.html] == []


def test_work_notes_are_not_shown(pages: dict[str, Page]) -> None:
    """자료를 옮기며 남긴 말은 약을 찾는 사람에게 뜻이 없다."""
    notes = ("제출", "옮기지", "비워 두", "비교용", "GenRank 표기", "GenRank가 묶은")
    found = {(path, note) for path, page in pages.items() for note in notes if note in page.text}
    assert found == set()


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
            main = pages[f"p/{product.id}"].first(r"<section data-page-verdict.*?>(.*?)</section>")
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
        assert "2026-12-26" in page.text, path


def test_forbidden_wording_is_absent(pages: dict[str, Page]) -> None:
    banned = ("통과", "안전", "AI 기반", "한눈에", "인사이트", "스마트", "%의 AI")
    found = {(path, word) for path, page in pages.items() for word in banned if word in page.text}
    assert found == set()


def test_scripts_only_come_from_this_site(pages: dict[str, Page]) -> None:
    """내용은 HTML에 다 있고, 스크립트는 가방에만 쓴다. 외부 스크립트는 없다."""
    for path, page in pages.items():
        scripts = re.findall(r"<script[^>]*>", page.html)
        assert all("json" in s or re.search(r'src="(\.\./)*static/', s) for s in scripts)
        assert len(scripts) == (2 if path == "." else 1), path


def test_internal_links_resolve(site: Path, pages: dict[str, Page]) -> None:
    by_file = {(site / path / "index.html").resolve(): page for path, page in pages.items()}
    broken = []
    for path, page in pages.items():
        for link in page.links:
            if link.startswith("https://"):
                continue
            target, _, anchor = link.partition("#")
            file = (site / path / unquote(target)).resolve()
            if target == "" or target.endswith("/"):
                file /= "index.html"
            shares_bag = anchor.startswith("bag=")
            if not file.is_file() or (
                anchor and not shares_bag and anchor not in by_file[file].ids
            ):
                broken.append((path, link))
    assert broken == []


def test_rebuild_removes_pages_of_dropped_products(tmp_path: Path, fixed_data: Path) -> None:
    old = tmp_path / "p" / "old-drug" / "index.html"
    old.parent.mkdir(parents=True)
    old.write_text("옛 판정", encoding="utf-8")

    build_site(fixed_data, tmp_path)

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


def test_headline_needs_a_mention_to_build(products: tuple[Product, ...], fixed_data: Path) -> None:
    """다음 측정에서 이브가 사라지면 틀린 첫 문장을 내보내지 않고 빌드를 멈춘다."""
    edition = latest_edition(fixed_data / "editions")
    pain = edition.questions[0]
    empty = pain.model_copy(
        update={"answers": tuple(a.model_copy(update={"mentions": ()}) for a in pain.answers)}
    )
    with pytest.raises(ValueError, match="첫 화면"):
        headline_case(empty, {p.id: p for p in products})


def with_next_edition(fixed_data: Path, data: Path, methodology: str) -> Path:
    """새 측정이 하나 더 나온 자료. 두통약에서 버퍼린 프리미엄이 빠지고 파브론 골드 A가 나온다."""
    shutil.copytree(fixed_data, data)
    old = latest_edition(data / "editions")
    pain = old.questions[0]
    answers = []
    for answer in pain.answers:
        mentions = [m for m in answer.mentions if m.product_id != "bufferin-premium"]
        if answer is pain.answers[0]:
            mentions = [
                m.model_copy(update={"product_id": "pabron-gold-a"})
                if m.product_id == "eve-quick"
                else m
                for m in mentions
            ]
        answers.append(answer.model_copy(update={"mentions": tuple(mentions)}))
    new = old.model_copy(
        update={
            "week_start": date(2026, 12, 27),
            "methodology_version": methodology,
            "questions": (
                pain.model_copy(update={"answers": tuple(answers)}),
                *old.questions[1:],
            ),
        }
    )
    (data / "editions" / "2026-12-27.json").write_text(new.model_dump_json(), encoding="utf-8")
    return data


def test_home_tells_what_changed_since_the_last_edition(tmp_path: Path, fixed_data: Path) -> None:
    """다시 온 사람이 지난번과 무엇이 달라졌는지 바로 볼 수 있어야 한다."""
    build_site(with_next_edition(fixed_data, tmp_path / "data", "7.1"), tmp_path / "site")
    home = Page(tmp_path / "site" / "index.html")

    section = home.first(r'<section id="changes">(.*?)</section>')
    text = " ".join(re.sub(r"<[^>]+>", " ", section).split())
    for expected in (
        "지난 측정 주 2026-11-29, 이번 측정 주 2026-12-27",
        "이브를 권한 AI는 지난번 6곳 중 4곳, 이번 6곳 중 3곳이다",
        "지난번 6.1, 이번 7.1",
        "새로 나온 약: 파브론 골드 A 세관에 먼저 물어보세요",
        "빠진 약: 이브퀵 두통약 두고 오세요 버퍼린 프리미엄 두고 오세요",
    ):
        assert expected in text
    # 달라진 것이 없는 질문은 적지 않는다.
    assert re.findall(r"<dt><a [^>]*>(.*?)</a></dt>", section) == ["두통약"]


def test_only_a_real_change_is_told(
    tmp_path: Path, fixed_data: Path, pages: dict[str, Page]
) -> None:
    """방법이 그대로면 방법 이야기를 하지 않고, 견줄 측정이 없으면 언제 생기는지만 알린다."""
    build_site(with_next_edition(fixed_data, tmp_path / "data", "6.1"), tmp_path / "site")
    later = Page(tmp_path / "site" / "index.html")
    assert "changes" in later.ids
    assert "조사 방법" not in later.text

    assert "changes" not in pages["."].ids
    promise = "새 측정이 나오면 지난번과 달라진 약을 여기에 적는다"
    assert promise in pages["."].text
    assert promise not in later.text


def test_unconfirmed_page_tells_what_to_do_per_ingredient(
    pages: dict[str, Page], rules: Rules
) -> None:
    """상자에서 찾은 성분마다 규칙의 판정을 그대로 안내해야 한다."""
    guide = pages["p/kakonal"].first(r'<ul class="look">(.*?)</ul>')
    rows = re.findall(r"<li>(.*?)</li>", guide, re.S)
    assert len(rows) == len(rules.controlled_ingredients)
    for row, rule in zip(rows, rules.controlled_ingredients, strict=True):
        assert rule.name_ko in row
        assert LABELS[rule.verdict] in row


@pytest.fixture(scope="session")
def client(pages: dict[str, Page]) -> dict[str, Any]:
    """브라우저 코드가 읽는 자료."""
    data: dict[str, Any] = json.loads(
        pages["."].first(r'<script type="application/json" id="data">(.*?)</script>')
    )
    return data


def test_client_data_carries_the_judged_verdict(
    client: dict[str, Any], products: tuple[Product, ...], rules: Rules
) -> None:
    assert {i: p["verdict"] for i, p in client["products"].items()} == {
        p.id: judge(p, rules) for p in products
    }
    assert [i["id"] for i in client["ingredients"]] == [c.id for c in rules.controlled_ingredients]


def test_client_hits_have_amount_and_law(client: dict[str, Any]) -> None:
    eve = client["products"]["eve-quick-dx"]
    assert eve["basis"] == "2정"
    assert eve["hits"] == [
        {
            "id": "allylisopropylacetylurea",
            "ja": "アリルイソプロピルアセチル尿素",
            "amount": "60mg",
        }
    ]


def test_alternatives_come_from_the_same_answer_and_have_no_hits(client: dict[str, Any]) -> None:
    products = client["products"]
    assert products["eve-quick"]["others"] == ["loxonin-s", "tylenol-a"]
    for product in products.values():
        if product["verdict"] != "stop":
            assert product["others"] == []
        assert all(products[i]["verdict"] == "pass" for i in product["others"])


def test_ids_fit_in_the_share_address(client: dict[str, Any]) -> None:
    """주소에서 .은 약 사이, _는 수량, t-는 붙여 넣은 성분표를 뜻한다."""
    assert all(re.fullmatch(r"(?!t-)[a-z0-9-]+", i) for i in client["products"])
    assert all(re.fullmatch(r"[a-z]+", i["id"]) for i in client["ingredients"])


def test_product_page_can_be_put_in_the_bag(pages: dict[str, Page]) -> None:
    assert "../../#bag=eve-a" in pages["p/eve-a"].links


def test_home_offers_to_pick_every_product(
    pages: dict[str, Page], products: tuple[Product, ...]
) -> None:
    buttons = re.findall(r'data-add="([^"]+)"', pages["."].html)
    assert sorted(buttons) == sorted(p.id for p in products)


def test_client_source_is_named_for_what_it_is(
    client: dict[str, Any], products: tuple[Product, ...]
) -> None:
    """제삼자 사이트를 공식 설명서라고 적으면 안 된다."""
    names = {
        "maker": "제조사 제품 설명",
        "pmda": "일본 의약품 기구(PMDA) 설명서",
        "third_party": "의약품 정보 사이트",
        None: None,
    }
    for product in products:
        source = client["products"][product.id]["source"]
        assert (source and source["label"]) == names[product.source_type], product.id


def test_client_finds_a_product_and_its_pack_by_barcode(
    client: dict[str, Any], products: tuple[Product, ...]
) -> None:
    codes = client["codes"]
    assert codes["4987300058817"] == ["eve-quick-dx", "20정"]
    assert codes["4987306045156"] == ["pabron-gold-a", "가루약 44포"]
    assert len(codes) == sum(len(p.jan) for p in products)


def test_home_offers_three_ways_to_find(pages: dict[str, Page]) -> None:
    """이름, 바코드, 붙여 넣기. 카메라를 못 쓰는 사람도 바코드로 찾을 길이 있어야 한다."""
    home = pages["."]
    assert {"search", "scan-open", "paste-open"} <= home.ids
    # 약 상자도 목록도 없는 사람이 처음 화면에서 한 번 눌러 볼 것이 있어야 한다.
    first = home.first(r'<div class="field">(.*?)<div id="paste-box"')
    for expected in ("상자 바코드 찍기", "AI 답 붙여 넣기", "AI가 말한 감기약 9개로 해 보기"):
        assert expected in first
    dialog = home.first(r'<dialog id="scan".*?>(.*?)</dialog>')
    for expected in ("사진에서 찾기", "숫자 13자리", "연습용 바코드"):
        assert expected in dialog


def test_practice_barcode_is_on_the_about_page(site: Path, pages: dict[str, Page]) -> None:
    """약 상자가 없는 사람도 바코드 찾기를 해 볼 수 있다."""
    about = pages["about"]
    picture = next(link for link in about.links if link.endswith("practice.svg"))
    svg = (site / "about" / picture).resolve().read_text(encoding="utf-8")
    code = re.findall(r">(\d{13})<", svg)[0]
    assert code in about.text
    assert "이브퀵 두통약 DX" in about.text


def test_static_address_changes_with_content(tmp_path: Path) -> None:
    """배포 뒤에 새 HTML이 브라우저에 남은 옛 스크립트를 부르면 안 된다."""
    (tmp_path / "a.js").write_text("1", encoding="utf-8")
    first = content_version(tmp_path)
    assert content_version(tmp_path) == first

    (tmp_path / "a.js").write_text("2", encoding="utf-8")
    second = content_version(tmp_path)
    (tmp_path / "photos").mkdir()
    (tmp_path / "photos" / "a.jpg").write_bytes(b"3")
    assert len({first, second, content_version(tmp_path)}) == 3


def test_pages_use_the_versioned_static_folder(site: Path, pages: dict[str, Page]) -> None:
    folders = list((site / "static").iterdir())
    version = content_version(folders[0])
    assert [p.name for p in folders] == [version]
    assert {p.name for p in STATIC.iterdir()} < {p.name for p in folders[0].iterdir()}
    for path, page in pages.items():
        static = [link for link in page.links if "static/" in link]
        assert static, path
        assert all(f"static/{version}/" in link for link in static), path


def test_descriptions_do_not_offer_nothing(pages: dict[str, Page]) -> None:
    """검색 결과의 설명에 "약 0개를 본다"처럼 볼 것이 없는 말이 나오면 안 된다."""
    for address, page in pages.items():
        description = page.first(r'<meta name="description" content="(.*?)"')
        assert not re.search(r"(?<!\d)0개", description), address


def test_question_page_names_each_ai_once(pages: dict[str, Page]) -> None:
    """그림과 목록을 따로 두면 같은 AI가 두 번 나와 어느 쪽을 볼지 헷갈린다."""
    for name in QUESTION_NAMES.values():
        rows = re.findall(r"<dt>(.*?)</dt>", pages[f"q/{name}"].html)
        assert len(rows) == len(set(rows)) == 6
    answers = pages["q/감기약"].first(r'<dl class="answers">(.*?)</dl>')
    assert answers.count('class="belt"') == 4
    assert "8개 중 <b>7개</b>" in answers


def test_home_asks_for_every_script_at_once(site: Path, pages: dict[str, Page]) -> None:
    """스크립트가 서로를 하나씩 부르면 느린 로밍에서 찾기 칸이 늦게 나온다."""
    folder = next((site / "static").iterdir())
    needed, waiting = set(), ["home.js"]
    while waiting:
        name = waiting.pop()
        needed.add(name)
        found = re.findall(r'from "\./([a-z]+\.js)"', (folder / name).read_text(encoding="utf-8"))
        waiting += [other for other in found if other not in needed]
    asked = re.findall(r'<link rel="modulepreload" href="[^"]*/([a-z]+\.js)"', pages["."].html)
    assert sorted([*asked, "home.js"]) == sorted(needed)


def test_scripts_do_not_glue_particles_to_names() -> None:
    """약이나 성분 이름에 조사를 바로 붙이면 받침에 따라 "우레아이라는"처럼 틀린 말이 된다."""
    glued = re.compile(r"\bko\}(이|가|을|를|은|는|과|와|로|으로)")
    for path in STATIC.glob("*.js"):
        assert not glued.search(path.read_text(encoding="utf-8")), path.name


def test_style_does_not_turn_off_scroll_anchoring(site: Path) -> None:
    """html에 overflow-anchor: none을 적으면 크롬이 검색칸이나 누른 줄을 화면에서 밀어낸다."""
    style = next(site.glob("static/*/style.css")).read_text(encoding="utf-8")
    assert "overflow-anchor" not in style


def test_style_keeps_room_for_controls_until_the_script_runs(site: Path) -> None:
    """찾기 칸이 나중에 끼어들면 읽던 글이 밀린다. 스크립트를 끈 브라우저에서만 자리를 없앤다."""
    style = next(site.glob("static/*/style.css")).read_text(encoding="utf-8")
    assert "html:not(.js) .needs-js { visibility: hidden; }" in style
    assert "@media (scripting: none) { html:not(.js) .needs-js { display: none; } }" in style


def test_question_page_counts_this_edition(pages: dict[str, Page]) -> None:
    pain = pages["q/두통약"].text
    assert "6곳 중 5곳이 제품 이름을 말했다" in pain
    assert "頭痛におすすめの市販の鎮痛薬は？" in pain
    assert "제품 이름 없이 답했다" in pain
    cold = pages["q/감기약"].text
    assert "6곳 중 4곳이 제품 이름을 말했다" in cold


def test_ingredient_page_lists_products_with_it(
    pages: dict[str, Page], products: tuple[Product, ...], rules: Rules
) -> None:
    for rule in rules.controlled_ingredients:
        page = pages[f"i/{rule.id}"]
        assert rule.law in page.text
        assert LABELS[rule.verdict] in page.text
        assert all(name in page.text for name in rule.name_ja)
        listed = {link.split("/")[-2] for link in page.links if "/p/" in link}
        assert listed == {p.id for p in products if rule.id in p.controlled}
    assert "표에 있는 약 중에는 없다" in pages["i/codeine"].text


def test_home_tells_when_the_search_is_slow_or_broken(site: Path, pages: dict[str, Page]) -> None:
    """스크립트가 늦거나 안 와도 빈자리만 보이면 안 된다. 스크립트 없이 스타일만으로 알린다."""
    text = pages["."].text
    for expected in (
        "찾기 칸을 불러오고 있어요",
        "찾기 칸을 불러오지 못했어요",
        "자바스크립트가 꺼져 있어",
    ):
        assert expected in text
    style = next(site.glob("static/*/style.css")).read_text(encoding="utf-8")
    assert ".js .waiting" in style
    assert re.search(r"\.waiting .*animation: [\w-]+ 1ms \ds forwards", style)


def test_home_shows_what_an_empty_bag_is_for(pages: dict[str, Page]) -> None:
    empty = pages["."].first(r'<p id="bag-empty">(.*?)</p>')
    for expected in ("아직 담은 약이 없어요", "이 기기에 남", "귀국 전날"):
        assert expected in empty


def test_bag_is_kept_and_reminds_the_evening_before_the_return(pages: dict[str, Page]) -> None:
    """다시 찾아올 이유: 담은 약이 남아 있고, 귀국 전날 저녁에 알려 준다."""
    form = pages["."].first(r'<form id="remind-form">(.*?)</form>')
    assert "귀국하는 날" in form
    assert '<input type="date" id="remind-day"' in form
    assert "저녁 8시" in pages["."].text


def test_about_tells_where_the_bag_is_kept(pages: dict[str, Page]) -> None:
    section = pages["about"].first(r"<h2>가방과 개인정보</h2>(.*?)</section>")
    for expected in ("이 기기의 브라우저", "서버로 보내지", "가방 비우기", "캘린더 파일"):
        assert expected in section


def test_about_tells_what_happens_when_genrank_does_not_answer(pages: dict[str, Page]) -> None:
    about = pages["about"].text
    for expected in (
        "하루에 한 번",
        "답이 없거나 오류가 나면",
        "지난 측정 기록을 그대로 보여 주고",
    ):
        assert expected in about


def test_about_states_method_and_open_questions(pages: dict[str, Page]) -> None:
    about = pages["about"].text
    for expected in ("한외마약", "Claude Code", "6병 또는 용법상 3개월 복용량 이내"):
        assert expected in about


def test_every_page_links_to_about(pages: dict[str, Page]) -> None:
    missing = [path for path, p in pages.items() if not any("about/" in i for i in p.links)]
    assert missing == []


def test_search_files_cover_every_page(site: Path, pages: dict[str, Page]) -> None:
    listed = re.findall(r"<loc>(.*?)</loc>", (site / "sitemap.xml").read_text(encoding="utf-8"))
    expected = {SITE_URL + ("" if path == "." else quote(path) + "/") for path in pages}
    assert set(listed) == expected
    assert f"Sitemap: {SITE_URL}sitemap.xml" in (site / "robots.txt").read_text(encoding="utf-8")
    canonical = {p.first(r'<link rel="canonical" href="(.*?)"') for p in pages.values()}
    assert canonical == expected


def test_every_page_has_its_own_share_picture(site: Path, pages: dict[str, Page]) -> None:
    pictures = {p.first(r'<meta property="og:image" content="(.*?)"') for p in pages.values()}
    assert len(pictures) == len(pages)
    for url in pictures:
        with Image.open(site / unquote(url.removeprefix(SITE_URL))) as picture:
            assert picture.size == (1200, 630)


def test_readme_video_plays_from_this_site(site: Path) -> None:
    """GitHub의 파일 화면은 영상을 재생하지 않아 README가 사이트에 올린 영상으로 잇는다."""
    root = STATIC.parent
    readme = (root / "README.md").read_text(encoding="utf-8")
    found = re.search(r"https://48harry\.github\.io/genrank-customs/(\S+\.mp4)", readme)
    assert found
    served = site / found[1]
    assert served.is_file()
    assert filecmp.cmp(served, root / "video" / "세관-검색대-시연.mp4", shallow=False)


def test_readme_counts_match_the_tables(
    pages: dict[str, Page], products: tuple[Product, ...], rules: Rules
) -> None:
    """README의 숫자는 손으로 적어서, 표를 고치면 옛 숫자가 남기 쉽다."""
    readme = (STATIC.parent / "README.md").read_text(encoding="utf-8")
    assert readme.count(f"페이지 {len(pages)}개") == 2
    counts = Counter(judge(p, rules) for p in products)
    for verdict, label in LABELS.items():
        assert f"| {label} | {counts[Verdict(verdict)]}개 |" in readme
    for name, verdict in (("두통약", "stop"), ("감기약", "ask")):
        shown = dict(re.findall(r'v-(\w+)"><b>(\d+)개</b>', pages[f"q/{name}"].html))
        total = sum(map(int, shown.values()))
        assert f"{name}으로 나온 약 {total}개 중 {shown[verdict]}개는" in readme


def test_readme_tells_how_many_boxes_are_known(products: tuple[Product, ...]) -> None:
    readme = (STATIC.parent / "README.md").read_text(encoding="utf-8")
    boxes, codes = sum(bool(p.jan) for p in products), sum(len(p.jan) for p in products)
    assert f"약 {boxes}개의 바코드 번호 {codes}개" in readme


def test_readme_quotes_the_notices_as_they_are_shown() -> None:
    """비었거나 늦거나 오류가 났을 때의 말은 README에 적은 그대로 화면에 나와야 한다."""
    root = STATIC.parent
    readme = (root / "README.md").read_text(encoding="utf-8")
    table = readme.split("## 비었거나 늦거나 오류가 났을 때")[1].split("\n## ")[0]
    rows = re.findall(r"^\| (?!때|---)(.+?) \| (.+?) \| (.+?) \|$", table, re.M)
    assert len(rows) >= 10
    for _, said, places in rows:
        files = re.findall(r"`([^`]+)`", places)
        source = "".join((root / name).read_text(encoding="utf-8") for name in files)
        quotes = re.findall(r'"([^"]+)"', said)
        assert quotes
        assert [q for q in quotes if q not in source] == []


def test_readme_sample_bag_holds_known_products(products: tuple[Product, ...]) -> None:
    readme = (STATIC.parent / "README.md").read_text(encoding="utf-8")
    found = re.search(r"https://48harry\.github\.io/genrank-customs/#bag=(\S+)", readme)
    assert found
    assert set(found[1].split(".")) <= {p.id for p in products}


def test_unknown_address_leaves_out_absolute_links(tmp_path: Path, fixed_data: Path) -> None:
    """배포 주소를 모르면 틀린 주소를 적지 않는다."""
    build_site(fixed_data, tmp_path)

    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "canonical" not in html
    assert "og:image" not in html
    assert not (tmp_path / "sitemap.xml").exists()
    assert "Sitemap:" not in (tmp_path / "robots.txt").read_text(encoding="utf-8")
    assert not (tmp_path / "404.html").exists()


def test_home_tells_what_the_answers_left_out(pages: dict[str, Page]) -> None:
    """AI의 답과 성분표와 법령을 이어야만 나오는 사실이 첫 화면에 숫자와 근거로 있어야 한다."""
    finding = pages["."].first(r'<section id="finding">(.*?)</section>')
    text = " ".join(re.sub(r"<[^>]+>", " ", finding).split())
    for expected in (
        "AI가 말한 감기약 13개 중 10개에 한국 마약류 성분",
        "이 질문의 답 6개 가운데 그 성분이 들었다고 알린 답은 하나도 없다",
        "질문 6개의 답 36개를 모두 보아도 해외나 세관 이야기는 하나도 없다",
        "측정 주 2026-11-29",
    ):
        assert expected in text
    assert genrank("q", "cold-flu-medicines-ja") in finding


def test_finding_names_the_answer_with_nothing_to_bring(pages: dict[str, Page]) -> None:
    """말한 약이 모두 걸리는 답이 있으면 그 AI의 이름을 적는다."""
    finding = pages["."].first(r'<section id="finding">(.*?)</section>')
    text = " ".join(re.sub(r"<[^>]+>", " ", finding).split())
    assert "Google AI Mode의 답에 나온 7개에는 모두 들었다" in text
    assert text.count("모두 들었다") == 1


def test_finding_counts_every_ai_in_words_as_well_as_boxes(pages: dict[str, Page]) -> None:
    """그림만으로 알리지 않는다. 상자 수와 옆에 적은 수가 같아야 한다."""
    chart = pages["."].first(r'<dl class="boxes">(.*?)</dl>')
    rows = re.findall(r"<dt>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", chart, re.S)
    assert [name for name, _ in rows] == [
        "Claude Haiku 5.5",
        "Gemini 3.5 Flash-Lite",
        "GPT-6 Luna",
        "Google AI Mode",
        "Google AI Overviews",
        "Yahoo! JAPAN Agent i",
    ]
    shown = {name: (row.count('class="v-ask"'), row.count("<i ")) for name, row in rows}
    assert shown["Google AI Mode"] == (7, 7)
    assert shown["Gemini 3.5 Flash-Lite"] == (7, 9)
    assert shown["GPT-6 Luna"] == (0, 0)
    words = {name: " ".join(re.sub(r"<[^>]+>", " ", row).split()) for name, row in rows}
    assert "7개 중 7개" in words["Google AI Mode"]
    assert "8개 중 7개" in words["Gemini 3.5 Flash-Lite"]
    assert "제품 이름 없이 답했다" in words["GPT-6 Luna"]


def test_product_page_tells_whether_the_answers_named_the_ingredient(
    pages: dict[str, Page],
) -> None:
    text = pages["p/pabron-s-gold-w"].text
    assert "이 약을 말한 답 3개 가운데 디히드로코데인이 들었다고 알린 답은 하나도 없다" in text
    assert "들었다고 알린 답" not in pages["p/tylenol-a"].text


@pytest.mark.parametrize(
    ("count", "expected"), [(0, "하나도 없다"), (1, "1개뿐이다"), (4, "4개다")]
)
def test_count_reads_naturally(count: int, expected: str) -> None:
    """다음 측정에서 알린 답이 생기면 문장도 따라 바뀌어야 한다."""
    assert how_many(count, 6) == expected


def test_missing_address_shows_a_korean_page_with_absolute_links(site: Path) -> None:
    """GitHub Pages는 어느 깊이의 없는 주소에서도 404.html을 보여 준다."""
    page = Page(site / "404.html")
    assert "이 주소에는 페이지가 없다" in page.text
    assert "최종 판단은 세관이 한다" in page.text
    assert f"{SITE_URL}#medicines" in page.links
    assert [link for link in page.links if not link.startswith("https://")] == []
    static = [link for link in page.links if "/static/" in link]
    assert static
    assert all((site / link.removeprefix(SITE_URL)).is_file() for link in static)
    assert "404" not in (site / "sitemap.xml").read_text(encoding="utf-8")


def test_headline_names_the_ai_that_said_eve(pages: dict[str, Page]) -> None:
    named = "Claude Haiku 5.5, Gemini 3.5 Flash-Lite, Google AI Mode, Google AI Overviews"
    assert named in pages["."].text


def test_every_page_says_it_is_not_the_customs_office(pages: dict[str, Page]) -> None:
    """공공 안내처럼 보이는 만큼 공식 사이트로 오해하게 두면 안 된다."""
    assert [path for path, p in pages.items() if "관세청 공식 사이트가 아니다" not in p.text] == []


def test_answers_are_grouped_by_verdict(pages: dict[str, Page]) -> None:
    html = pages["q/상비약"].first(r'<dl class="answers">(.*?)</dl>')
    gemini = next(row for row in html.split("</div>") if "Gemini 3.5 Flash-Lite" in row)
    verdicts = re.findall(r'class="badge v-(\w+)"', gemini)
    assert verdicts[:4] == ["stop", "ask", "unknown", "pass"]
    names = [gemini.index(name) for name in ("이브 A", "파브론 골드 A", "카코날", "타이레놀 A")]
    assert names == sorted(names)


def test_web_font_covers_every_korean_letter(site: Path) -> None:
    """빠진 글자는 다른 글꼴로 나와 글이 얼룩덜룩해진다."""
    folder = next((site / "static").iterdir())
    covered = letters(folder / "sans-regular.woff2")
    assert (folder / "sans-regular.woff2").stat().st_size < 90_000
    for file in site.rglob("index.html"):
        used = set(re.findall("[가-힣]", unescape(file.read_text(encoding="utf-8"))))
        assert used <= covered, file


def test_home_list_starts_with_what_to_leave_and_names_each_verdict(
    pages: dict[str, Page], client: dict[str, Any]
) -> None:
    """목록만 보고도 판정을 알 수 있고, 두고 올 약이 맨 앞에 있다."""
    names = pages["."].first(r'<ul class="list" id="names">(.*?)</ul>')
    rows = re.findall(r'<li data-kind="\w+" data-verdict="(\w+)">(.*?)</li>', names, re.S)
    assert len(rows) == len(client["products"])
    assert [v for v, _ in rows[:7]] == ["stop"] * 6 + ["ask"]
    for verdict, row in rows:
        code = re.findall(r'data-add="([^"]+)"', row)[0]
        assert verdict == client["products"][code]["verdict"]
        assert LABELS[verdict] in row


def test_home_filters_cover_every_kind(
    pages: dict[str, Page], products: tuple[Product, ...]
) -> None:
    kinds = re.findall(r'name="kind" value="(\w+)"', pages["."].html)
    assert set(kinds) == {p.category for p in products}


def test_photo_is_shown_with_credit_where_it_exists(
    site: Path, pages: dict[str, Page], fixed_data: Path
) -> None:
    """CC BY-SA 사진은 찍은 사람, 라이선스, 고친 내용을 함께 적어야 한다."""
    for photo in load_photos(fixed_data / "photos.json"):
        for path in (f"p/{photo.product_id}", "about"):
            page = pages[path]
            assert photo.author in page.text
            assert photo.license in page.text
            assert photo.changes_ko in page.text
            assert {photo.source_url, photo.license_url} - {""} <= set(page.links)
            assert 'href=""' not in page.html
        assert photo.note_ko in pages[f"p/{photo.product_id}"].text
        [file] = (site / "static").glob(f"*/photos/{photo.file}")
        width, height = Image.open(file).size
        assert max(width, height) <= 800
        assert f'width="{width}" height="{height}"' in pages[f"p/{photo.product_id}"].html


def test_every_page_with_a_photo_credits_it(pages: dict[str, Page], fixed_data: Path) -> None:
    for photo in load_photos(fixed_data / "photos.json"):
        shown = [p for p in pages.values() if f"photos/{photo.file}" in p.html]
        assert len(shown) >= 1
        assert all(photo.author in p.text and photo.license in p.text for p in shown)


def test_product_without_photo_links_to_an_image_search(pages: dict[str, Page]) -> None:
    link = f"https://www.google.com/search?udm=2&q={quote('イブA錠')}"
    assert link in pages["p/eve-a"].links
    assert not [x for x in pages["p/pabron-gold-a"].links if "google" in x]


def test_product_without_photo_links_to_the_maker_page(
    pages: dict[str, Page], fixed_data: Path
) -> None:
    """공식 페이지를 아는 약은 사진 검색 대신 제조사 페이지로 잇는다."""
    official = json.loads((fixed_data / "official-pages.json").read_text(encoding="utf-8"))["pages"]
    assert official
    for item in official:
        page = pages[f"p/{item['product_id']}"]
        assert item["url"] in page.links
        assert "제조사 공식 페이지 보기" in page.text
        assert not [x for x in page.links if "google" in x]
    assert "제조사 공식 페이지 보기" not in pages["p/eve-a"].text


def test_maker_page_of_unknown_product_stops_the_build(tmp_path: Path, fixed_data: Path) -> None:
    data = tmp_path / "data"
    shutil.copytree(fixed_data, data)
    path = data / "official-pages.json"
    path.write_text(
        path.read_text(encoding="utf-8").replace('"loxonin-s-premium"', '"nope"'), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="nope"):
        build_site(data, tmp_path / "site")


def test_photo_of_unknown_product_stops_the_build(tmp_path: Path, fixed_data: Path) -> None:
    data = tmp_path / "data"
    shutil.copytree(fixed_data, data)
    text = (data / "photos.json").read_text(encoding="utf-8")
    (data / "photos.json").write_text(text.replace('"pabron-gold-a"', '"nope"'), encoding="utf-8")
    with pytest.raises(ValueError, match="nope"):
        build_site(data, tmp_path / "site")
