"""Rotation history says who rotated, without any value; it survives a deleted account."""
from uuid import uuid4

import pytest

from app.models.environment import Environment
from app.models.project import Project
from app.models.secret_expiration import SecretRotation
from app.models.user import User
from app.services.rotation_service import RotationService


@pytest.mark.asyncio
async def test_history_names_who_rotated_and_keeps_rotations_without_a_person(db_session):
    ana = User(id=uuid4(), email="ana@example.com", name="Ana", password_hash="")
    project = Project(id=uuid4(), owner_id=ana.id, name="auditoria-teste", slug="auditoria-teste", settings={})
    env = Environment(id=uuid4(), project_id=project.id, name="development")

    def rotation(version, user_id):
        return SecretRotation(id=uuid4(), project_id=project.id, environment_id=env.id, secret_key="API_KEY",
                              previous_version=version, new_version=version + 1, rotated_by=user_id, reason="leaked")

    db_session.add_all([ana, project, env, rotation(1, ana.id), rotation(2, None)])
    await db_session.flush()

    history = await RotationService(db_session).get_rotation_history(project.id, env.id, "API_KEY")
    assert {(item.new_version, item.rotated_by_name, item.reason) for item in history} == {(2, "Ana", "leaked"), (3, None, "leaked")}
