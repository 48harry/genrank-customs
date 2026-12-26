"""바코드 번호와 연습용 그림 테스트."""

import re

import pytest

from customs.barcode import barcode_svg, is_ean13
from customs.verdict import Product

EVE = "4987300058817"
# GS1 표준의 표를 보고 손으로 이은 칸이다. 첫 숫자 4는 왼쪽 여섯 숫자를 L G L L G G로 그려 나타낸다.
EVE_BARS = (
    "101"
    "0001011" "0001001" "0111011" "0111101" "0100111" "0100111"
    "01010"
    "1110010" "1001110" "1001000" "1001000" "1100110" "1000100"
    "101"
)  # fmt: skip


def test_practice_barcode_follows_the_standard() -> None:
    svg = barcode_svg(EVE)
    bars = ["0"] * 95
    for x, width in re.findall(r'<rect x="(\d+)" y="\d+" width="(\d+)"', svg):
        for i in range(int(x) - 11, int(x) - 11 + int(width)):
            bars[i] = "1"
    assert "".join(bars) == EVE_BARS
    # 카메라가 읽으려면 양옆에 흰 자리가 있어야 한다. 왼쪽 11칸, 오른쪽 7칸이다.
    assert 'viewBox="0 0 113 ' in svg
    assert EVE in svg


@pytest.mark.parametrize("code", ["4987300058818", "498730005881", "이브", ""])
def test_wrong_number_is_not_drawn(code: str) -> None:
    assert not is_ean13(code)
    with pytest.raises(ValueError, match="바코드"):
        barcode_svg(code)


def test_table_barcodes_are_valid_and_belong_to_one_product(products: tuple[Product, ...]) -> None:
    """번호가 틀리면 다른 약의 판정이 나온다. 포장마다 어디서 확인했는지도 적혀 있어야 한다."""
    found = [(j.code, p.id) for p in products for j in p.jan]
    assert [code for code, _ in found if not is_ean13(code)] == []
    assert len({code for code, _ in found}) == len(found)
    for product in products:
        assert all(j.pack and j.source_url.startswith("https://") for j in product.jan), product.id


def test_barcodes_cover_what_gets_caught(products: tuple[Product, ...]) -> None:
    """걸리는 약의 번호부터 모은다. 단종된 약은 가게에 없어 번호를 확인하지 못했다."""
    caught = [p for p in products if p.verdict in ("stop", "ask") and not p.discontinued]
    assert [p.id for p in caught if not p.jan] == []
