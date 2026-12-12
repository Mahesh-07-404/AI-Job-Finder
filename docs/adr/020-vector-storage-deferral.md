# ADR-020 Vector storage deferral

Accepted. Supabase PostgreSQL supports pgvector through its extensions. Before M17, verify installed extension/version in an authorized target, choose the embedding model and dimension, and measure retrieval to select indexes. Associate future vectors with immutable evidence or document UUIDs plus embedding model/version. No extension, vector column or vector index is provisioned in M04. [Supabase database extensions](https://supabase.com/docs/guides/database/overview)
