# M08 low-level design

`sdk/jobs/extraction.py` parses JSON-LD and text sections and removes script content. `providers/jobs/public_ats.py` retrieves bounded data and maps documented provider fields. The engine falls back to pasted data. The workflow attaches retrieval budgets before calling providers.
