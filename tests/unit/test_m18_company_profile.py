from datetime import UTC, datetime

from sdk.company.intelligence import profile
from sdk.core.models.companies import CompanyIdentity


def test_unverified_company_name_does_not_generate_department_or_careers() -> None:
    record = CompanyIdentity(official_name="Fictional Inc.")
    result = profile(record, (), datetime.now(UTC))
    assert result.observed_name == "Fictional Inc."
    assert (
        result.official_name is None
        and not result.departments
        and result.careers_url is None
    )
    assert result.status == "partial"
    assert "technology" in result.information_gaps
