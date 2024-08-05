# Threshold search

## Context

Early exact positions require many transpositions and few useful distinct score values.

## Decision

Use negamax threshold predicates. Resolve the sign first, then narrow the range using terminal-ply parity.

## Consequences

Each completed predicate contributes one valid bound. An interrupted call contributes no bound at its unfinished node.

[Implementation](../../src/search.hpp)
