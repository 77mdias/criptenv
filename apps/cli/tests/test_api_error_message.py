"""An API refusal with a structured detail is shown as its message, not as a Python dict."""
import httpx
import pytest

from criptenv.api.client import CriptEnvAPIError, CriptEnvClient


@pytest.mark.asyncio
async def test_a_structured_refusal_shows_its_message(monkeypatch):
    def refuse(request):
        return httpx.Response(409, json={"detail": {"code": "ACCOUNT_OWNS_SHARED_PROJECTS", "message": "You own projects: loja."}})

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(**{**kw, "transport": httpx.MockTransport(refuse)}))
    with pytest.raises(CriptEnvAPIError) as error:
        await CriptEnvClient(base_url="http://test", session_token="t").delete_account()
    assert str(error.value) == "API error 409: You own projects: loja."
