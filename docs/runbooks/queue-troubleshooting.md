# Queue troubleshooting

Run `uv run hiring-intelligence worker doctor` for configuration presence. Add `--check` on an authorized database to inspect schema availability, queue depth, failure count and heartbeat freshness. A backlog may include tasks intentionally scheduled for the future. If work is overdue, verify the worker is running and inspect pool availability, lease recoveries, workflow deadlines and durable attempt history. `uv run hiring-intelligence worker tick` checks whether maintenance is due.
