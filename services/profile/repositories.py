from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from services.profile.models import Profile, User


class PostgresRepository:
    def __init__(self, engine: Engine):
        self.engine = engine

    def create_user(self, user_id: str, email: str, password_hash: str) -> dict[str, str]:
        with Session(self.engine) as session, session.begin():
            row = User(id=user_id, email=email, password_hash=password_hash)
            session.add(row)
            session.flush()
            return {"id": row.id, "email": row.email, "created_at": row.created_at.isoformat() if row.created_at else datetime.now(timezone.utc).isoformat()}

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        with Session(self.engine) as session:
            row = session.scalar(select(User).where(User.email == email))
            if row is None:
                return None
            return {"id": row.id, "email": row.email, "password_hash": row.password_hash}

    def save_profile(self, profile: dict[str, Any]) -> int:
        with Session(self.engine) as session, session.begin():
            row = session.get(Profile, profile["user_id"])
            if row is None:
                row = Profile(
                    user_id=profile["user_id"], skills=profile["skills"], hours=profile["hours_per_week"],
                    weeks_available=profile["weeks_available"], team=profile["team_size"], compute=profile["compute"],
                    goal=profile["goal"], interests=profile["interests"], version=1,
                )
                session.add(row)
            else:
                row.skills = profile["skills"]
                row.hours = profile["hours_per_week"]
                row.weeks_available = profile["weeks_available"]
                row.team = profile["team_size"]
                row.compute = profile["compute"]
                row.goal = profile["goal"]
                row.interests = profile["interests"]
                row.version += 1
            session.flush()
            return row.version

    def get_profile(self, user_id: str) -> tuple[dict[str, Any], int] | None:
        with Session(self.engine) as session:
            row = session.get(Profile, user_id)
            if row is None:
                return None
            return ({
                "user_id": row.user_id,
                "skills": row.skills,
                "hours_per_week": row.hours,
                "weeks_available": row.weeks_available,
                "team_size": row.team,
                "compute": row.compute,
                "goal": row.goal,
                "interests": row.interests,
            }, row.version)


class RedisCacheRepository:
    def __init__(self, client, ttl_seconds: int):
        self.client = client
        self.ttl_seconds = ttl_seconds

    def get(self, key: str) -> str | None:
        return self.client.get(key)

    def set(self, key: str, value: str) -> None:
        self.client.setex(key, self.ttl_seconds, value)

    def ping(self) -> bool:
        return bool(self.client.ping())

    def close(self) -> None:
        self.client.close()
