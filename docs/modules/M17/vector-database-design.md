# vector database design

The migration uses the Supabase extensions schema, vector(384), GIN full-text and HNSW cosine indexes. Owner, document and model keys scope every operation. Deleting document metadata cascades to chunks. Retention filters hide expired rows. Physical TTL cleanup and live hosted validation remain open.
