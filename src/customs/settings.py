"""환경 설정. 비밀값은 .env에서만 읽는다."""

from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """실행에 필요한 설정값."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    genrank_api_key: Annotated[SecretStr, Field(description="GenRank API 키")]

    @field_validator("genrank_api_key")
    @classmethod
    def _check_prefix(cls, value: SecretStr) -> SecretStr:
        """빈 값이나 다른 서비스의 키를 요청 전에 걸러 낸다."""
        if not value.get_secret_value().startswith("grk_"):
            raise ValueError("GENRANK_API_KEY는 grk_로 시작해야 한다")
        return value
