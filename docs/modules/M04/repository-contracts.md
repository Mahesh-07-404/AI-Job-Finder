# Repository contracts

The unit of work exposes Jobs, Companies, Routes, Evidence, Verification, Runs, Reports, Drafts and Applications implementing their M02 ports, plus Documents for private object metadata. Job version pagination has a bounded page size. Immutable reads return validated domain models, not ORM objects.

```python
from database.connection import Database


async def save_job(settings, job):
    database = Database(settings)
    try:
        async with database.unit_of_work() as work:
            await work.jobs.save(job)
            await work.commit()
    finally:
        await database.close()
```

Create one Database per long-lived application process. Each use case uses one transaction. Exiting without explicit commit rolls back, including if evidence persistence raises. Propagate failures out of the unit of work. Do not share a session across tasks or retry a non-idempotent write automatically. Draft and manual-application edits lock the current row. Research compare-and-set distinguishes stale writes from success.
