# Search provider feasibility

Documentation reviewed 11 December 2026. The adapters were exercised with synthetic HTTP responses and no live credentials or accounts.

| Provider | Authentication and endpoint | Implementation and usage |
| --- | --- | --- |
| Brave | Subscription token, fixed web search endpoint | Fixture-tested. Use provider plan terms for rate limits, geographic filters and storage rights. [API reference](https://api-dashboard.search.brave.com/api-reference/web/search/get) · [Plans and terms](https://brave.com/search/api/) |
| Tavily | Bearer token, basic search POST | Fixture-tested, including empty results, rate limiting and service failure. The provider bills in credits and publishes plan allowances. [Official pricing](https://www.tavily.com/pricing) |
| Exa | API key, search endpoint | Reviewed. No adapter selected. The provider publishes pay-as-you-go options. [OpenAPI reference](https://github.com/exa-labs/openapi-spec/blob/master/exa-openapi-spec.yaml) · [Pricing](https://exa.ai/pricing) |

Search is disabled by default. Retention terms vary by product and plan, so the SDK discards provider excerpts and keeps discovery hits in memory during the permitted run. The repository has no measured live search quality, quota or latency. The gateway preserves provider order, normalizes URLs and applies domain and budget limits. Geography, language, time filters and provider-specific quotas require further validation before being exposed through one shared API.
