# Error handling

Expected absence is NotFound. Partial carries a usable value and one or more limitations. Success carries a value. Failure carries ErrorDetail, whose retryable flag is derived from the code. In domain reports, partial and failure remain distinct statuses.

Adapters raise SDK exceptions for operational failures and propagate cancellation. An application boundary may turn an expected, user-visible failure into a Failure envelope. The public detail uses a fixed message, machine code, retryable flag, optional correlation UUID and allowlisted operation/resource metadata. Avoid placing supplier exception text, input data, tokens, connection strings or credentials into outward responses or logs. Translate unexpected exceptions at the application boundary to a fixed internal error.

Pydantic ValidationError is for internal validation diagnostics. Serialize a safe DomainValidationError for an outward error. Keep raw validation exception details and traceback chains away from untrusted clients.
