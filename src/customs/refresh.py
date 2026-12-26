"""새로 끝난 측정이 있으면 기록을 하나 더한다. 실행: python -m customs.refresh"""

import logging
from pathlib import Path
from typing import Protocol

from customs.check import save_check
from customs.edition import latest_edition, make_edition
from customs.genrank import GenRankClient, GenRankError, Json
from customs.match import Matcher
from customs.settings import Settings
from customs.verdict import load_catalog, load_rules

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]


class Client(Protocol):
    """갱신에 쓰는 API 호출."""

    def runs(self, weeks: int = 8) -> Json:
        """주별 측정 상태."""

    def question_results(self, slugs: list[str]) -> Json:
        """질문별 최신 결과."""


def refresh(client: Client, data_dir: Path) -> bool:
    """새 기록을 저장했으면 True. 새 측정이 없으면 호출 한 번으로 끝난다.

    잠깐 안 되는 실패는 지난 기록을 그대로 쓰면 되므로 멈추지 않고, 화면에 알릴 기록만 남긴다.
    키가 막힌 것처럼 기다려도 풀리지 않는 실패는 그대로 올려 보낸다.
    """
    try:
        changed = _refresh(client, data_dir)
    except GenRankError as error:
        if error.status is None or error.status == 429 or error.status >= 500:
            logger.warning("새 측정을 받지 못해 지난 기록을 쓴다: %s", error)
            save_check(data_dir, ok=False)
            return False
        raise
    save_check(data_dir, ok=True)
    return changed


def _refresh(client: Client, data_dir: Path) -> bool:
    editions = data_dir / "editions"
    current = latest_edition(editions).week_start.isoformat()
    runs = client.runs()
    finished = [r["week_start"] for r in runs["runs"] if r["status"] == "completed"]
    if max(finished, default="") <= current:
        logger.info("새로 끝난 측정이 없다. 지금 기록: %s", current)
        return False

    catalog = load_catalog(data_dir / "products.json")
    matcher = Matcher(catalog.products, load_rules(data_dir / "rules.json"))
    results = client.question_results([q.slug for q in catalog.questions])
    edition = make_edition(runs, results, matcher)
    path = editions / f"{edition.week_start}.json"
    path.write_text(edition.model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n")
    logger.info("새 측정을 저장했다: %s", path.name)
    return True


if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    refresh(GenRankClient(Settings().genrank_api_key, ROOT / ".cache" / "genrank"), ROOT / "data")
