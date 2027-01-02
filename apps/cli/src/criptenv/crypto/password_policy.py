"""Which passwords a new vault may have. Existing vaults open with whatever password they have.

The server never sees the password, so each client enforces this. The dashboard has the same rule in
apps/web/src/lib/security/password-strength.ts: change both (tests/test_password_policy.py checks it).
"""

from __future__ import annotations

import math
import re
import unicodedata

MIN_LENGTH = 12

# Longest first: the alternation takes the first that fits. Written as they read once _LEET is undone:
# "iq2weear" is 1q2w3e4r. A module, not a data file: the single binary
# only carries code.
COMMON_WORDS = (
    "administrador", "administrator", "corinthians", "bienvenido", "computador", "contrasena", "felicidade", "passphrase",
    "qwertyuiop", "asdfghjkl", "instagram", "palmeiras", "baseball", "iq2weear", "iqaz2wsx", "zaqi2wsx", "bemvindo", "changeme", "computer",
    "criptenv", "cruzeiro", "facebook", "flamengo", "football", "iloveyou", "internet", "password",
    "princesa", "princess", "proyecto", "saopaulo", "starwars", "sunshine", "superman", "tequiero",
    "whatsapp", "company", "default", "empresa", "example", "exemplo", "familia", "futebol",
    "letmein", "michael", "pokemon", "project", "projeto", "secreto", "segredo", "usuario",
    "welcome", "zxcvbnm", "access", "acesso", "asdfgh", "batman", "boveda", "brasil",
    "brazil", "dragon", "family", "google", "gremio", "jordan", "master", "mestre",
    "monkey", "naruto", "passwd", "prueba", "qazwsx", "qwerty", "santos", "secret",
    "shadow", "soccer", "zxcvbn", "admin", "clave", "cofre", "hello", "jesus",
    "login", "mudar", "senha", "teamo", "teste", "vasco", "vault", "amor",
    "asdf", "deus", "love", "pass", "root", "test", "user", "abc",
)
_COMMON = re.compile("|".join(COMMON_WORDS))
_YEAR = re.compile(r"(?:19|20)[0-9][0-9]")
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})


def password_strength(password: str) -> str:
    """weak, fair, good or strong: alphabet size times useful length, in bits. Common words, years, repeats
    and sequences (aaa, 1234) count as one character."""
    plain = "".join(c for c in unicodedata.normalize("NFD", password) if not unicodedata.category(c).startswith("M")).lower()
    unmasked = plain.translate(_LEET)
    cuts: set[int] = set()
    for match in (*_COMMON.finditer(unmasked), *_YEAR.finditer(plain)):
        cuts.update(range(match.start() + 1, match.end()))
    useful = sum(
        1 for i in range(len(plain)) if i not in cuts and not (i > 0 and abs(ord(plain[i]) - ord(plain[i - 1])) <= 1)
    )
    alphabet = sum(
        size for pattern, size in (("[a-z]", 26), ("[A-Z]", 26), ("[0-9]", 10), ("[^A-Za-z0-9]", 33))
        if re.search(pattern, password)
    )
    bits = useful * math.log2(alphabet or 1)
    return "weak" if bits < 40 else "fair" if bits < 60 else "good" if bits < 80 else "strong"


def vault_password_problem(password: str) -> str | None:
    """Why this cannot be a new vault password, ready to show, or None."""
    if len(password) < MIN_LENGTH:
        return f"Vault password must be at least {MIN_LENGTH} characters"
    if password_strength(password) == "weak":
        return "This vault password is easy to guess (common words, repeats or sequences). Use a phrase with more words"
    return None
