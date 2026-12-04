from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import uuid
from collections import defaultdict
from typing import Any
from urllib.parse import quote

import redis
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from libs.schemas import StudentProfile
from services.profile.repositories import PostgresRepository, RedisCacheRepository

LOGGER = logging.getLogger("profile")


class UserAlreadyExists(Exception):
    pass


class UserNotFound(Exception):
    pass


class ProfileNotFound(Exception):
    pass


class ProfileService:
    def __init__(self, database_url: str, redis_url: str, cache_ttl_seconds: int = 3600):
        self.engine = create_engine(database_url, pool_pre_ping=True)
        self.postgres = PostgresRepository(self.engine)
        self.redis_client = redis.Redis.from_url(redis_url, decode_responses=True)
        self.cache = RedisCacheRepository(self.redis_client, cache_ttl_seconds)
        self.cache_ttl_seconds = cache_ttl_seconds
        self.password_hasher = PasswordHasher()
        self._cache_counts: dict[str, int] = defaultdict(int)

    @classmethod
    def from_env(cls) -> "ProfileService":
        database_url = os.environ.get("DATABASE_URL")
        redis_url = os.environ.get("REDIS_URL")
        if not database_url:
            raise RuntimeError("DATABASE_URL is required")
        if not redis_url:
            raise RuntimeError("REDIS_URL is required")
        return cls(database_url, redis_url, int(os.environ.get("M2_CACHE_TTL_SECONDS", "3600")))

    @staticmethod
    def normalize_email(email: str) -> str:
        normalized = email.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
            raise ValueError("email format is invalid")
        return normalized

    def register_user(self, email: str, password: str) -> dict[str, str]:
        email = self.normalize_email(email)
        if len(password) < 10 or len(password) > 256:
            raise ValueError("password must contain 10 to 256 characters")
        user_id = f"u_{uuid.uuid4().hex}"
        encoded = self.password_hasher.hash(password)
        try:
            return self.postgres.create_user(user_id, email, encoded)
        except IntegrityError as exc:
            raise UserAlreadyExists(email) from exc

    def authenticate(self, email: str, password: str) -> dict[str, str] | None:
        user = self.postgres.get_user_by_email(self.normalize_email(email))
        if user is None:
            return None
        try:
            valid = self.password_hasher.verify(user["password_hash"], password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return None
        if not valid:
            return None
        return {"id": user["id"], "email": user["email"]}

    def save_profile(self, user_id: str, profile: StudentProfile) -> dict[str, Any]:
        if profile.user_id != user_id:
            raise ValueError("profile user_id must match the path user_id")
        data = profile.model_dump(mode="json")
        try:
            version = self.postgres.save_profile(data)
        except IntegrityError as exc:
            raise UserNotFound(user_id) from exc
        return {"profile": profile.model_dump(mode="json"), "profile_version": version}

    def get_profile(self, user_id: str) -> dict[str, Any] | None:
        result = self.postgres.get_profile(user_id)
        if result is None:
            return None
        profile, version = result
        return {"profile": profile, "profile_version": version}

    @staticmethod
    def cache_key(scope: str, key: str, profile_version: int, rubric_version: str) -> str:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return f"m2:{scope}:pv:{profile_version}:rv:{quote(rubric_version, safe='')}:{digest}"

    def cache_get(self, scope: str, key: str, *, profile_version: int, rubric_version: str) -> dict[str, Any]:
        redis_key = self.cache_key(scope, key, profile_version, rubric_version)
        value = self.cache.get(redis_key)
        hit = value is not None
        self._cache_counts["hits" if hit else "misses"] += 1
        LOGGER.info("cache_lookup scope=%s profile_version=%s rubric_version=%s cache_hit=%s", scope, profile_version, rubric_version, str(hit).lower())
        return {"cache_hit": hit, "value": json.loads(value) if value is not None else None}

    def cache_set(self, scope: str, key: str, *, profile_version: int, rubric_version: str, value: dict[str, Any]) -> None:
        redis_key = self.cache_key(scope, key, profile_version, rubric_version)
        self.cache.set(redis_key, json.dumps(value, separators=(",", ":"), ensure_ascii=False))
        LOGGER.info("cache_write scope=%s profile_version=%s rubric_version=%s cache_hit=false", scope, profile_version, rubric_version)

    def ping(self) -> None:
        with self.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        self.cache.ping()

    def metrics(self) -> dict[str, int]:
        return {"hits": self._cache_counts["hits"], "misses": self._cache_counts["misses"]}

    def dispose(self) -> None:
        self.cache.close()
        self.engine.dispose()
