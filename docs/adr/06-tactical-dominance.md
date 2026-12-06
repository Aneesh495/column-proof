# Tactical dominance

## Context

Unsafe moves are numerous and a missed response can invalidate a result.

## Decision

Resolve immediate wins before testing threats. Drop unsafe replies when some move keeps the game alive longer.

## Consequences

The search retains the best achievable score and can classify exact forced two-ply losses. Threat counts used only for ordering are separate.

[Implementation](../../src/search.hpp)
