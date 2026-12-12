# hybrid retrieval

Compute PostgreSQL lexical and cosine candidates, reject weak cosine matches and fuse reciprocal ranks. Bound the assembled context with the configured token estimate. Fall back to lexical retrieval on optional semantic provider failure in hybrid mode.
