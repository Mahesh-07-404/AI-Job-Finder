# M05 low-level design

`WorkflowRecords` owns short PostgreSQL transactions over due tickets, workflow snapshots, events, failure history, heartbeats and a keyed maintenance schedule. `WorkflowService` owns graph advancement, reservations, deadlines, fencing and idempotency. The asyncio worker uses a fixed number of slots and drains them on shutdown. A database advisory lock protects the global workflow capacity check. Queue locks exclude a ticket from concurrent claim transactions. See [task execution](task-execution.md).
