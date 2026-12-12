# Deployment readiness report

Build definitions cover API, worker and the standalone frontend. The local smoke runner validates API liveness, OpenAPI and a rendered frontend response. The rehearsal workflow uses local-style fixtures and uploads only a wheel artifact. Hosted staging, registry publication and production deployment remain outside this approval.
