from datetime import UTC, datetime

import pytest

from sdk.company.entity_resolution import companies, normalize_name, review
from sdk.core.models.companies import CompanyIdentity


def test_names_generate_candidates_without_merging_records() -> None:
    first = CompanyIdentity(official_name="Fictional Labs Ltd.")
    second = CompanyIdentity(official_name="Fictional Labs")
    now = datetime.now(UTC)
    match = companies(first, second, (), now)
    assert normalize_name(first.official_name) == "fictional labs"
    assert match.decision == "suggested"
    assert match.subject_id != match.candidate_id
    with pytest.raises(ValueError):
        review(match, "confirm", "same name", now)
    prior = review(match, "reject", "insufficient evidence", now)
    assert review(match, "reverse", "new observations", now, prior).reverses == prior.id
