# M07 low-level design

`sdk/jobs/resolver.py` parses URLs, strips known tracking parameters and normalizes hostnames. Registry entries describe recognized hosts, source classes, supported identifier patterns and access decisions. Resolution returns a `ResolvedInput` and does not fetch. The retrieval layer handles DNS, destination pinning and redirects.
