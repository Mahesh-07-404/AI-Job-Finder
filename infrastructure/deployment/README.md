# Deployment rehearsal and operations

The local smoke runner builds the API and standalone web images and starts them on ephemeral loopback ports. API and worker use the same backend image. The runner isolates application environment variables and uses a local Docker engine.

```text
uv run --locked python scripts/smoke_release.py
uv run --locked python scripts/test_m04_database.py --restore
```

## Operational checks

- API liveness uses `/health`. Check `/ready` on the approved environment to verify database access and worker heartbeat independently.
- Keep worker, API, and reverse-proxy configuration under the same reviewed release revision. Configure `APP_ENV`, exact browser origins and trusted proxy networks through Compose.
- Review the existing Prometheus and Grafana worker and API dashboards for queue depth, task errors, duration and heartbeat. Distinguish a paused worker from a database or provider outage.
- On failed readiness, pause further rollout and compare image identities, migration head, private Storage and queue state. Keep secrets out of diagnostic output.
- For image rollback, use the previous reviewed image digest and verify schema compatibility first. For database recovery, use an approved backup into a separate target, validate integrity and ownership, and obtain explicit authorization before any cutover. The disposable check is a logical restore rehearsal and does not establish hosted RPO or RTO.

The repository workflow does not publish or deploy. Review the release gate and identify the authorized environment, migrations, recovery point and rollback image before a staged change.

[Deployment guide](../../docs/guides/DEPLOYMENT_GUIDE.md) · [Readiness decision](../../docs/reports/FINAL_PRODUCTION_READINESS_REPORT.md)
