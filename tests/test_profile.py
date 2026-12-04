from __future__ import annotations

import os
import uuid
from datetime import date

import pytest
from sqlalchemy import inspect, text

from libs.schemas import StudentProfile
from services.profile.service import ProfileService

DATABASE_URL = os.environ.get("DATABASE_URL")
REDIS_URL = os.environ.get("REDIS_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL or not REDIS_URL, reason="requires Compose Postgres and Redis; see docs/api/m2.md")


@pytest.fixture
def profile_service():
    service = ProfileService.from_env()
    service.ping()
    yield service
    service.dispose()


def sample_profile(user_id: str, **updates):
    fields = {
        "user_id": user_id,
        "skills": ["python"],
        "hours_per_week": 8,
        "weeks_available": 10,
        "team_size": 1,
        "compute": "laptop",
        "goal": "portfolio",
        "interests": ["education"],
    }
    fields.update(updates)
    return StudentProfile.model_validate(fields)


def test_password_hash_and_profile_version_round_trip(profile_service):
    email = f"profile-{uuid.uuid4().hex}@example.test"
    user = profile_service.register_user(email, "correct horse battery staple")
    assert "id" in user and "created_at" in user

    with profile_service.engine.connect() as connection:
        password_hash = connection.execute(text("SELECT hash FROM users WHERE id=:id"), {"id": user["id"]}).scalar_one()
    assert password_hash != "correct horse battery staple"
    assert "correct horse battery staple" not in password_hash
    assert profile_service.authenticate(email, "correct horse battery staple")["id"] == user["id"]
    assert profile_service.authenticate(email, "wrong password") is None

    first = profile_service.save_profile(user["id"], sample_profile(user["id"]))
    second = profile_service.save_profile(user["id"], sample_profile(user["id"], hours_per_week=12))
    assert first["profile_version"] == 1
    assert second["profile_version"] == 2
    assert second["profile"]["hours_per_week"] == 12


def test_cache_misses_when_profile_or_rubric_version_changes(profile_service):
    key = f"idea-{uuid.uuid4().hex}"
    original = {"score": 77}
    profile_service.cache_set("verdict", key, profile_version=1, rubric_version="demand@v1", value=original)

    first = profile_service.cache_get("verdict", key, profile_version=1, rubric_version="demand@v1")
    changed_profile = profile_service.cache_get("verdict", key, profile_version=2, rubric_version="demand@v1")
    changed_rubric = profile_service.cache_get("verdict", key, profile_version=1, rubric_version="demand@v2")
    assert first == {"cache_hit": True, "value": original}
    assert changed_profile == {"cache_hit": False, "value": None}
    assert changed_rubric == {"cache_hit": False, "value": None}


def test_migration_up_down_round_trip(profile_service):
    from alembic import command
    from alembic.config import Config

    config = Config("services/profile/alembic.ini")
    config.set_main_option("sqlalchemy.url", DATABASE_URL.replace("%", "%%"))
    command.upgrade(config, "head")
    expected = {"users", "profiles", "ideas", "idea_versions", "verdicts", "dimension_scores", "approvals", "traces_index", "conversations"}
    assert expected <= set(inspect(profile_service.engine).get_table_names())

    command.downgrade(config, "base")
    assert not expected.intersection(inspect(profile_service.engine).get_table_names())
    command.upgrade(config, "head")
    assert expected <= set(inspect(profile_service.engine).get_table_names())
