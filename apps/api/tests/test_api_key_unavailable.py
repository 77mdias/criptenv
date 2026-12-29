"""An API key the server could not check is not a rejected key.

With the database down, the read routes used to answer 401 "Invalid API key": the CLI told the user
to create another key, and the offline cache (used only on 5xx) stayed closed in a real outage.
"""

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.middleware.api_key_auth import InvalidApiKeyError, RevokedApiKeyError
from main import app

URL = "/api/v1/projects/00000000-0000-4000-8000-000000000001/environments"


async def _get(error: Exception):
    with patch("app.middleware.api_key_auth.validate_api_key_context", AsyncMock(side_effect=error)):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await client.get(URL, headers={"Authorization": "Bearer cek_live_ficticia"})


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [ConnectionRefusedError(111, "db-host:5432 refused"), TimeoutError()])
async def test_database_down_is_503_and_leaks_nothing(error):
    response = await _get(error)
    assert response.status_code == 503
    assert "db-host" not in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("error, detail", [
    (InvalidApiKeyError(), "Invalid API key"),
    # The CLI deletes the offline cache of a credential on this exact detail.
    (RevokedApiKeyError(), "API key has been revoked"),
])
async def test_a_rejected_key_is_still_401(error, detail):
    response = await _get(error)
    assert response.status_code == 401 and response.json()["detail"] == detail
