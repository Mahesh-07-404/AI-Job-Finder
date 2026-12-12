"""Typed client for the owner-scoped v1 API."""

from collections.abc import Callable
from typing import Self
from uuid import UUID

import httpx
from pydantic import TypeAdapter

from sdk.application_management import (
    ApplicationDetails,
    DraftEdit,
    DraftVersion,
    FollowUp,
    StatusUpdate,
)
from sdk.career import CandidateRecord, CareerArtifact
from sdk.core.models.applications import ApplicationRecord, ApplicationStatusChange
from sdk.core.models.outreach import OutreachDraft
from sdk.workflows.models import WorkflowProgress


class HiringClient:
    def __init__(
        self,
        base_url: str,
        token: Callable[[], str],
        *,
        timeout: float = 10,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._token = token
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            trust_env=False,
            follow_redirects=False,
            transport=transport,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self._client.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: object = None,
        key: str | None = None,
        params: dict[str, int] | None = None,
    ) -> httpx.Response:
        headers = {"Authorization": "Bearer " + self._token()}
        if key:
            headers["Idempotency-Key"] = key
        response = self._client.request(
            method, path, json=body, headers=headers, params=params
        )
        response.raise_for_status()
        return response

    def applications(
        self, *, offset: int = 0, limit: int = 50
    ) -> tuple[ApplicationRecord, ...]:
        response = self._request(
            "GET", "/v1/applications", params={"offset": offset, "limit": limit}
        )
        return TypeAdapter(tuple[ApplicationRecord, ...]).validate_json(
            response.content
        )

    def save_application(self, job_id: UUID) -> ApplicationRecord:
        return ApplicationRecord.model_validate_json(
            self._request("POST", f"/v1/applications/jobs/{job_id}").content
        )

    def set_status(
        self, application_id: UUID, update: StatusUpdate
    ) -> ApplicationRecord:
        response = self._request(
            "POST",
            f"/v1/applications/{application_id}/status",
            body=update.model_dump(mode="json"),
        )
        return ApplicationRecord.model_validate_json(response.content)

    def timeline(self, application_id: UUID) -> tuple[ApplicationStatusChange, ...]:
        response = self._request("GET", f"/v1/applications/{application_id}/timeline")
        return TypeAdapter(tuple[ApplicationStatusChange, ...]).validate_json(
            response.content
        )

    def set_details(
        self, application_id: UUID, details: ApplicationDetails
    ) -> ApplicationDetails:
        response = self._request(
            "PUT",
            f"/v1/applications/{application_id}/details",
            body=details.model_dump(mode="json"),
        )
        return ApplicationDetails.model_validate_json(response.content)

    def followup_ready(self, application_id: UUID) -> FollowUp:
        return FollowUp.model_validate_json(
            self._request("GET", f"/v1/applications/{application_id}/follow-up").content
        )

    def followup(
        self, application_id: UUID, profile_id: UUID, key: str
    ) -> OutreachDraft:
        response = self._request(
            "POST", f"/v1/applications/{application_id}/follow-up/{profile_id}", key=key
        )
        return OutreachDraft.model_validate_json(response.content)

    def edit_draft(self, draft_id: UUID, edit: DraftEdit) -> DraftVersion:
        response = self._request(
            "PUT", f"/v1/drafts/{draft_id}", body=edit.model_dump(mode="json")
        )
        return DraftVersion.model_validate_json(response.content)

    def profile(self, profile_id: UUID) -> CandidateRecord:
        return CandidateRecord.model_validate_json(
            self._request("GET", f"/v1/career/profiles/{profile_id}").content
        )

    def artifact(self, run_id: UUID) -> CareerArtifact:
        return CareerArtifact.model_validate_json(
            self._request("GET", f"/v1/career/artifacts/{run_id}").content
        )

    def progress(self, run_id: UUID) -> WorkflowProgress:
        return WorkflowProgress.model_validate_json(
            self._request("GET", f"/v1/career/runs/{run_id}").content
        )
