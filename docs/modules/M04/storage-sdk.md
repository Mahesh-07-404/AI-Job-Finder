# Private Storage SDK

SupabaseStorage implements the existing DocumentStorageProvider port. It checks the configured bucket is private, derives object paths from trusted user and document UUIDs, and supports write, authenticated bounded read, delete and short-lived signing. DocumentAsset records a stable locator, owner, type, size and SHA-256. Documents stores those fields in PostgreSQL and scopes reads/removals by owner. Uploads use bounded structural checks for PDF, DOCX and UTF-8 text. Full parsing and isolation are future work.

Allocate a new document UUID for each upload. Obtain the context from an authenticated backend use case. Upload via store_asset, then persist metadata in a short database transaction. A confirmed upload followed by a failed metadata commit can leave an orphan. Reconcile against stable UUID and hash before compensating. A lost response or ambiguous commit must be reconciled before deleting or retrying. To remove a document, authorize by metadata owner, delete the object, and then remove metadata. Failures between steps need reconciliation. No distributed transaction or reconciliation worker is implemented here.

Mock HTTP tests exercise the adapter. Bucket creation and live object operations were outside this run. [Supabase Storage permissions](https://supabase.com/docs/guides/storage/security/permissions)
