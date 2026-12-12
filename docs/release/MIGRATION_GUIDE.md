# Migration guide

This milestone adds no SQL migrations. To rehearse the complete existing migration chain, run `python scripts/test_m04_database.py --restore` on local Docker. Before an authorized Supabase push, review the expected migration set, capture a recoverable backup and verify the approved target project independently. Keep runtime and migration roles separate.
