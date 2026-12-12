# Evidence architecture

Claims are scoped to a subject and optionally a job. Immutable observations carry source permission, retrieval time, content hash and citation locator. The assessment preserves opposition and historic records, excludes expired or unsupported observations from confidence, and collapses identical canonical URLs and hashes. The workflow persists assessment snapshots using existing PostgreSQL workflow storage.
