# Replay storage

## Context

Undo and exploration should retain alternative continuations across reloads.

## Decision

Persist a bounded set of witnessed histories and the current cursor in one versioned browser value.

## Consequences

Shared prefixes are reconstructed on import. An export is readable JSON. A rejected import leaves the existing match intact.

[Implementation](../../web/game.js)
