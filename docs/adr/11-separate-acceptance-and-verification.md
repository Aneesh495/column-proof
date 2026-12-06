# Separate acceptance and verification

## Context

A generator can claim success, omit failures, or replay a different input.

## Decision

Write source-bound raw records during collection. The verifier reconstructs workloads, checks declarations, and replays independent rules.

## Consequences

The exact source is required to reproduce a bundle. Mutated copies test real rejection paths, including after rehashing.

[Implementation](../../tools/evidence.py)
