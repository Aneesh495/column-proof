# Cache identity

## Context

Fixed-size tables need cheap eviction and safe collisions.

## Decision

Store the full canonical identity with both proven endpoints. Reuse entries only if the full identity matches.

## Consequences

Eviction can increase search time. It cannot change meaning. Reflection maps values independently of a displayed column.

[Implementation](../../src/search.hpp)
