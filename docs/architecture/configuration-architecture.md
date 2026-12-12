# Configuration architecture

`apps.config.load_settings` is the single runtime loader. It creates a frozen Pydantic Settings snapshot with typed sections defined in `apps/config_sections.py`. `Settings()` creates an isolated snapshot for injection. The API, server and CLI consume this snapshot. Each startup loads once per composition root and holds the snapshot for its lifetime. No import-time loading or shared cache is required.

Precedence is an explicit trusted profile and overrides, process environment, the selected dotenv file, then defaults. By default the loader reads only `.env` in the current working directory. Set `env_file=None` to disable file reads. The testing profile discards ambient process and file values, retaining trusted overrides and defaults. The legacy `test` name normalizes to `testing`. Variables in dotenv values are not interpolated.

Development permits loopback defaults. Staging and production reject debug mode and require HTTPS policy. Non-loopback deployment binding requires explicit opt-in and a trusted proxy configuration. Compose explicitly opts into its container bind and publishes only host loopback. HTTPS termination, reverse-proxy authorization, CORS enforcement, request limits and network controls belong to the deployment or owning feature modules. The M03 settings describe those requirements.
