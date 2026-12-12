# Persistence design

Use existing M04 job, version and evidence tables. A stable identity and scoped advisory lock serialize observations of the same vacancy. Evidence and the report commit with the workflow result. Existing first-observed time is retained. Legacy records with unrelated stored IDs are not retroactively merged.

Reports can include up to five same-title, same-company candidates with distinct IDs. These are review hints. The queue never merges them automatically.
