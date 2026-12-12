# Deployment guide

Rehearse image builds and ephemeral HTTP checks with `python scripts/smoke_release.py`. After an explicit staged deployment authorization, configure profile, approved reverse proxy, frontend origins, hosted database TLS and Supabase Auth in the deployment environment. Check liveness, readiness, worker heartbeat and authenticated ownership against the approved target. Keep production secrets outside build arguments. Production release remains blocked.
