"""주소를 보낼 때 보이는 og 그림을 그린다."""

from dataclasses import dataclass
from functools import cache
from itertools import groupby
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from customs.fonts import JA_BOLD, KO_BOLD, letters
from customs.verdict import Verdict

SIZE = (1200, 630)
LEFT = 80
WIDTH = 1040
TITLE_SIZE = 76
INK = "#1e2124"
MUTED = "#58616a"
LINE = "#cdd1d5"
# static/style.css의 판정 색과 같다. 글자, 테두리, 바탕 순서다.
COLORS = {
    Verdict.STOP: ("#b3200e", "#e4a79f", "#fdf0ee"),
    Verdict.ASK: ("#7d4f00", "#e0c07f", "#fff6e1"),
    Verdict.PASS: ("#1d6a2f", "#a5cfae", "#eff8f1"),
    Verdict.UNKNOWN: ("#464c53", "#b1b8be", "#f4f5f6"),
}


@dataclass(frozen=True)
class Card:
    """그림 한 장에 넣을 내용."""

    title: str
    name_ja: str = ""
    verdict: Verdict | None = None
    label: str = ""


def draw_card(card: Card, path: Path) -> None:
    """그림을 그려 저장한다."""
    image = Image.new("RGB", SIZE, "#ffffff")
    draw = ImageDraw.Draw(image)
    draw.text((LEFT, 84), "세관 검색대", font=_font(KO_BOLD, 34), fill=MUTED, anchor="lm")
    draw.line((LEFT, 128, LEFT + WIDTH, 128), fill=LINE, width=2)

    baseline = 240
    for line in _wrap(card.title, _font(KO_BOLD, TITLE_SIZE), WIDTH):
        _draw_line(draw, line, baseline)
        baseline += 100
    if card.name_ja:
        font = _fit(card.name_ja, JA_BOLD, 42)
        draw.text((LEFT, baseline - 26), card.name_ja, font=font, fill=MUTED, anchor="ls")

    if card.verdict:
        tone, edge, tint = COLORS[card.verdict]
        box = (LEFT, 430, LEFT + WIDTH, 560)
        draw.rounded_rectangle(box, 12, fill=tint, outline=edge, width=3)
        draw.text((LEFT + 40, 496), card.label, font=_font(KO_BOLD, 60), fill=tone, anchor="lm")

    path.parent.mkdir(parents=True, exist_ok=True)
    # 색이 몇 가지뿐이라 색 수를 줄여도 그대로 보이고 파일이 작아진다.
    image.quantize(64, Image.Quantize.FASTOCTREE).save(path)


def _draw_line(draw: ImageDraw.ImageDraw, line: str, baseline: int) -> None:
    """제목 한 줄. 한국어 글꼴에 없는 글자는 일본어 글꼴로 그린다."""
    x = float(LEFT)
    for known, run in groupby(line, lambda letter: letter in letters(KO_BOLD)):
        text, font = "".join(run), _font(KO_BOLD if known else JA_BOLD, TITLE_SIZE)
        draw.text((x, baseline), text, font=font, fill=INK, anchor="ls")
        x += font.getlength(text)


@cache
def _font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def _fit(text: str, path: Path, size: int, width: int = WIDTH) -> ImageFont.FreeTypeFont:
    """한 줄에 들어갈 때까지 글자를 줄인다."""
    while _font(path, size).getlength(text) > width:
        size -= 2
    return _font(path, size)


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if font.getlength(longer) <= width or not lines[-1]:
            lines[-1] = longer
        else:
            lines.append(word)
    return lines
