# Audit logging

Workflow submit, cancel and replay append audit rows in the same PostgreSQL transaction as the operator action. Structured audit logging follows commit. A failed audit insert aborts the action. Runtime can select and insert, with deletion reserved for a separately authorized operator. Future actions should reuse this policy.
