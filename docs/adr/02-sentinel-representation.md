# Sentinel representation

## Context

Win detection and legal-drop generation run at every search node.

## Decision

Use seven lanes with six cells and one sentinel each. Store occupied cells and the moving side's stones.

## Consequences

One addition finds playable cells. Sentinel bits prevent line wrap. The standard engine specializes this layout.

[Implementation](../../src/board.hpp)
