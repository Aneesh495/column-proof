# Opening proof frontier

## Context

A fully materialized standard search graph can exceed the local evidence budget.

## Decision

Release both root threshold obligations, all exact first-move statements, and small split frontiers independently recomputed from witnesses.

## Consequences

The opening package stays small. Checking still requires the stated memory and time. The browser loads only the verified query table.

[Implementation](../../tools/proof.py)
