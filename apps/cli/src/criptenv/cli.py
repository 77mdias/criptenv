"""CriptEnv CLI - Entry point"""

import click

from criptenv import __version__
from criptenv.commands.cache import cache_group
from criptenv.commands.init import init_command
from criptenv.commands.login import login_command, logout_command
from criptenv.commands.secrets import (
    set_command, get_command, list_command, delete_command, unset_command,
    rotate_command, secrets_group, rotation_group,
)
from criptenv.commands.sync import push_command, pull_command
from criptenv.commands.environments import env_group
from criptenv.commands.projects import projects_group
from criptenv.commands.doctor import doctor_command
from criptenv.commands.emergency import emergency_group
from criptenv.commands.import_export import import_command, export_command
from criptenv.commands.run_diff import run_command, diff_command
from criptenv.commands.ci import ci_group
from criptenv.commands.integrations import integrations_group
from criptenv.commands.members import members_group
from criptenv.commands.invites import invites_group
from criptenv.commands.audit import audit_group
from criptenv.commands.api_keys import api_keys_group
from criptenv.commands.use import use_command
from criptenv.commands.status import status_command
from criptenv.commands.sessions import sessions_command
from criptenv.commands.completion import completion_command
from criptenv.commands.auth import auth_group, profile_group, two_fa_group


@click.group()
@click.version_option(version=__version__, prog_name="criptenv")
def main():
    """CriptEnv - Zero-Knowledge secret management.

    All secrets are encrypted client-side before storage.
    The server NEVER sees plaintext.
    """
    pass


# Register commands
main.add_command(init_command)
main.add_command(login_command)
main.add_command(logout_command)
main.add_command(set_command)
main.add_command(get_command)
main.add_command(list_command, name="list")
main.add_command(delete_command)
main.add_command(unset_command)
main.add_command(rotate_command)  # M3.5: Rotation
main.add_command(push_command)
main.add_command(pull_command)
main.add_command(env_group)
main.add_command(projects_group)
main.add_command(doctor_command)
main.add_command(import_command, name="import")
main.add_command(export_command)
main.add_command(run_command)
main.add_command(diff_command)
main.add_command(cache_group)  # Encrypted offline cache
main.add_command(emergency_group)  # Break-glass export
main.add_command(ci_group)
main.add_command(rotation_group)  # M3.5: Rotation group
main.add_command(secrets_group)  # M3.5: Extended secrets commands
main.add_command(integrations_group)  # M3.2: Cloud integrations
main.add_command(members_group)  # Team management
main.add_command(invites_group)  # Invite management
main.add_command(audit_group)  # Audit logs
main.add_command(api_keys_group)  # API keys
main.add_command(use_command)  # Project context
main.add_command(status_command)  # CLI status
main.add_command(sessions_command)  # Session management
main.add_command(completion_command)  # Shell completion
main.add_command(auth_group)  # Auth management
main.add_command(profile_group)  # Profile management
main.add_command(two_fa_group)  # 2FA management


if __name__ == "__main__":
    main()
