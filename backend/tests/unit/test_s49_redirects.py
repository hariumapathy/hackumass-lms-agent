"""S49 mocked transport tests; no live platform requests."""

import httpx
import pytest
import respx

from app.connectors.base import DownloadRef, SourceSuperseded
from app.sync.processing.storage import http_downloader


async def test_s49_t03_redirect_checks_and_permanent_cross_origin_auth_drop():
    calls = []

    async def checkpoint():
        calls.append(True)

    with respx.mock as router:
        first = router.get("https://canvas.example/file").respond(
            302, headers={"Location": "https://cdn.example/file"}
        )
        cdn = router.get("https://cdn.example/file").respond(
            302, headers={"Location": "https://canvas.example/final"}
        )
        final = router.get("https://canvas.example/final").respond(content=b"lesson")
        dl = http_downloader(
            "test-token", credential_origin="https://canvas.example", checkpoint=checkpoint
        )
        assert await dl(DownloadRef(url="https://canvas.example/file")) == b"lesson"
        assert first.calls[0].request.headers["authorization"] == "Bearer test-token"
        assert "authorization" not in cdn.calls[0].request.headers
        assert "authorization" not in final.calls[0].request.headers
        assert len(calls) >= 3


async def test_s49_t03_external_initial_url_never_gets_canvas_bearer():
    with respx.mock as router:
        target = router.get("https://cdn.example/signed-file").respond(content=b"lesson")
        dl = http_downloader("test-token", credential_origin="https://canvas.example")
        assert await dl(DownloadRef(url="https://cdn.example/signed-file")) == b"lesson"
        assert "authorization" not in target.calls[0].request.headers


async def test_s49_t03_guard_rejection_occurs_before_request():
    async def reject():
        raise SourceSuperseded()

    with respx.mock(assert_all_called=False) as router:
        target = router.get("https://canvas.example/file").respond(content=b"lesson")
        async with httpx.AsyncClient() as client:
            dl = http_downloader("test-token", client, checkpoint=reject)
            with pytest.raises(SourceSuperseded):
                await dl(DownloadRef(url="https://canvas.example/file"))
        assert not target.called


@pytest.mark.parametrize(
    "target",
    [
        "http://canvas.example/file",
        "https://canvas.example:444/file",
        "https://canvas.example:0/file",
    ],
)
async def test_s49_t03_scheme_or_port_change_drops_credentials(target):
    requests = []

    def respond(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(302, headers={"Location": target})
        assert str(request.url) == target
        return httpx.Response(200, content=b"lesson")

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        assert (
            await http_downloader("test-token", client, credential_origin="https://canvas.example")(
                DownloadRef(url="https://canvas.example/file")
            )
            == b"lesson"
        )
    assert len(requests) == 2
    assert "authorization" not in requests[1].headers


async def test_s49_t03_redirect_loop_is_bounded():
    from app.sync.processing.extract import ExtractError

    with respx.mock as router:
        loop = router.get("https://canvas.example/file").respond(302, headers={"Location": "/file"})
        with pytest.raises(ExtractError):
            await http_downloader("test-token")(DownloadRef(url="https://canvas.example/file"))
        assert loop.call_count == 11
