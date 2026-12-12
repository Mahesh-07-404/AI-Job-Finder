# M45 Supabase Auth and authorization · authentication architecture

The browser supplies a Bearer access token. FastAPI checks the expected claims and delegates cryptographic verification to the configured project’s Auth user endpoint. It checks the returned user ID before setting the request owner.
