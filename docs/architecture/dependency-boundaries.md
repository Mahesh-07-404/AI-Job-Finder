# Dependency boundaries

Clients call application services. Services call domain contracts. Infrastructure implements domain ports and is selected at API, CLI and worker composition roots. Domain code cannot import FastAPI, ORM types, vendor SDKs, application entry points or frontend code.

SDK core owns common contracts. Domain SDKs and engines depend on those contracts and required peer abstractions. Workflows compose use cases and own run transitions. Agents propose results. Engines enforce rules. Providers and repositories implement ports. Infrastructure owns transport and persistence. Preserve contract compatibility and review cross-module dependencies.
