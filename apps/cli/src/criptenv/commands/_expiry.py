"""How long a new credential lives, shared by `ci tokens create` and `api-keys create`."""

from __future__ import annotations

import click

DEFAULT_DAYS = 90


def days_or_never(days: int | None, no_expiry: bool) -> int | None:
    """Days to send, or None for a credential that never expires, which has to be asked for."""
    if no_expiry and days is not None:
        raise click.UsageError("Use either a number of days or --no-expiry, not both.")
    return None if no_expiry else (days if days is not None else DEFAULT_DAYS)


def expiry_line(expires_at: str | None) -> str:
    if expires_at:
        return f"  Expires: {str(expires_at)[:10]} (use --no-expiry for one that never does)"
    return "  Expires: never. It works until someone revokes it."
