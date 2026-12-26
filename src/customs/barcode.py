"""상자 바코드(EAN-13, 일본 이름으로 JAN)의 번호 확인과 연습용 그림."""

# 숫자마다 칸 일곱 개. 1이 검은 칸이다. 오른쪽 절반은 흑백을 뒤집은 것이다.
_LEFT = [
    "0001101",
    "0011001",
    "0010011",
    "0111101",
    "0100011",
    "0110001",
    "0101111",
    "0111011",
    "0110111",
    "0001011",
]
_RIGHT = [bits.translate(str.maketrans("01", "10")) for bits in _LEFT]
# 맨 앞 숫자는 그리지 않고, 왼쪽 여섯 숫자 가운데 앞뒤를 뒤집어 그린 자리(1)로 나타낸다.
_FLIPS = [
    "000000",
    "001011",
    "001101",
    "001110",
    "010011",
    "011001",
    "011100",
    "010101",
    "010110",
    "011010",
]
# 카메라가 줄의 시작과 끝을 알려면 양옆이 비어 있어야 한다.
_QUIET = (11, 7)
_HEIGHT = 60


def is_ean13(code: str) -> bool:
    """검사 숫자까지 맞는 13자리 번호인지."""
    if len(code) != 13 or not code.isascii() or not code.isdigit():
        return False
    return sum(int(digit) * (3 if i % 2 else 1) for i, digit in enumerate(code)) % 10 == 0


def barcode_svg(code: str) -> str:
    """번호를 바코드 그림으로 그린다. 번호가 틀리면 ValueError를 낸다."""
    if not is_ean13(code):
        raise ValueError(f"바코드 번호가 아니다: {code}")
    first, *rest = map(int, code)
    left = [
        _RIGHT[digit][::-1] if flip == "1" else _LEFT[digit]
        for digit, flip in zip(rest[:6], _FLIPS[first], strict=True)
    ]
    bars = f"101{''.join(left)}01010{''.join(_RIGHT[digit] for digit in rest[6:])}101"
    rects = []
    x = _QUIET[0]
    for run in bars.replace("01", "0 1").replace("10", "1 0").split():
        if run[0] == "1":
            rects.append(f'<rect x="{x}" y="6" width="{len(run)}" height="{_HEIGHT}"/>')
        x += len(run)
    width = sum(_QUIET) + len(bars)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {_HEIGHT + 20}" '
        f'width="{width * 4}" height="{(_HEIGHT + 20) * 4}" shape-rendering="crispEdges">'
        f'<path fill="#fff" d="M0 0h{width}v{_HEIGHT + 20}H0z"/>{"".join(rects)}'
        f'<text x="{width / 2}" y="{_HEIGHT + 15}" font-size="9" font-family="monospace" '
        f'text-anchor="middle">{code}</text></svg>\n'
    )
