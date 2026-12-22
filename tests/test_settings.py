"""설정 읽기 테스트."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from customs.settings import Settings


@pytest.fixture(autouse=True)
def _no_key_in_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GENRANK_API_KEY", raising=False)


def test_reads_key_from_env_file(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("# 한국어 주석\nGENRANK_API_KEY=grk_test\n", encoding="utf-8")

    assert Settings(_env_file=env).genrank_api_key.get_secret_value() == "grk_test"


def test_key_is_hidden_when_printed(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("GENRANK_API_KEY=grk_test\n", encoding="utf-8")

    assert "grk_test" not in repr(Settings(_env_file=env))


@pytest.mark.parametrize("content", ["", "GENRANK_API_KEY=\n", "GENRANK_API_KEY=abc\n"])
def test_rejects_missing_or_malformed_key(tmp_path: Path, content: str) -> None:
    env = tmp_path / ".env"
    env.write_text(content, encoding="utf-8")

    with pytest.raises(ValidationError):
        Settings(_env_file=env)
