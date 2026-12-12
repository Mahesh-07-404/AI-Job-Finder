# M01 low-level design

The Python distribution packages the runtime entry points in apps and reserves SDK namespaces for later contracts. A shared configuration module reads process variables over .env over defaults. The package metadata supplies the canonical version. API factories accept explicit settings for tests and keep runtime settings per application. Liveness and version use typed responses. Error responses expose fixed descriptions and HTTP codes.

The CLI uses the same configuration and package metadata. Doctor checks required runtime dependencies and reports optional infrastructure configuration without connecting. Compose owns service probes. A separate Next.js workspace renders a static identification page. CI exercises both lockfiles and builds, with Compose validation and secret scanning.

The application Compose stack runs the API and an optional asyncio worker. Optional backend database URLs are checked for encrypted transport outside loopback development/test. Supabase CLI manages the local database stack and the versioned SQL migration directory.
