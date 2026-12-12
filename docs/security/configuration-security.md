# Configuration security

Configuration may only originate from trusted operator inputs. Job descriptions, documents and model responses have no configuration authority. Draft-only communication, published recruitment contact policy, evidence requirements and independent verification are fixed. There are no send or inbox feature switches.

Enabling a flag does not make an unimplemented feature operational. Hosted PostgreSQL requires TLS. Use certificate and hostname verification where feasible. Supabase privileged credentials stay on the backend. A publishable key cannot satisfy private storage credential checks. Retention, request limits, routing policies and upload rules are configuration contracts until consumed by their implementation modules.
