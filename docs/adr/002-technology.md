# ADR-002 Python and TypeScript

## Status

Accepted.

## Context

The product needs typed backend contracts and a browser client.

## Decision

Use Python 3.12 with uv and FastAPI/Typer, and Node 22 with TypeScript/Next/pnpm.

## Alternatives considered

A single Node backend or a Python-rendered frontend.

## Rationale

Python supports data/AI tooling and TypeScript supports browser contracts.

## Consequences and trade-offs

Two lockfiles and language toolchains require independent verification.
