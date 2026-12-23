"""화면 글꼴에서 실제로 쓰는 글자만 남긴다. 원본과 라이선스는 assets/fonts에 있다."""

from functools import cache
from io import BytesIO
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[2]
FONTS = ROOT / "assets" / "fonts"
KO_REGULAR = FONTS / "CustomsSans-Regular.otf"
KO_BOLD = FONTS / "CustomsSans-Bold.otf"
# 일본어 이름은 화면에서 기기 글꼴로 나온다. 이 글꼴은 og 그림에만 쓴다.
JA_BOLD = FONTS / "CustomsDisplayJP-Bold.ttf"


@cache
def letters(path: Path) -> frozenset[str]:
    """글꼴에 들어 있는 글자."""
    with TTFont(path) as font:
        return frozenset(map(chr, font.getBestCmap()))


def write_web_fonts(text: str, out_dir: Path) -> None:
    """text에 나온 글자만 담은 보통과 굵은 글꼴을 쓴다."""
    wanted = frozenset(map(ord, text))
    (out_dir / "sans-regular.woff2").write_bytes(subset_font(KO_REGULAR, wanted))
    (out_dir / "sans-bold.woff2").write_bytes(subset_font(KO_BOLD, wanted))


@cache
def subset_font(source: Path, wanted: frozenset[int]) -> bytes:
    """몇 초 걸리는 일이라 같은 글자로 다시 만들 때는 앞의 결과를 쓴다."""
    # 시각을 새로 적으면 같은 글자로도 파일이 달라져 저장본을 다시 받게 된다.
    with TTFont(source, recalcTimestamp=False) as font:
        options = subset.Options(layout_features=["kern"], notdef_outline=True)
        subsetter = subset.Subsetter(options)
        subsetter.populate(unicodes=wanted)
        subsetter.subset(font)
        font.flavor = "woff2"
        buffer = BytesIO()
        font.save(buffer)
    return buffer.getvalue()
