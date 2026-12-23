"""제조사 공식 제품 페이지 주소. 자료는 data/official-pages.json에 있다."""

from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class OfficialPage(BaseModel):
    """약 하나의 공식 제품 페이지. 제조사가 링크 조건을 두지 않은 곳만 적는다."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    product_id: str
    url: str
    checked_at: date


class _OfficialFile(BaseModel):
    pages: tuple[OfficialPage, ...]


def load_official_pages(path: Path) -> tuple[OfficialPage, ...]:
    """공식 페이지 목록을 읽는다."""
    return _OfficialFile.model_validate_json(path.read_bytes()).pages
