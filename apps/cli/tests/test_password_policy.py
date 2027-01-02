"""New vault passwords: the same ones the dashboard refuses."""
import json
from pathlib import Path

import pytest

from criptenv.crypto.password_policy import COMMON_WORDS, password_strength, vault_password_problem

WEB = Path(__file__).resolve().parents[3] / "apps/web/src/lib/security"


@pytest.mark.parametrize("password,level", json.loads((WEB / "__tests__/password-vectors.json").read_text(encoding="utf-8")))
def test_strength_matches_the_dashboard(password, level):
    assert password_strength(password) == level


def test_the_word_list_is_the_dashboards():
    assert list(COMMON_WORDS) == json.loads((WEB / "common-words.json").read_text(encoding="utf-8"))


def test_problem_is_length_first_then_common():
    assert "at least 12" in vault_password_problem("tR7#kQ9zLw2")
    assert "easy to guess" in vault_password_problem("VaultPassw0rd!")
    assert vault_password_problem("girafa azul come pastel") is None
