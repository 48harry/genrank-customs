"""og 그림 테스트."""

from pathlib import Path

from PIL import Image

from customs.fonts import JA_BOLD, KO_BOLD
from customs.share import WIDTH, Card, _fit, _font, _wrap, draw_card
from customs.verdict import Verdict


def test_verdicts_look_different(tmp_path: Path) -> None:
    pictures = set()
    for verdict in Verdict:
        path = tmp_path / f"{verdict}.png"
        draw_card(Card("이브 A", "イブA錠", verdict, "문구"), path)
        with Image.open(path) as image:
            pictures.add(image.convert("RGB").getpixel((100, 500)))
    assert len(pictures) == len(Verdict)


def test_long_title_is_wrapped_inside_the_picture() -> None:
    font = _font(KO_BOLD, 62)
    lines = _wrap("일본어로 두통약을 묻자 AI 6곳 중 4곳이 이브를 권했다", font, 640)
    assert len(lines) > 1
    assert all(font.getlength(line) <= WIDTH for line in lines)


def test_long_japanese_name_is_shrunk_to_one_line() -> None:
    name = "アリルイソプロピルアセチル尿素" * 3
    assert _fit(name, JA_BOLD, 34).getlength(name) <= WIDTH


def test_letter_missing_in_korean_font_is_still_drawn(tmp_path: Path) -> None:
    """없는 글자는 모두 같은 네모로 나오므로 두 그림이 다르면 제대로 그린 것이다."""
    for name in ("錠", "薬"):
        draw_card(Card(name), tmp_path / f"{name}.png")
    assert (tmp_path / "錠.png").read_bytes() != (tmp_path / "薬.png").read_bytes()
