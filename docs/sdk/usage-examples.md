# Core SDK examples

## Job input and budget

```python
from sdk.core import ExecutionContext, JobInput, ResearchBudget
from datetime import UTC, datetime

job = JobInput(company_name="Example Labs", job_title="Engineer")
budget = ResearchBudget(
    max_requests=8,
    max_sources=4,
    max_tokens=2_000,
    max_duration_seconds=30,
)
context = ExecutionContext(started_at=datetime.now(UTC), budget=budget)
print(job.model_dump_json())
```

## Report with no supported recruitment contact

```python
from datetime import UTC, datetime
from uuid import uuid4
from pydantic import HttpUrl
from sdk.core import HiringIntelligenceReport, ReportStatus

report = HiringIntelligenceReport(
    run_id=uuid4(),
    status=ReportStatus.NOT_FOUND,
    official_application_fallback=HttpUrl("https://example.com/careers/123"),
    created_at=datetime.now(UTC),
)
assert report.recruitment_routes == ()
assert HiringIntelligenceReport.model_validate_json(report.model_dump_json()) == report
```

## Parse wire contracts

```python
from pydantic import TypeAdapter
from sdk.core import DomainEvent, JobExtractionResult

event_schema = TypeAdapter(DomainEvent).json_schema()
result = TypeAdapter(JobExtractionResult).validate_python(
    {"status": "not_found", "reason": "The source contained no vacancy."}
)
```

To request structured model output through a future adapter, pass a concrete response schema such as `ModelResponse[ReportSummary]`. The provider validates the output, model identifier and usage against that schema before returning the result. See the [provider contracts](../modules/M02/provider-contracts.md).
