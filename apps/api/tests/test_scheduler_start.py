"""The scheduler really starts with the app: a mistake in main.py is only logged there, and no job would run."""
import asyncio

import pytest

from app.config import settings
from app.jobs import expiration_check, scheduler
from main import app, lifespan


@pytest.mark.asyncio
async def test_expirations_are_checked_as_soon_as_the_scheduler_starts(monkeypatch):
    """Not one interval later: with a day between runs, every deploy put the next one a day away."""
    ran = asyncio.Event()

    async def check():
        ran.set()

    monkeypatch.setattr(settings, "SCHEDULER_ENABLED", True)
    monkeypatch.setattr(scheduler, "_scheduler_instance", None)
    monkeypatch.setattr(expiration_check, "create_session_scoped_scheduler_job", lambda session_factory: check)
    async with lifespan(app):
        await asyncio.wait_for(ran.wait(), timeout=5)
        jobs = {job.id for job in scheduler.get_scheduler().scheduler.get_jobs()}
    assert {"expiration_check", "session_cleanup", "environment_cleanup", "deploy_due"} <= jobs
