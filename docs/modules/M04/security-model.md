# Security model

The hiring schema stays outside the browser API. Use an operator-owned migration login and a separate backend login granted membership in hiring_runtime. The migration creates the no-login grant role; it does not create or rotate hosted credentials. Neither anon nor authenticated receives usage. Append-only tables omit update/delete privileges. Tenant isolation and Auth policies require a future design before exposing private data through a shared backend or API schema.

Hosted runtime should use verified TLS and the Session Pooler, with a non-owner non-BYPASSRLS login. This design depends on backend authorization rather than pretending RLS protects a privileged role. The storage adapter uses a protected backend key and refuses public buckets. Keep size limits, authorization and retention at the backend boundary.
