# State machine

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> running
  queued --> cancelled
  queued --> timed_out
  queued --> failed
  running --> retry_pending
  retry_pending --> running
  retry_pending --> cancelled
  retry_pending --> timed_out
  retry_pending --> failed
  running --> cancellation_requested
  cancellation_requested --> cancelled
  running --> completed
  running --> partial
  running --> failed
  running --> timed_out
```

Terminal states are immutable. An eligible explicit replay creates a new linked run once. It does not revive the original. Pending tasks wait for dependencies. Queued and leased tasks have independent records inside the bounded aggregate. A required failure stops remaining steps, while optional failures allow a partial outcome. Progress counts persisted decisions and presents a calculable percentage for this fixed graph.
