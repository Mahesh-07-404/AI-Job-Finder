# M44 Versioned REST API and SDKs · api architecture

FastAPI OpenAPI at `/openapi.json` describes the combined route inventory. The public authenticated subset is enforced by dependencies. CORS is limited to configured origins when Auth is enabled.
