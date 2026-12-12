"""Supabase access-token verification for owner-scoped API groups."""

import asyncio
import base64
import binascii
import json
import re
from datetime import UTC, datetime
from hmac import compare_digest
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import Depends, HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from apps.config import Settings
from apps.workflow_service import WorkflowService
from database.application_management import public_listing
from sdk.career import LOCAL_OWNER

bearer = HTTPBearer(auto_error=False)
JWT = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\Z")


def _decode(value: str) -> dict[str, object]:
    decoded = json.loads(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)))
    if not isinstance(decoded, dict):
        raise ValueError
    return decoded


def token_subject(
    token: str,
    issuer: str,
    now: int,
    algorithms: tuple[str, ...],
) -> UUID | None:
    if len(token) > 8192 or not JWT.fullmatch(token):
        return None
    try:
        header, claims, _ = token.split(".")
        if _decode(header).get("alg") not in algorithms:
            return None
        payload = _decode(claims)
        exp, iat, nbf = payload["exp"], payload["iat"], payload.get("nbf", now)
        if (
            payload.get("iss") != issuer
            or payload.get("aud") != "authenticated"
            or payload.get("role") != "authenticated"
            or payload.get("is_anonymous") is True
            or type(exp) is not int
            or type(iat) is not int
            or type(nbf) is not int
            or not iat <= now + 30
            or not nbf <= now
            or not now < exp
        ):
            return None
        UUID(str(payload["session_id"]))
        return UUID(str(payload["sub"]))
    except (ValueError, KeyError, TypeError, binascii.Error):
        return None


async def verify_user(
    settings: Settings,
    token: str,
    client: httpx.AsyncClient,
) -> UUID | None:
    config = settings.supabase
    issuer = str(config.url).rstrip("/") + "/auth/v1"
    subject = token_subject(
        token, issuer, int(datetime.now(UTC).timestamp()), config.auth_algorithms
    )
    if subject is None:
        return None
    try:
        async with (
            asyncio.timeout(5),
            client.stream(
                "GET",
                issuer + "/user",
                headers={
                    "Authorization": "Bearer " + token,
                    "apikey": config.publishable_key.get_secret_value(),
                },
                follow_redirects=False,
            ) as response,
        ):
            if response.status_code in {400, 401, 403}:
                return None
            if response.status_code != 200:
                raise HTTPException(503)
            payload = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=4096):
                if len(payload) + len(chunk) > 32768:
                    raise HTTPException(503)
                payload.extend(chunk)
        user = json.loads(payload)
        if not isinstance(user, dict) or user.get("is_anonymous") is True:
            return None
        return subject if user.get("id") == str(subject) else None
    except (ValueError, httpx.HTTPError, TimeoutError):
        raise HTTPException(503) from None


async def user_service(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
) -> WorkflowService:
    settings: Settings = request.app.state.settings
    token = credentials.credentials if credentials else ""
    if settings.supabase.auth_enabled:
        async with httpx.AsyncClient(trust_env=False, timeout=5) as client:
            owner = await verify_user(settings, token, client)
        if owner is None:
            raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})
    else:
        expected = settings.workflow.workflow_admin_token.get_secret_value()
        if not (
            settings.app_env in {"development", "testing"}
            and settings.workflow.worker_enabled
            and len(expected) >= 32
        ):
            raise HTTPException(404)
        if not compare_digest(token.encode(), expected.encode()):
            raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})
        owner = LOCAL_OWNER
    return WorkflowService(request.app.state.database, settings, owner_id=owner)


UserService = Annotated[WorkflowService, Depends(user_service)]


async def require_job(service: WorkflowService, job_id: UUID) -> None:
    if not service.settings.supabase.auth_enabled:
        return
    async with service.db.workflow_transaction() as repo:
        if await public_listing(repo, job_id) is None:
            raise HTTPException(404)
