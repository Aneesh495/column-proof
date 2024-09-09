# Evidence index

A release evidence bundle gives pass, failure, resource, and exit records for its exact source. Pilot results gave 10,240 stratified scalar positions, 256 reflected histories, 32 external score vectors, and 80 independent unfiltered midgame queries. The groups deliberately select early tactics, early two-ply losses, and middle tactics. Late cases and the independent midgame holdout are unfiltered within their declared move windows. Public comparison is separately labeled.

| Gate | Implementation | Reproduction and evidence | Scope |
|---|---|---|---|
| Reachability and terminal rules | [Board](../src/board.hpp), [replay](../web/game.js) | `make test`, `logs/small.stdout`, browser export and import test | Witnessed standard histories |
| Tiny-family exhaustive values | [Small families](../tools/small.py) | `small.json` compares all states and their mirrors | 19,882 positions, three rectangular family/rule combinations |
| Standard opening | [Native search](../src/search.hpp), [checker](../src/checker.cpp), [opening certificate](../data/opening-proof.json) | `opening-native.json` and `opening-check.json` in a full evidence bundle | Exact score +2, 41 plies, only column 4 optimal. One optimal answer for each of the seven first drops |
| Standard known and adversarial positions | [Arena](../tools/arena.py), [workload](../data/workload.json) | `arena.json` | Sampled decision and timing coverage |
| Arbitrary-state query path | [Native and independent holdout](../tools/holdout.py) | `holdout.json`; inspect every bound and checked recommendation | Correctness of finite search by induction and independently exercised samples. Universal SLA open |
| Desktop and mobile-width game | [Chrome workflow](../tests/browser.mjs) | `browser/browser.json` and captures | Chrome keyboard, touch emulation, both sides, resize, replay, load and cancellation |
| Benchmarks | [Native and WASM benchmark](../tools/benchmark.py), [Chrome workflow](../tests/browser.mjs) | `benchmark.json` and `browser/mobile-budget.json` | Native process and WASM cold/warm timing, memory, cancellation. Chrome mobile-width comparison of Solver and Analyze budgets. Physical mobile measurements open |
| Reject falsification | [Verifier](../tools/evidence.py), [mutations](../tools/negative.py) | `negative-controls.json`; rehashes structurally valid mutations | WDL, best move, input, proof, denominator, checker replay, missing file, corruption |
| Distribution | [Release workflow](../.github/workflows/release.yml) | Published prerelease, tag SHA and asset digest verification | Preview scope |
| Delivery scale | Source history and production tree | Git commit history and source inventory | Original-line and history targets remain open. The preview is an integrated implementation |

A full campaign checks an explicit workload. `verify` reconstructs it from frozen inputs and does bounded native replay. `--deep` re-executes the independent opening proof. `--replay-browser` starts a fresh browser and repeats the demonstrated actions. Release tags remain previews while the universal resource-bound and delivery scale gates remain open.
