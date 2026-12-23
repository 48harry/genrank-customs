"""글꼴 테스트."""

from pathlib import Path

from customs.fonts import JA_BOLD, KO_BOLD, KO_REGULAR, letters, subset_font, write_web_fonts
from customs.verdict import Product


def test_source_fonts_cover_every_product_name(products: tuple[Product, ...]) -> None:
    """원본에 없는 글자는 og 그림에서 네모로 나온다."""
    assert set("".join(p.name_ja for p in products)) - letters(JA_BOLD) == set()
    assert set("".join(p.name_ko for p in products)) - letters(KO_BOLD) == set()
    assert letters(KO_BOLD) == letters(KO_REGULAR)


def test_only_used_letters_are_kept(tmp_path: Path) -> None:
    write_web_fonts("이브 A イブA錠", tmp_path)

    for name in ("sans-regular.woff2", "sans-bold.woff2"):
        assert letters(tmp_path / name) >= set("이브 A")
        assert "약" not in letters(tmp_path / name)


def test_same_text_gives_the_same_file() -> None:
    """파일이 매번 달라지면 다시 온 사람이 저장본을 못 쓴다."""
    wanted = frozenset(map(ord, "이브"))
    first = subset_font(KO_BOLD, wanted)
    subset_font.cache_clear()
    assert subset_font(KO_BOLD, wanted) == first
