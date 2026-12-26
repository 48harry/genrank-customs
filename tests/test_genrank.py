"""GenRank 클라이언트 테스트. 실제 API는 부르지 않는다."""

from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from customs.genrank import GenRankClient, GenRankError, page_url


class Harness:
    """가짜 서버로 보낸 요청과 기다린 시간을 기록한다."""

    def __init__(self, cache_dir: Path, *responses: httpx.Response | Exception) -> None:
        self.requests: list[httpx.Request] = []
        self.sleeps: list[float] = []
        self._responses = list(responses)
        self.client = GenRankClient(
            SecretStr("grk_test"),
            cache_dir,
            transport=httpx.MockTransport(self._handle),
            sleep=self.sleeps.append,
        )

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def rate_limited(code: str = "RATE_LIMITED", retry_after: str = "23") -> httpx.Response:
    return httpx.Response(
        429, headers={"Retry-After": retry_after}, json={"error": "too many", "code": code}
    )


def test_runs_sends_key_and_language(tmp_path: Path) -> None:
    h = Harness(tmp_path, httpx.Response(200, json={"runs": []}))

    assert h.client.runs(weeks=8) == {"runs": []}
    request = h.requests[0]
    assert request.url.path == "/api/v2/runs"
    assert dict(request.url.params) == {"language": "ja", "weeks": "8"}
    assert request.headers["Authorization"] == "Bearer grk_test"


def test_question_results_joins_slugs(tmp_path: Path) -> None:
    h = Harness(tmp_path, httpx.Response(200, json={"results": []}))

    h.client.question_results(["a-ja", "b-ja"])

    assert h.requests[0].url.path == "/api/v2/questions/results"
    assert dict(h.requests[0].url.params) == {"language": "ja", "slugs": "a-ja,b-ja"}


def test_category_rankings_path_and_limit(tmp_path: Path) -> None:
    h = Harness(tmp_path, httpx.Response(200, json={"rankings": []}))

    h.client.category_rankings("products-health-otc", limit=100)

    assert h.requests[0].url.path == "/api/v2/categories/products-health-otc/rankings"
    assert dict(h.requests[0].url.params) == {"language": "ja", "limit": "100"}


def test_304_returns_saved_body(tmp_path: Path) -> None:
    Harness(
        tmp_path, httpx.Response(200, headers={"ETag": '"v1"'}, json={"runs": [1]})
    ).client.runs()
    h = Harness(tmp_path, httpx.Response(304))

    assert h.client.runs() == {"runs": [1]}
    assert h.requests[0].headers["If-None-Match"] == '"v1"'


def test_different_requests_do_not_share_saved_body(tmp_path: Path) -> None:
    Harness(
        tmp_path, httpx.Response(200, headers={"ETag": '"v1"'}, json={"runs": [1]})
    ).client.runs(weeks=8)
    h = Harness(tmp_path, httpx.Response(200, json={"runs": [2]}))

    assert h.client.runs(weeks=4) == {"runs": [2]}
    assert "If-None-Match" not in h.requests[0].headers


def test_broken_cache_file_is_ignored(tmp_path: Path) -> None:
    Harness(
        tmp_path, httpx.Response(200, headers={"ETag": '"v1"'}, json={"runs": [1]})
    ).client.runs()
    for path in tmp_path.iterdir():
        path.write_text("{", encoding="utf-8")
    h = Harness(tmp_path, httpx.Response(200, json={"runs": [2]}))

    assert h.client.runs() == {"runs": [2]}
    assert "If-None-Match" not in h.requests[0].headers


def test_429_waits_retry_after_and_retries_once(tmp_path: Path) -> None:
    h = Harness(tmp_path, rate_limited(), httpx.Response(200, json={"runs": []}))

    assert h.client.runs() == {"runs": []}
    assert h.sleeps == [23.0]


def test_second_429_is_an_error(tmp_path: Path) -> None:
    h = Harness(tmp_path, rate_limited(), rate_limited())

    with pytest.raises(GenRankError) as caught:
        h.client.runs()

    assert (caught.value.status, caught.value.code) == (429, "RATE_LIMITED")
    assert len(h.requests) == 2


def test_quota_exceeded_is_not_waited_for(tmp_path: Path) -> None:
    """하루 한도 초과의 Retry-After는 자정까지라서 기다리지 않는다."""
    h = Harness(tmp_path, rate_limited("QUOTA_EXCEEDED", "40000"))

    with pytest.raises(GenRankError) as caught:
        h.client.runs()

    assert caught.value.code == "QUOTA_EXCEEDED"
    assert h.sleeps == []


@pytest.mark.parametrize("retry_after", ["", "soon", "-1", "3600"])
def test_unusable_retry_after_is_not_waited_for(tmp_path: Path, retry_after: str) -> None:
    h = Harness(tmp_path, rate_limited(retry_after=retry_after))

    with pytest.raises(GenRankError):
        h.client.runs()

    assert h.sleeps == []


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(401, json={"error": "bad key", "code": "UNAUTHORIZED"}),
        httpx.Response(500, text="<html>"),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json=[1]),
        httpx.Response(304),
    ],
)
def test_unusable_response_is_an_error(tmp_path: Path, response: httpx.Response) -> None:
    h = Harness(tmp_path, response)

    with pytest.raises(GenRankError) as caught:
        h.client.runs()

    assert caught.value.status == response.status_code
    assert "grk_test" not in str(caught.value)


def test_network_failure_is_an_error(tmp_path: Path) -> None:
    h = Harness(tmp_path, httpx.ConnectError("끊김"))

    with pytest.raises(GenRankError) as caught:
        h.client.runs()

    assert caught.value.status is None


def test_page_address_escapes_japanese_names() -> None:
    """slug에 일본어와 #가 될 수 있는 글자가 들어 있어 그대로 적으면 다른 주소가 된다."""
    assert page_url("q", "cold-flu-medicines-ja") == (
        "https://www.genrank.com/ja-jp/q/cold-flu-medicines-ja"
    )
    assert page_url("e", "イブa錠") == (
        "https://www.genrank.com/ja-jp/e/%E3%82%A4%E3%83%96a%E9%8C%A0"
    )
