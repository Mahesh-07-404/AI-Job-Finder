# Database architecture

Supabase-managed PostgreSQL is the primary database. FastAPI owns authorization and future repositories will use SQLAlchemy with Psycopg 3. Keep privileged keys and database credentials in backend settings or the deployment secret store. The private hiring schema also holds the durable workflow queue, execution leases, heartbeat and maintenance schedule.

## Hosted Supabase

Copy the endpoint, role and database name from the project's Connect panel. Use the hosted Supabase Session Pooler for the application backend. Put the percent-encoded URL in the backend's `.env` or secret store. Hosted connections require TLS. Use `sslmode=verify-full` and configure the server CA using `sslrootcert` or the driver's trusted root configuration. `sslmode=require` is the minimum accepted mode and encrypts traffic without validating the hostname. For a hosted pooler, coordinate project-side SSL enforcement to protect the connection from the pooler to PostgreSQL as well. [Connection and SSL guidance](https://supabase.com/docs/guides/database/connecting-to-postgres)

Populate `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` and `SUPABASE_SECRET_KEY` only as their features need them. Keep the privileged key and database URL out of frontend variables, bundles and logs. When M04 introduces the database role, grant only the operations the app requires. Separate migration privileges from runtime privileges. Use RLS on exposed and tenant-owned data with backend authorization and tests. Validate policy behavior under the actual runtime role.

## Optional local Supabase

Install the Supabase CLI and start Docker. Run `supabase start` and `supabase status` from the repository root. Use the local database endpoint from the CLI in a backend development environment. An unsecured URL is accepted only on loopback in development and test. Stop the stack with `supabase stop`. Local PostgreSQL 17 is the initial baseline. Confirm the hosted major version before writing M04 migrations. [Local workflow](https://supabase.com/docs/guides/local-development/cli-workflows)

Compose runs FastAPI and the optional asyncio worker. Use backend database configuration and budget pool size across the API and worker processes. Unit tests and API liveness run without a database. Integration tests use disposable PostgreSQL.

## Migration and service ownership

Supabase CLI and version-controlled timestamped SQL under `supabase/migrations/` are the single schema migration path. M04 adds application schema, roles, policies, SQL tests and synthetic local fixtures as needed. Validate changes locally before a separately authorized rollout.

Supabase pgvector is reserved for embeddings, semantic search and RAG. Supabase Storage is reserved for résumé and document storage with private access policies. Supabase Auth is reserved for later authentication work. The draft-only communication boundary applies to all modules.

M03 validates and normalizes settings.database_url to Psycopg 3 for M04. Use DB_CONNECTION_MODE=session_pooler for hosted applications and configure URL sslmode or a matching DB_SSL_MODE. See the [configuration contracts](../modules/M03/configuration-contracts.md).

M04 implements the private schema and async runtime adapter. See [persistence architecture](persistence-architecture.md) and the [migration guide](../modules/M04/migration-guide.md).

Job analysis stores the workflow snapshot and result alongside M04 job versions, company identities and M02 evidence. The fenced workflow completion and version write share a transaction. This milestone needs no new SQL migration.

M11–M15 retain objective results in durable workflow snapshots. Document assets and scoped evidence reuse the existing private M04 tables. The M15 observation insert commits together with fenced workflow completion. No new migration was introduced.

M16–M20 add owner-scoped entity review history and a 384-dimensional pgvector knowledge index. Private chunks use FTS and cosine indexes and expire from retrieval under the existing retention limit. See [RAG architecture](rag-architecture.md).

M21-M25 add append-only owner-scoped graph snapshots and normalized evidence edges. Published routes and ownership observations reuse M04 tables and commit under the workflow lease.
