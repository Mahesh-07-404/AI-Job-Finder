# Repository instructions

Follow [AGENTS.md](AGENTS.md) for module scope, architecture, testing, contact evidence and draft-only communication.

- Use Supabase PostgreSQL for durable work and the asyncio worker for registered tasks.


M41–M45 add owner-scoped draft management and manual application tracking. Supabase Auth mode exposes the reviewed career management subset. Keep legacy operator endpoints gated until their resources are tenant scoped.


M46–M50 add browser workspace and defensive validation baselines. The frontend must consume backend evidence and permission states. Keep provider credentials off the client.


M51–M54 add synthetic release evaluations, isolated recovery, container smoke and a fail-closed production gate. Do not use hosted credentials in CI or release rehearsal.
