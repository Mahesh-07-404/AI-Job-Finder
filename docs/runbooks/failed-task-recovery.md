# Failed task recovery

Use `hiring-intelligence workflow failed` and `workflow status RUN_ID` to identify the safe failure code and attempts. Inspect deadline, configuration and worker status. For a retryable failure in an idempotent original run, `workflow retry RUN_ID` creates one linked replay. This uses a fresh bounded execution and leaves the original history unchanged. Investigate unknown side effects before enabling replay for future task types.
