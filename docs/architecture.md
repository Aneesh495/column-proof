# Architecture

| Area | Source | Responsibility |
|---|---|---|
| Position | [board.hpp](../src/board.hpp) | Sentinel bitboards, replay, gravity, mirror, terminal wins |
| Search | [search.hpp](../src/search.hpp) | Threshold proof, bounds, move ordering, transpositions |
| Native client | [main.cpp](../src/main.cpp) | Canonical JSON answers, batch reuse, deadlines and cancellation |
| Browser search | [browser.cpp](../src/browser.cpp), [engine.js](../web/engine.js) | Shared engine, bounded heuristic play, WASM memory and job isolation |
| UI | [game.js](../web/game.js), [app.js](../web/app.js) | Independent display rules, branching, versioned state, controls |
| Verification | [oracle.py](../tools/oracle.py), [checker.cpp](../src/checker.cpp), [proof.py](../tools/proof.py) | Scalar rules, independent frontier search, threshold graph checking |
| Acceptance | [evidence.py](../tools/evidence.py), [negative.py](../tools/negative.py) | Execute, record, reconstruct, mutate, and reject |
| Delivery | [release.py](../tools/release.py), [release.yml](../.github/workflows/release.yml) | Exact-tag builds and staged GitHub publication |

![Overview](diagrams/01-system.svg)

The native and browser engines share a standard board and threshold search. An isolated module worker receives only the selected history and profile. The browser stops it by termination and recreates it on recovery. A response carries a request ID and can update only its current cursor. Local storage uses a single versioned write. Invalid saves open a fresh playable match. Exports serialize the whole tree.

The independent checker uses absolute Ruby and Amber masks with eight-bit lanes and a first-player threshold. It implements legal drops, threats, score bounds, cache keys, and terminal checks separately. The certificate verifier applies scalar rules to every witness. For threshold `k`, a node that proves `value >= k` needs one legal child with `value < 1-k`. A node that refutes it needs every legal child with `value >= 1-k`. Exact score `s` requires both proof of `s` and refutation of `s+1`. Nodes extend the history by exactly one legal move. Leaves may be terminal, bounded scalar enumeration, or a frontier recomputed by the independent native checker. Every prunable branch is checked against the same game contract.

The verified browser book consists of one root entry and seven exact alternatives. The browser proof viewer carries a separate 28-ply two-sided sample with scalar frontiers. Full opening verification can replay the original search from an empty position and the checker can replay independently justified split obligations. Mirror-equivalent frontiers share evidence. Strong solving entails an exact answer for each legal state. The one root and sampled queries have narrower measured coverage.

[Decision records](adr/) · [Editable diagrams](diagrams/) · [Walkthroughs](walkthroughs/)
