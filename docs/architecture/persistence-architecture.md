# Persistence architecture

M04 maps independent domain models to private PostgreSQL through SQLAlchemy and Psycopg 3. One async pool per executable process uses M03 settings. Size total capacity across processes as pool size plus overflow per process, leaving room for migrations and other clients. Async transactions apply a 30-second statement timeout and explicitly commit. Readiness separately bounds connectivity/schema checks and leaves liveness database-free. See [repository contracts](../modules/M04/repository-contracts.md).
