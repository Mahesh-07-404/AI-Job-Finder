"""Validate checked-in release evidence and fail closed when release is required."""

import argparse
import json
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

RECORD = Path(__file__).resolve().parents[1] / "evaluations/fixtures/release_gates.json"
REQUIRED = frozenset(
    {
        "functional",
        "evidence",
        "verification",
        "ai",
        "security",
        "privacy",
        "performance",
        "cost",
        "deployment",
        "recovery",
        "communication",
        "documentation",
    }
)


class Gate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    status: Literal["blocked", "fixture_verified", "verified"]
    reason: str = Field(min_length=1)


class ReleaseDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[1]
    decision: Literal["blocked", "ready"]
    gates: tuple[Gate, ...]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (
            len(self.gates) != len(REQUIRED)
            or {gate.id for gate in self.gates} != REQUIRED
        ):
            raise ValueError(
                "Release evidence must cover each required gate exactly once."
            )
        ready = all(gate.status == "verified" for gate in self.gates)
        if ready != (self.decision == "ready"):
            raise ValueError("Release decision must match the gate outcomes.")
        return self


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-ready", action="store_true")
    args = parser.parse_args()
    record = ReleaseDecision.model_validate_json(RECORD.read_text(encoding="utf-8"))
    print(
        json.dumps(
            {
                "decision": record.decision,
                "open_gates": [
                    gate.id for gate in record.gates if gate.status != "verified"
                ],
            },
            indent=2,
        )
    )
    return 2 if args.require_ready and record.decision != "ready" else 0


if __name__ == "__main__":
    raise SystemExit(main())
