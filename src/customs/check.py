"""새 측정을 언제 확인했고 그때 GenRank가 답했는지. 화면이 이 기록을 그대로 알린다."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict

FILE = "check.json"
KST = timezone(timedelta(hours=9))


class Check(BaseModel):
    """확인 한 번의 기록."""

    model_config = ConfigDict(frozen=True)

    checked_at: datetime
    ok: bool

    @property
    def when(self) -> str:
        """한국 시간으로 적은 때. 12월 27일 10:17처럼 적는다."""
        time = self.checked_at.astimezone(KST)
        return f"{time.month}월 {time.day}일 {time:%H:%M}"


def save_check(data_dir: Path, *, ok: bool) -> None:
    """방금 확인한 결과를 남긴다."""
    check = Check(checked_at=datetime.now(UTC).replace(microsecond=0), ok=ok)
    (data_dir / FILE).write_text(check.model_dump_json() + "\n", encoding="utf-8", newline="\n")


def load_check(data_dir: Path) -> Check | None:
    """마지막 확인 기록을 읽는다. 키 없이 만든 사이트에는 없다."""
    path = data_dir / FILE
    return Check.model_validate_json(path.read_bytes()) if path.exists() else None
