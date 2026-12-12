"""Shared immutable Pydantic wire model."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from sdk.core.version import SCHEMA_VERSION


class DomainModel(BaseModel):
    """Validate incoming data without retaining undeclared fields."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
        validate_default=True,
        revalidate_instances="always",
    )
    schema_version: Literal["1.0"] = SCHEMA_VERSION
