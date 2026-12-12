# Embedding provider evaluation

Reviewed on 11 December 2026.

| Option | Characteristics and decision |
| --- | --- |
| Local token hash | 384 dimensions, deterministic, no model download, no language semantics. Selected as the zero-dependency verification baseline. |
| MiniLM through Ollama | Implemented as a fixed loopback adapter. Compact English encoder and 384-dimensional result. Live daemon and model performance were not measured. [Ollama model](https://ollama.com/library/all-minilm) · [API](https://docs.ollama.com/api/embed) · [Model card and license](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) |
| BGE small English | 384 dimensions and a 512-token model context. Candidate for an English quality comparison. [Model card](https://huggingface.co/BAAI/bge-small-en-v1.5) |
| Multilingual E5 small | 384 dimensions and multilingual coverage. MIT model license, with query and passage prefixes to evaluate. [Model card](https://huggingface.co/intfloat/multilingual-e5-small) |
| OpenAI | Hosted text embeddings and supported dimension reduction. Costs, limits and data handling require an authorized provider review. [Embeddings guide](https://developers.openai.com/api/docs/guides/embeddings) |
| Google | Hosted embeddings with text and multimodal options by model. Costs, limits and data handling require an authorized provider review. [Embeddings guide](https://ai.google.dev/gemini-api/docs/embeddings) |

No cloud embedding credentials, private document transfers, subscriptions or model downloads were used. Model cards supply the cited specifications. Workload quality, memory and latency beyond fixture runs remain open.
