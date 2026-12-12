# M44 Versioned REST API and SDKs · error contracts

Public HTTP failures use the existing sanitized status and message envelope. Cross-owner resources return 404 and stale draft writes return 409. Dependency unavailability returns 503.
