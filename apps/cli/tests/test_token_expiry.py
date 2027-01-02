"""New tokens and keys last 90 days unless another term, or none, is asked for."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from click.testing import CliRunner

from criptenv.cli import main

PROJECT = "00000000-0000-4000-8000-000000000123"


@pytest.fixture
def runner():
    return CliRunner()


def _create(runner, command, *extra):
    """Runs the create command; returns (result, the number of days sent to the API or "not called")."""
    client = AsyncMock()
    client.create_ci_token.return_value = {"token": "ci_fake", "token_info": {"name": "n", "scopes": ["read:secrets"]}}
    client.create_api_key.return_value = {"id": "k", "name": "n", "key": "cek_fake", "expires_at": None}
    if command == "ci":
        context = MagicMock()
        context.__enter__.return_value = (MagicMock(), None, client)
        context.__exit__.return_value = None
        with patch("criptenv.commands.ci.cli_context", return_value=context), \
                patch("criptenv.commands.ci.resolve_project_id", return_value=PROJECT):
            result = runner.invoke(main, ["ci", "tokens", "create", "--name", "n", *extra])
        call, field = client.create_ci_token.call_args, "expires_days"
    else:
        context = AsyncMock()
        context.__aenter__.return_value = (MagicMock(), None, client)
        context.__aexit__.return_value = None
        with patch("criptenv.commands.api_keys.async_cli_context", return_value=context), \
                patch("criptenv.commands.api_keys.resolve_project_id_async", AsyncMock(return_value=PROJECT)):
            result = runner.invoke(main, ["api-keys", "create", "--name", "n", *extra])
        call, field = client.create_api_key.call_args, "expires_in_days"
    return result, call.kwargs[field] if call else "not called"


@pytest.mark.parametrize("command,option", [("ci", "--expires-in"), ("key", "--expires-days")])
def test_default_term_another_term_and_never(runner, command, option):
    assert _create(runner, command)[1] == 90
    assert _create(runner, command, option, "7")[1] == 7
    result, days = _create(runner, command, "--no-expiry")
    assert days is None and "never" in result.output


@pytest.mark.parametrize("command,option", [("ci", "--expires-in"), ("key", "--expires-days")])
def test_contradictory_or_invalid_terms_create_nothing(runner, command, option):
    for extra in ((option, "30", "--no-expiry"), (option, "0")):
        result, days = _create(runner, command, *extra)
        assert result.exit_code != 0 and days == "not called"
