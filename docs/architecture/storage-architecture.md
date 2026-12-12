# Storage architecture

Document bytes reside in a private Supabase bucket. PostgreSQL stores a separate stable metadata record rather than signed URLs. The future service owns authorization and reconciliation between the two systems. See [Storage SDK](../modules/M04/storage-sdk.md).
