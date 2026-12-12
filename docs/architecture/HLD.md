# High-level design

The blueprint defines a local, single-user modular monolith with independently executable workers. M01 implements diagnostics and workspace infrastructure. The rest of this design is planned. [ADR-007](../adr/007-draft-only.md) updates the communication boundary.

A job URL, description or employer and title starts a bounded and cancellable run. The web and CLI use typed API contracts. Workers and routes invoke shared use cases. Domain engines resolve jobs and employers, collect permitted evidence and independently evaluate ownership, vacancy relevance, freshness and deliverability. Report evidence and gaps, and return a truthful not-found outcome with the official application route when available.

Agents propose structured interpretations. Deterministic code gates URL access, source permission, scope, request and token budgets, and contact eligibility. Replaceable adapters own vendor details. Future communication consists of subject and message drafts, editing, copying, export and follow-up drafts, with manual application tracking.

Supabase-managed PostgreSQL holds jobs and versions, organizations/domains, recruitment routes, evidence and hiring relationships, verification observations, reports and applications, drafts, audit and provider usage. Durable runs retain state, budget, idempotency key and timestamps. PostgreSQL also holds durable task tickets and maintenance schedules. An asyncio worker claims tickets and executes registered handlers. Supabase pgvector supports future semantic search and RAG. Supabase Storage is planned for documents and Supabase Auth for authentication. SQLAlchemy repositories will use TLS, least-privilege roles and backend authorization with RLS as appropriate. Supabase CLI and version-controlled SQL are the migration path. See [database architecture](database-architecture.md). Use explicit unknowns, dated and immutable verification observations, source permissions, references and content hashes.

Planned APIs cover research start/status/cancel, report and evidence retrieval, drafts and manual tracking. Run states include queued, running, completed, partial, failed and cancelled. Optional progress streaming follows stable events. Before external access require authentication and transport security.

Stage 2 job analysis uses the PostgreSQL worker for bounded posting retrieval, typed normalization and conservative company identity resolution. See [job intelligence architecture](job-intelligence-architecture.md).
