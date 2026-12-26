"""받은 원본 자료를 그대로 쓰는 공통 준비물."""

import shutil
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


@pytest.fixture(scope="session")
def fixed_data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """측정 기록을 하나로 고정한 자료. 새 측정이 더해져도 테스트의 숫자가 바뀌지 않는다."""
    data = tmp_path_factory.mktemp("fixed") / "data"
    shutil.copytree(DATA, data, ignore=shutil.ignore_patterns("editions", "check.json"))
    (data / "editions").mkdir()
    shutil.copy(DATA / "editions" / "2026-11-29.json", data / "editions")
    return data
