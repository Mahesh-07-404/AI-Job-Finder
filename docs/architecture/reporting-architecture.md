# Reporting architecture

The operator queues a job ID. The PostgreSQL worker combines current ranked routes, source citations and a scoped verification history into a typed immutable snapshot. Export and evidence retrieval start from the owned workflow result.
