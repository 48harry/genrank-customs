"""GenRank API 호출과 페이지 주소. ETag로 저장본을 다시 쓰고, 한도에 걸리면 한 번만 다시 부른다."""

import hashlib
import json
import logging
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

logger = logging.getLogger(__name__)

BASE_URL = "https://www.genrank.com/api/v2"
LANGUAGE = "ja"
# 일본어 지수를 보여 주는 곳. 주소 모양의 근거는 docs/api-check.md에 있다.
SITE_URL = "https://www.genrank.com/ja-jp"
# 분당 한도는 1분 안에 풀린다. 이보다 길면 하루나 한 달 한도이니 기다리지 않는다.
MAX_WAIT_SECONDS = 60

Json = dict[str, Any]


def page_url(kind: Literal["q", "e", "c"], slug: str) -> str:
    """질문(q), 제품(e), 분류(c)를 사람이 볼 수 있는 GenRank 페이지 주소."""
    return f"{SITE_URL}/{kind}/{quote(slug, safe='')}"


class GenRankError(Exception):
    """쓸 수 있는 응답을 받지 못했다. 응답 자체가 없으면 status가 None이다."""

    def __init__(self, message: str, *, status: int | None = None, code: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


class _Saved(BaseModel):
    """저장본 한 건."""

    etag: str
    body: Json


class GenRankClient:
    """일본어 지수를 읽는 클라이언트."""

    def __init__(
        self,
        api_key: SecretStr,
        cache_dir: Path,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._cache_dir = cache_dir
        self._sleep = sleep
        self._http = httpx.Client(
            headers={"Authorization": f"Bearer {api_key.get_secret_value()}"},
            timeout=30,
            transport=transport,
        )

    def runs(self, weeks: int = 8) -> Json:
        """주별 측정 상태를 읽는다. 1건이 차감된다."""
        return self._get("/runs", {"weeks": str(weeks)})

    def question_results(self, slugs: Sequence[str]) -> Json:
        """질문별 최신 결과를 읽는다. 질문 수만큼 차감된다."""
        return self._get("/questions/results", {"slugs": ",".join(slugs)})

    def category_rankings(self, key: str, limit: int = 100) -> Json:
        """분류 순위를 읽는다. 1건이 차감된다."""
        return self._get(f"/categories/{key}/rankings", {"limit": str(limit)})

    def _get(self, path: str, params: dict[str, str]) -> Json:
        params = {"language": LANGUAGE, **params}
        cache_file = self._cache_file(path, params)
        saved = _load(cache_file)
        headers = {"If-None-Match": saved.etag} if saved else {}

        response = self._send(path, params, headers)
        wait = _retry_wait(response)
        if wait is not None:
            logger.warning("GenRank 분당 한도에 걸려 %.0f초 뒤 다시 부른다: %s", wait, path)
            self._sleep(wait)
            response = self._send(path, params, headers)

        if response.status_code == 304 and saved:
            logger.info("바뀐 것이 없어 저장본을 쓴다: %s", path)
            return saved.body
        body = _json_object(response)
        if response.status_code != 200 or body is None:
            code = body.get("code") if body else None
            message = body.get("error") if body else "JSON 객체가 아닌 응답"
            raise GenRankError(
                f"{path}: {response.status_code} {message}", status=response.status_code, code=code
            )
        if etag := response.headers.get("ETag"):
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(_Saved(etag=etag, body=body).model_dump_json(), encoding="utf-8")
        return body

    def _send(self, path: str, params: dict[str, str], headers: dict[str, str]) -> httpx.Response:
        try:
            response = self._http.get(BASE_URL + path, params=params, headers=headers)
        except httpx.HTTPError as error:
            raise GenRankError(f"{path}: 연결 실패 ({type(error).__name__})") from error
        logger.info(
            "GenRank %s %s, 오늘 남은 건수 %s",
            path,
            response.status_code,
            response.headers.get("X-Quota-Remaining", "모름"),
        )
        return response

    def _cache_file(self, path: str, params: dict[str, str]) -> Path:
        request = json.dumps([path, sorted(params.items())])
        return self._cache_dir / f"{hashlib.sha256(request.encode()).hexdigest()[:16]}.json"


def _load(path: Path) -> _Saved | None:
    """저장본을 읽는다. 없거나 깨졌으면 None이다."""
    try:
        return _Saved.model_validate_json(path.read_bytes())
    except (FileNotFoundError, ValidationError):
        return None


def _json_object(response: httpx.Response) -> Json | None:
    try:
        body = response.json()
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def _retry_wait(response: httpx.Response) -> float | None:
    """다시 불러 볼 만한 429일 때만 기다릴 시간을 돌려준다."""
    if response.status_code != 429:
        return None
    body = _json_object(response)
    if body and body.get("code") == "QUOTA_EXCEEDED":
        return None
    try:
        wait = float(response.headers.get("Retry-After", ""))
    except ValueError:
        return None
    return wait if 0 <= wait <= MAX_WAIT_SECONDS else None
