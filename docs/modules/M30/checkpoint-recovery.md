# M30 Bounded diagnostic runtime · checkpoint recovery

PostgreSQL persists the validated fixture read as a distinct task result before scheduling the dependent finish step. A replacement worker loads that checkpoint as a dependency and resumes without repeating the read. Existing lease and retry rules cover interrupted attempts.
