# Frontend architecture

The App Router layout owns the workspace shell and session. React components use one TanStack Query cache to consume a typed FastAPI client. Navigation is mapped to eight workspace routes. Backend data remains authoritative.
