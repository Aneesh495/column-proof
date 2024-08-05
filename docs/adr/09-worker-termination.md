# Worker termination

## Context

Synchronous WASM search blocks its JavaScript thread until its wall or node budget.

## Decision

Run search in a dedicated worker. Terminate the worker to cancel a stale query and ignore replies that cannot match the current witness.

## Consequences

The UI stays responsive and discards the worker cache when it cancels. Warm measurements apply only to a live worker.

[Implementation](../../web/app.js)
