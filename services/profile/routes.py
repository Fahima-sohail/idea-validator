from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from libs.schemas import (
    AuthenticatedUser,
    CacheReadResponse,
    CacheWriteRequest,
    CacheWriteResponse,
    ProfileRecord,
    StudentProfile,
    UserAuthRequest,
    UserCreateRequest,
    UserRecord,
)
from services.profile.service import ProfileService, UserAlreadyExists, UserNotFound


def build_router(service: ProfileService) -> APIRouter:
    router = APIRouter()

    @router.post("/users", response_model=UserRecord, status_code=201)
    def create_user(request: UserCreateRequest):
        try:
            return service.register_user(request.email, request.password)
        except UserAlreadyExists as exc:
            raise HTTPException(status_code=409, detail="user already exists") from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @router.post("/users/authenticate", response_model=AuthenticatedUser)
    def authenticate_user(request: UserAuthRequest):
        try:
            result = service.authenticate(request.email, request.password)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=401, detail="invalid credentials")
        return result

    @router.get("/profiles/{user_id}", response_model=ProfileRecord)
    def get_profile(user_id: str):
        result = service.get_profile(user_id)
        if result is None:
            raise HTTPException(status_code=404, detail="profile not set")
        return result

    @router.put("/profiles/{user_id}", response_model=ProfileRecord)
    def put_profile(user_id: str, profile: StudentProfile):
        try:
            return service.save_profile(user_id, profile)
        except UserNotFound as exc:
            raise HTTPException(status_code=404, detail="user not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @router.get("/cache/{scope}/{key}", response_model=CacheReadResponse)
    def get_cache(
        scope: Literal["verdict", "retrieval"],
        key: str,
        profile_version: int = Query(ge=1),
        rubric_version: str = Query(min_length=1),
    ):
        return service.cache_get(scope, key, profile_version=profile_version, rubric_version=rubric_version)

    @router.put("/cache/{scope}/{key}", response_model=CacheWriteResponse)
    def put_cache(scope: Literal["verdict", "retrieval"], key: str, request: CacheWriteRequest):
        service.cache_set(scope, key, profile_version=request.profile_version, rubric_version=request.rubric_version, value=request.value)
        return {"cache_hit": False, "ttl_seconds": service.cache_ttl_seconds}

    return router
