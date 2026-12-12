# Release checklist

- Validate lockfiles and build API, worker and frontend artifacts.
- Run the versioned gold evaluation, full isolated PostgreSQL suite, restore checks, browser tests and local smoke.
- Confirm production-shaped quality, performance and cost targets.
- Review live Auth and Storage behavior and deployment-specific security controls.
- Obtain explicit approval for the exact target, migration diff and recovery point.
- Require `python scripts/check_release_gates.py --require-ready` before production approval.
