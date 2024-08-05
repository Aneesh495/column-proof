# Witnessed imports

## Context

A diagram may satisfy gravity and move-count parity yet be unreachable before terminal play.

## Decision

Require moves from the empty board. Validate every prefix of a saved variation before restoring it.

## Consequences

A diagram without its drops is outside the import format. The verifier has a concrete legal path for each claim.

[Implementation](../../src/board.hpp)
