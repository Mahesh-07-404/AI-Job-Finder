# Deployment readiness report

Build definitions cover API, worker and the standalone frontend. The local smoke runner validates API liveness, OpenAPI and a rendered frontend response. The database rehearsal also verifies that the API rejects unauthenticated diagnostic submissions, a separate worker container completes an authorized diagnostic from the PostgreSQL queue and the API observes the worker heartbeat. The GitHub rehearsal workflow runs these disposable checks and uploads a wheel artifact. Hosted staging, registry publication and production deployment remain outside this approval.
