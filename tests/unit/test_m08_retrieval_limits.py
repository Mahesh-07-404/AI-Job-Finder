import asyncio
from collections.abc import AsyncIterator

import httpx
import pytest

from providers.jobs import public_ats
from sdk.jobs.report import AnalysisInput
from sdk.jobs.resolver import resolve


@pytest.mark.parametrize("mode", ["redirect", "large", "timeout", "private"])
def test_retrieval_limits(monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    ref = resolve(
        AnalysisInput.model_validate(
            {"url": "https://job-boards.greenhouse.io/example/jobs/123"}
        )
    )
    seen: list[httpx.Request] = []

    class Body(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield b"x" * 4096

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if mode == "redirect":
            return httpx.Response(
                302, headers={"Location": "https://example.org/private"}
            )
        if mode == "timeout":
            await asyncio.sleep(1)
        return httpx.Response(
            200, stream=Body(), headers={"Content-Type": "application/json"}
        )

    original_client = httpx.AsyncClient

    def client(**kwargs: object) -> httpx.AsyncClient:
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return original_client(transport=httpx.MockTransport(handler), trust_env=False)

    async def dns(
        _host: str, _port: int, **_options: object
    ) -> list[tuple[object, ...]]:
        ip = "127.0.0.1" if mode == "private" else "8.8.8.8"
        return [(0, 0, 0, "", (ip, 443))]

    async def run() -> None:
        monkeypatch.setattr(httpx, "AsyncClient", client)
        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", dns)
        with pytest.raises(public_ats.SourceUnavailable):
            await public_ats.retrieve(
                ref, timeout_seconds=0.03, max_bytes=1024, redirects=2
            )

    asyncio.run(run())
    if mode == "private":
        assert not seen
    else:
        assert len(seen) == 1 and seen[0].url.host == "8.8.8.8"
        assert seen[0].headers["host"] == "boards-api.greenhouse.io"
        assert seen[0].extensions["sni_hostname"] == "boards-api.greenhouse.io"
