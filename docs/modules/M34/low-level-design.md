# M34 Supervisor orchestration · low level design

Four registered PostgreSQL tasks share one deadline and budget. Dependencies carry typed snapshots. The existing lease and cancellation logic applies.
