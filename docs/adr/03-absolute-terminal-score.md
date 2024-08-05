# Absolute terminal score

## Context

The engine must order quick wins and delayed losses with exact mate distance.

## Decision

Store signed distance from the maximum terminal index. Negate the value across a move and derive distance relative to the queried ply.

## Consequences

The same score can be reused at a transposition independently of how search found it. External scores need conversion.

[Implementation](../../src/search.hpp)
