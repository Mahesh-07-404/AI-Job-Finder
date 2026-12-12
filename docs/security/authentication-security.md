# Authentication security

```mermaid
sequenceDiagram
    Client->>API: Bearer access token
    API->>API: Pin issuer, audience and claims
    API->>Supabase Auth: Verify token and retrieve user
    Supabase Auth-->>API: Verified identity
    API->>PostgreSQL: Bind transaction to owner UUID
```

The application uses the publishable key for Auth verification and delegates signature validation to Supabase. [Supabase JWT verification](https://supabase.com/docs/guides/auth/jwts)
