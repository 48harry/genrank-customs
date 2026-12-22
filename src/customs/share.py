"""주소를 보낼 때 보이는 og 그림을 그린다."""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from customs.verdict import Verdict

SIZE = (1200, 630)
INK = "#13262f"
MUTED = "#4a5e68"
# static/style.css의 색과 같다.
TEXT_COLORS = {
    Verdict.STOP: "#8f2a0b",
    Verdict.ASK: "#8a4b00",
    Verdict.PASS: "#1f6b41",
    Verdict.UNKNOWN: MUTED,
}
PILL_COLORS = {
    Verdict.STOP: "#8f2a0b",
    Verdict.ASK: "#e58a1f",
    Verdict.PASS: "#9fceb1",
    Verdict.UNKNOWN: "#c3ccd0",
}
# 한국어 글꼴에는 일본 한자가 빠진 것이 있어 따로 고른다. ttc는 파일 안의 글꼴 번호가 필요하다.
Fonts = tuple[tuple[str, int], ...]
_CJK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
KO_FONTS: Fonts = ((_CJK, 1), ("C:/Windows/Fonts/malgunbd.ttf", 0))
JA_FONTS: Fonts = ((_CJK, 0), ("C:/Windows/Fonts/YuGothB.ttc", 0))


@dataclass(frozen=True)
class Card:
    """그림 한 장에 넣을 내용. 판정이 없으면 네 판정의 알약을 한 줄씩 그린다."""

    title: str
    name_ja: str = ""
    verdict: Verdict | None = None
    label: str = ""


def draw_card(card: Card, path: Path) -> None:
    """그림을 그려 저장한다."""
    image = Image.new("RGB", SIZE, "#ffffff")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1200, 70), fill="#eef5f8")
    draw.rectangle((0, 560, 1200, 630), fill="#eef5f8")
    draw.line((0, 540, 1200, 540), fill="#9dbbd3", width=4)
    _draw_box(draw, [card.verdict] * 4 if card.verdict else list(Verdict))

    y = 130
    for line in _wrap(card.title, _font(KO_FONTS, 62), 640):
        draw.text((500, y), line, font=_font(KO_FONTS, 62), fill=INK)
        y += 82
    if card.name_ja:
        draw.text((500, y + 4), card.name_ja, font=_fit(card.name_ja, JA_FONTS, 34), fill=MUTED)
        y += 60
    if card.verdict:
        color = TEXT_COLORS[card.verdict]
        draw.text((500, y + 24), card.label, font=_fit(card.label, KO_FONTS, 58), fill=color)
    draw.text((500, 574), "세관 검색대", font=_font(KO_FONTS, 30), fill=INK)

    path.parent.mkdir(parents=True, exist_ok=True)
    # 색이 몇 가지뿐이라 색 수를 줄여도 그대로 보이고 파일이 작아진다.
    image.quantize(64, Image.Quantize.FASTOCTREE).save(path)


def _draw_box(draw: ImageDraw.ImageDraw, rows: Sequence[Verdict]) -> None:
    draw.rectangle((80, 130, 430, 540), fill="#fdf1e2", outline="#e58a1f", width=4)
    draw.line((80, 200, 430, 200), fill="#f0bd80", width=3)
    draw.rounded_rectangle((112, 226, 398, 514), 12, fill="#dce7f0", outline="#7fa6c8", width=3)
    for row, verdict in enumerate(rows):
        for column in range(4):
            x, y = 130 + column * 65, 246 + row * 66
            draw.ellipse((x, y, x + 54, y + 38), fill=PILL_COLORS[verdict])


@cache
def _font(candidates: Fonts, size: int) -> ImageFont.FreeTypeFont:
    for path, index in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size, index=index)
    names = ", ".join(path for path, _ in candidates)
    raise FileNotFoundError(f"og 그림에 쓸 글꼴이 없다. 하나를 설치해야 한다: {names}")


def _fit(text: str, candidates: Fonts, size: int, width: int = 640) -> ImageFont.FreeTypeFont:
    """한 줄에 들어갈 때까지 글자를 줄인다."""
    font = _font(candidates, size)
    while font.getlength(text) > width:
        size -= 2
        font = _font(candidates, size)
    return font


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if font.getlength(longer) <= width or not lines[-1]:
            lines[-1] = longer
        else:
            lines.append(word)
    return lines
