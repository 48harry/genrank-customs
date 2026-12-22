"""받은 원본 자료를 그대로 쓰는 공통 준비물."""

from pathlib import Path

import pytest

from customs.verdict import Product, Rules, load_products, load_rules

DATA = Path(__file__).parent.parent / "data"


@pytest.fixture(scope="session")
def rules() -> Rules:
    return load_rules(DATA / "rules.json")


@pytest.fixture(scope="session")
def products() -> tuple[Product, ...]:
    return load_products(DATA / "products.json")
