import asyncio
import base64
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest

from apps.auth import token_subject, verify_user
from apps.config import load_settings
from sdk.application_management import ApplicationDetails, followup, followup_draft
from sdk.core.enums import ApplicationStatus
from sdk.core.models.applications import ApplicationRecord


def test_followup_requires_confirmed_application_and_wait() -> None:
    now = datetime.now(UTC)
    application = ApplicationRecord(
        user_id=uuid4(), job_id=uuid4(), created_at=now, updated_at=now
    )
    observed = ApplicationDetails(
        applied_at=now - timedelta(days=8), note="Private interview speculation"
    )
    assert not followup(application, observed, now).available
    applied = application.model_copy(
        update={"status": ApplicationStatus.APPLIED_MANUALLY}
    )
    assert not followup(applied, ApplicationDetails(applied_at=now), now).available
    result = followup_draft(uuid4(), applied, "Engineer", observed, now)
    assert "Private" not in result.body and result.recipient is None


def token(payload: dict[str, object], alg: str = "ES256") -> str:
    def encode(value: object) -> str:
        return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")

    return f"{encode({'alg': alg})}.{encode(payload)}.signature"


@pytest.mark.parametrize("valid_remote", [False, True])
def test_auth_pins_claims_and_requires_authoritative_remote_user(
    valid_remote: bool,
) -> None:
    owner = uuid4()
    now = int(datetime.now(UTC).timestamp())
    issuer = "https://fixture.example.org/auth/v1"
    payload = {
        "iss": issuer,
        "aud": "authenticated",
        "role": "authenticated",
        "sub": str(owner),
        "session_id": str(uuid4()),
        "iat": now - 1,
        "exp": now + 300,
    }
    assert token_subject(token(payload, "none"), issuer, now, ("ES256",)) is None
    assert (
        token_subject(token(payload | {"aud": "other"}), issuer, now, ("ES256",))
        is None
    )
    assert token_subject(token(payload | {"exp": now}), issuer, now, ("ES256",)) is None
    assert (
        token_subject(
            token(payload | {"iss": "https://elsewhere.example/auth/v1"}),
            issuer,
            now,
            ("ES256",),
        )
        is None
    )
    assert (
        token_subject(
            token(payload | {"role": "service_role"}), issuer, now, ("ES256",)
        )
        is None
    )
    settings = load_settings(
        env_file=None,
        environ={
            "SUPABASE_AUTH_ENABLED": "true",
            "SUPABASE_URL": "https://fixture.example.org",
            "SUPABASE_PUBLISHABLE_KEY": "fixture-publishable",
        },
    )

    async def exercise() -> None:
        def remote(request: httpx.Request) -> httpx.Response:
            assert str(request.url) == issuer + "/user"
            assert request.headers["apikey"] == "fixture-publishable"
            assert request.headers["Authorization"] == "Bearer " + token(payload)
            return httpx.Response(200 if valid_remote else 401, json={"id": str(owner)})

        async with httpx.AsyncClient(transport=httpx.MockTransport(remote)) as client:
            result = await verify_user(settings, token(payload), client)
            assert result == (owner if valid_remote else None)

    asyncio.run(exercise())
