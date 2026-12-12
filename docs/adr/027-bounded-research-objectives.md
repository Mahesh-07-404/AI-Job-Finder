# ADR-027 Bounded research objectives

Use one explicitly registered PostgreSQL workflow for classification, company source research, private document processing and claim assessment. Each submission carries a typed objective and an internal record identifier. The immutable workflow result retains taxonomy or assessment metadata. Approved observations use the existing evidence tables and commit inside the fenced workflow transaction.

Reuse approved HTTPS retrieval, private Supabase Storage and existing job, company, evidence and workflow repositories. Disconnect provider discovery from evidence promotion. Run untrusted document parsing in a dedicated, timed child process with a minimal environment. Retain document locators and hashes in reports. Reserve budgets before external access.

This milestone requires no schema migration. Separate materialized research tables and richer entity resolution can be introduced by later modules when access patterns justify them.
