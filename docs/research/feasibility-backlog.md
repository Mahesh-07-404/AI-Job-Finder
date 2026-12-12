# Feasibility and experimental backlog

Historical record. See [ADR-025](../adr/025-postgres-work-queue.md) for the current workflow architecture.


Windows, Python 3.12.10, Node 22.22.1, pnpm 11.25.0 and Compose 5.1.2 were available. uv 0.13.13 was installed into the Python user environment. Next.js 16 supports Windows, Linux and macOS with Node 20.9+. This repository uses Node 22 for its pnpm baseline. [Next.js requirements](https://nextjs.org/docs/app/getting-started/installation)

Budget 8 GB RAM and several GB free disk for Docker and build caches. This is an estimate. Host API and CLI require neither PostgreSQL nor Redis. Compose runs Redis with ephemeral state. Supabase supplies managed PostgreSQL, with a separate optional CLI-managed local database. Linux and macOS runtime behavior were outside the local host test. [Compose networking](https://docs.docker.com/compose/how-tos/networking/)

FastAPI, Typer, Uvicorn, React, Next.js and Tailwind use permissive licenses. TypeScript uses Apache-2.0. PostgreSQL uses the PostgreSQL License. Redis 8 offers AGPLv3, RSALv2 and SSPLv1. Review transitive and image licenses before redistribution. [Redis licenses](https://redis.io/legal/licenses/)

Future experiments cover permitted ATS job URL extraction, source access and retention, searches and publicly designated recruitment routes across India and international markets, authorized email validation on fixtures, and structured model accuracy and abstention. Measure costs, quotas, rate limits, latency and coverage before enabling any provider.
