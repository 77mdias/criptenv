"""`cache` commands: inspect, refresh and delete the encrypted offline cache."""

import click

from criptenv import cache
from criptenv.commands.import_export import CACHE_OFF, export_entries_remote


def _policy() -> cache.Policy:
    policy = cache.policy()
    if policy is None:
        raise click.ClickException(CACHE_OFF)
    return policy


@click.group("cache")
def cache_group():
    """Encrypted offline cache, for starts while the server is down.

    Off unless CRIPTENV_CACHE_DIR points to a persistent directory.
    """


@cache_group.command("status")
def cache_status():
    """Show what is cached: age, version and origin. Never secret names or values.

    \b
    Examples:
        criptenv cache status
    """
    policy = _policy()
    then = "accepted with a warning" if policy.allow_stale else "refused"
    click.echo(f"Directory: {policy.directory}")
    click.echo(f"Limit:     {cache.format_age(policy.max_age)}, older is {then}")
    click.echo("")

    good, bad = cache.entries(policy)
    if not good and not bad:
        click.echo("Nothing cached yet. It is written on the next successful read.")
        return

    for entry in good:
        if entry.environment_gone:
            state = click.style("environment expired", fg="red")
        elif entry.is_stale(policy.max_age):
            state = click.style("too old", fg="yellow" if policy.allow_stale else "red")
        else:
            state = click.style("ready", fg="green")
        project = entry.header["project"]
        click.echo(f"{project['name'] or project['id']} / {entry.environment['name']}: {state}")
        click.echo(f"  Fetched: {entry.describe()}")
        click.echo(f"  From:    {entry.header['api_url']}")
        click.echo(f"  Project: {project['id']}")
    for path, reason in bad:
        click.echo(f"{path.name}: " + click.style(f"unusable, {reason}", fg="red"))


@cache_group.command("refresh")
@click.option("--env", "-e", "env_name", default=None, help="Environment name or ID")
@click.option("--project", "-p", default=None, help="Project name or ID")
def cache_refresh(env_name: str | None, project: str | None):
    """Fetch the environment and rewrite its cache, without running anything.

    Secrets are only read when an app starts, so the cache of an app that never
    restarts gets old. Run this every few hours next to it.

    \b
    Examples:
        criptenv cache refresh -e production -p <project-id>
    """
    entries = export_entries_remote(env_name, project, require_cache=True)
    click.echo(f"✓ Cache refreshed ({len(entries)} secret(s))")


@cache_group.command("clear")
@click.option("--env", "-e", "env_name", default=None, help="Only this environment (name or ID)")
@click.option("--project", "-p", default=None, help="Only this project (name or ID)")
def cache_clear(env_name: str | None, project: str | None):
    """Delete cached environments. Without options, all of them.

    \b
    Examples:
        criptenv cache clear
        criptenv cache clear -p <project-id> -e production
    """
    click.echo(f"✓ Deleted {cache.clear(_policy(), project, env_name)} file(s)")
