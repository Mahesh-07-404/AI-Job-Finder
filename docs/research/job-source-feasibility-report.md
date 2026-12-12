# Job source feasibility

| Source | Supported capability | Validation and limits |
| --- | --- | --- |
| Greenhouse | Public Board API posting detail with content | Synthetic fixture. Public posting lists can change and vendor rate limits apply. [Greenhouse documentation](https://docs.greenhouse.io/job-board) |
| Lever | Public posting detail for global and EU hosts | Synthetic fixture. Board identity is not employer domain proof. [Lever documentation](https://github.com/lever/postings-api) |
| Ashby | Lightweight board API and exact matching listed posting | Synthetic fixture. Response may include a whole board, so response size is capped. [Ashby documentation](https://developers.ashbyhq.com/docs/public-job-posting-api) |
| Official careers | Exact operator-approved host, public HTTPS HTML and structured posting | Synthetic HTML and mocked transport. Javascript-rendered pages require supplied content. |
| LinkedIn, Indeed, Naukri, Wellfound | Recognition and fallback | Automated retrieval restricted by application policy. |
| Workday, SmartRecruiters, Workable, Oracle Recruiting, SuccessFactors, government portals | Recognition and fallback | Live adapters unsupported in this milestone. |
| Generic URLs | Syntax validation, canonical reference, pasted fallback | Live retrieval requires a separately approved first-party host. |

Documentation and synthetic responses establish the implemented formats. No vendor quota, entitlement, response-time benchmark, or ongoing availability was measured. No subscription was purchased.
