"""og 그림 테스트."""

from pathlib import Path

import pytest
from PIL import Image

from customs.share import JA_FONTS, KO_FONTS, Card, _fit, _font, _wrap, draw_card
from customs.verdict import Verdict


def test_verdicts_look_different(tmp_path: Path) -> None:
    pictures = set()
    for verdict in Verdict:
        path = tmp_path / f"{verdict}.png"
        draw_card(Card("이브 A", "イブA錠", verdict, "문구"), path)
        with Image.open(path) as image:
            pictures.add(image.convert("RGB").getpixel((157, 265)))
    assert len(pictures) == len(Verdict)


def test_long_title_is_wrapped_inside_the_picture() -> None:
    font = _font(KO_FONTS, 62)
    lines = _wrap("일본 AI 6곳 중 4곳이 두통약으로 이브를 권했다", font, 640)
    assert len(lines) > 1
    assert all(font.getlength(line) <= 640 for line in lines)


def test_long_japanese_name_is_shrunk_to_one_line() -> None:
    name = "アリルイソプロピルアセチル尿素" * 2
    assert _fit(name, JA_FONTS, 34).getlength(name) <= 640


def test_missing_font_is_reported() -> None:
    """글꼴이 없으면 글자가 깨진 그림을 내보내지 않고 멈춘다."""
    with pytest.raises(FileNotFoundError, match="nowhere"):
        _font((("/nowhere.ttf", 0),), 20)
