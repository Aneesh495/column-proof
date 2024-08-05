# Independent checker

## Context

Re-sealing a hash says nothing about a false game claim.

## Decision

Implement absolute-color predicates with byte lanes and a separate cache. Validate replay and short proofs with a scalar grid.

## Consequences

Checking the full opening takes real compute. Independent representation and scalar sampling expose correlated indexing mistakes.

[Implementation](../../src/checker.cpp)
