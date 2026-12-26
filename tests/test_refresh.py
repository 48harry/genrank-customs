"""새 측정 받기 테스트. 실제 API는 부르지 않는다."""

import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from customs.check import load_check
from customs.edition import latest_edition
from customs.genrank import GenRankError, Json
from customs.refresh import refresh


class FakeClient:
    """정해 둔 응답을 돌려주고 부른 것을 기록한다."""

    def __init__(self, runs: list[Json], error: GenRankError | None = None) -> None:
        self._runs = runs
        self._error = error
        self.asked: list[str] = []

    def runs(self, weeks: int = 8) -> Json:
        if self._error:
            raise self._error
        return {"runs": self._runs}

    def question_results(self, slugs: list[str]) -> Json:
        self.asked = slugs
        return {
            "missing": [],
            "results": [
                {
                    "question": {"slug": slug, "text": "質問"},
                    "week_start": "2026-12-27",
                    "methodology_version": "7.1",
                    "models": [{"model_id": "a/b", "name": "모델 B"}],
                    "responses": [
                        {
                            "model_id": "a/b",
                            "status": "ok",
                            "response_text": "イブA錠",
                            "entities": [{"name": "イブA錠"}],
                        }
                    ],
                }
                for slug in slugs
            ],
        }


def run(week: str, status: str = "completed") -> Json:
    done = f"{week}T09:00:00Z" if status == "completed" else None
    return {"week_start": week, "status": status, "completed_at": done}


@pytest.fixture
def data_dir(tmp_path: Path, fixed_data: Path) -> Path:
    shutil.copytree(fixed_data, tmp_path / "data")
    return tmp_path / "data"


def answered(data_dir: Path) -> bool:
    """방금 남긴 확인 기록에서 GenRank가 답했는지."""
    check = load_check(data_dir)
    assert check
    assert datetime.now(UTC) - check.checked_at < timedelta(minutes=1)
    return check.ok


def test_new_edition_is_saved(data_dir: Path) -> None:
    client = FakeClient([run("2026-12-27"), run("2026-11-29")])

    assert refresh(client, data_dir) is True

    edition = latest_edition(data_dir / "editions")
    assert str(edition.week_start) == "2026-12-27"
    assert edition.questions[0].answers[0].mentions[0].product_id == "eve-a"
    assert len(client.asked) == 6
    assert answered(data_dir) is True


@pytest.mark.parametrize(
    "runs", [[], [run("2026-11-29")], [run("2026-12-27", "running"), run("2026-11-29")]]
)
def test_nothing_new_spends_one_call_only(data_dir: Path, runs: list[Json]) -> None:
    client = FakeClient(runs)

    assert refresh(client, data_dir) is False
    assert client.asked == []
    assert answered(data_dir) is True


@pytest.mark.parametrize("status", [None, 429, 503])
def test_temporary_failure_keeps_the_old_edition(data_dir: Path, status: int | None) -> None:
    client = FakeClient([], GenRankError("잠깐 안 됨", status=status))

    assert refresh(client, data_dir) is False
    assert str(latest_edition(data_dir / "editions").week_start) == "2026-11-29"
    assert answered(data_dir) is False


def test_rejected_key_is_not_hidden(data_dir: Path) -> None:
    """키가 막힌 것은 기다려도 풀리지 않으니 실패로 알려야 한다."""
    with pytest.raises(GenRankError):
        refresh(FakeClient([], GenRankError("bad key", status=401)), data_dir)
    assert load_check(data_dir) is None
