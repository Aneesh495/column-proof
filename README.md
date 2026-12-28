# Column Proof

Play an original four-in-a-row game against a local engine. Review branches, analyze positions, and inspect the claims behind a sample proof.

The standard empty board is a first-player win in **41 plies** under optimal play. Column **4** is the unique optimal opening. A player assigned Amber moves second and can lose against flawless play. The opening book gives an exact value and a proved optimal reply after any first drop. Browser analysis distinguishes these from candidates produced within the search budget.

## Play

Download the web ZIP from the [GitHub Releases page](https://github.com/Aneesh495/column-proof/releases). Unzip it, enter the extracted directory, and run:

```sh
python3 -m http.server --bind 127.0.0.1 8080
```

Visit [localhost:8080](http://127.0.0.1:8080). The app runs off a local HTTP server with WebAssembly and a module worker. For a source checkout:

```sh
make doctor
make build
make serve
```

The GitHub release also has native archives for Linux x86-64 and Apple Silicon. Extract the archive for your system and run the example in `START.txt`.

Use keys **1–7**, or focus a column and use **Left**, **Right**, and **Enter**. On touch, tap a column. Review with the transport buttons. Use **Play here** to continue from a position. Changing side changes who plays future turns. Imports open paused. Move strings use one digit per drop and stop at the first terminal position. Full game exports preserve every saved branch in the versioned JSON file. The browser autosaves one match and keeps analysis local.

| Strength | How it chooses |
|---|---|
| Casual | Short tactical lookahead |
| Club | Six-ply heuristic search |
| Solver | Verified opening lookup or bounded exact search, followed by a heuristic candidate when needed |

## Query

```sh
make query MOVES=7663722372177157133642212515 ARGS='--cache 18 --ms 2000'
make solve MOVES=121212
make verify-proof
```

For the 28-ply example, column **6** is the only optimal drop. The side to move can force a win in **13 plies**. The exact scores by legal column are **1: −11**, **3: −11**, **4: −13**, **5: −11**, and **6: +2**. The score is tied to the game's absolute terminal ply. [Game rules and scores](docs/rules.md)

To inspect tactics without allocating a search cache or running minimax:

```sh
build/columnproof tactics 121212
printf '%s\n' 121212 767676 | build/columnproof tactics-batch
```

The JSON lists legal columns, immediate winning columns, and `non_losing`
columns (a win now or a move that leaves no immediate winning reply). This
is a one-reply safety check, **not** a proof of an eventual win or draw.
Terminal positions return empty lists. Batch mode accepts one history per
line and reports invalid histories independently. The native search uses the
same survival-mask helper after ruling out an immediate win.
The standard Python suite compares this diagnostic against independently
simulated scalar drops on a deterministic reachable-position corpus, including
mirrors, terminal positions and forced immediate losses.

### Independently replayable query receipts

```sh
make query-receipt MOVES=7663722372177157133642212515 RECEIPT=build/receipt.json
make verify-query-receipt RECEIPT=build/receipt.json
```

A receipt records the legal witness, native root range, every reported move
range, candidate and declared resource limits. A separate native checker
replays two threshold predicates per claimed interval (with absolute-color
conversion) and the scalar rules independently establish legal move coverage.
Unchecked alternatives remain explicit sentinel ranges, not proved moves.
The receipt hash detects accidental corruption; the detached replay recomputes
each bound rather than trusting that hash or its recorded verdict. It reports
`verified-bounds` only when all claims independently agree. A node/time
limit returns `inconclusive` (CLI exit 3), preserving the claim without
certifying it. Invalid or contradicted receipts return exit 2. Exact root
bounds and an independently verified optimal move do not imply that every
position can be solved under the same resource limit.

`build/columnproof-check CACHE_BITS MS --report-unknown NODES` is an opt-in
independent threshold stream: each record can report `?` on exhausted work
and the next legal record gets a new budget. The original checker invocation
without this option retains its existing fail-closed behavior.

### Frozen independent bound campaign

```sh
python3 tools/query_campaign.py collect build/query-campaign.json --profile quick
python3 tools/query_campaign.py verify build/query-campaign.json
```

The quick campaign combines 140 independent scalar stratified positions,
four reflections, 16 unfiltered phase samples and eight deliberate
zero-budget controls. Rows preserve the original witness and known scalar
value (when available). The detached verifier rebuilds the frozen workload,
checks every denominator and scalar bound, and independently replays each
reported threshold. The group totals separate verified exact values,
verified bounded values and unresolved claims; zero-budget controls cannot
be counted as completed proofs. The full profile expands the same frozen
strata to the existing 10,240 position plan plus mirrors and holdout.
Reported full-profile results require an actual full run.

## Build and verify

A C++20 compiler, a Clang compiler with WebAssembly target support, LLD, GNU Make, Python 3.11 or later, and Node 22 or later are the supported source-build tools. Graphviz checks documentation. Browser tests use Chrome or Chromium and can take an explicit `CHROME_BIN`.

```sh
npm ci --ignore-scripts --no-audit --no-fund
make test
make demo
make bench
make acceptance PROFILE=full EVIDENCE=.evidence/full
make verify EVIDENCE=.evidence/full
python3 tools/negative.py .evidence/full --output .evidence/negative.json
make release EVIDENCE=.evidence/full
```

Collect acceptance in a clean checkout with a fresh evidence directory. The full profile runs the empty-board query and independently checks its certificate. Use `make verify EVIDENCE=.evidence/full ARGS='--deep --replay-browser'` to rerun both costly checks. Release archives contain raw evidence, unaltered Chrome captures, and a SHA-256 manifest. [Reproduction](docs/reproduction.md)

## Scope

The native search is defined for any valid standard witness. Searches honor the supplied node and time budget. Published coverage consists of exhaustive small-family checks, sampled standard queries, and an independently checked opening certificate. A time-bounded perfect-play guarantee for every legal 7 × 6 position remains open. [Evidence index](docs/evidence.md)

[Architecture](docs/architecture.md) · [Rules](docs/rules.md) · [Reproduction](docs/reproduction.md) · [Runbook](docs/runbook.md) · [Sources](docs/sources.md)

### Outcome-preserving alternatives

When all legal move scores and the root are exact, native query and batch
results include `outcome_optimal`, the columns preserving the best
win/draw/loss outcome, and `distance_tradeoffs`, the subset that sacrifices
the best terminal-distance score without changing that outcome. A winning
player may take longer; a losing player may lose sooner. An incomplete
search reports both fields as null, never implying a partial support list
is complete. Terminal positions have empty lists.

### Exact frontier multiplicity

`build/columnproof frontier 6 [MOVES]` counts exact-depth legal histories and
unique labeled positions, with terminal counts and maximum histories per
position. For mirror-fixed roots, the weighted frontier merges reflected
states while recovering their exact labeled cardinality and per-position mass.
The result separately reports whether quotienting is active and the peak
number of stored representatives. Asymmetric roots remain unquotiented.
Terminal positions are not expanded. Depth is
capped at six; the empty board has 117,649 histories but 16,422 positions at
depth six. These are combinatorial counts, not estimates of search speed.

### Exact legal history counts

`build/columnproof history-count MOVES` counts all distinct legal histories that reach the same colored board as the supplied witness, rather than the number of possible future moves. It also returns the exact mass conditioned on each first column (seven entries). Batch mode accepts one witness per line. The empty witness has one history. The bound is 20 plies; earlier terminal positions are never expanded.

For example, `152637754` is reachable by 432 legal histories, not the 720 color-compatible sequences that ignore early wins. The longer witness `12345671234567123456` has 452,581,632 legal histories. The dynamic counter keeps a memo per reachable colored prefix. For a color-preserving mirror-symmetric target, reflected prefixes share a memo state; asymmetric targets retain their original keys. This reduces duplicate count work without changing the labeled first-column masses or lexicographic rank and unrank order. The ordinary Python suite compares all 16,807 literal five-drop histories grouped into 4,263 exact positions and a separate scalar target oracle for larger and terminal examples. These are mathematical game-history counts, not an outcome solver.

### Exact history ordinals

`build/columnproof history-unrank WITNESS ORDINAL` returns the zero-based
lexicographic alternative legal history of the exact target; `history-rank
WITNESS WORD` returns the inverse ordinal. Alternate histories differ in
drop order but have identical colored boards, including terminal status.
Invalid histories, absent ordinals and unsupported witness lengths fail
with exit status 2 and no partial stdout. Independent scalar enumeration
verifies every small rank and sampled terminal ranks, with a 452-million
history class checked at its boundaries and midpoint. This is an exact
mathematical game-history index, not a claim about optimal play.

A [native history source kit](docs/history-source-kit.md) is reproducibly built and tested in a fresh extraction by standard hosted CI.

### Bounded-query ladder

`python3 tools/query_campaign.py collect build/query-ladder.json --profile ladder`
repeats the same 24 frozen unfiltered witnesses (six from each of four phases)
under 16, 512 and 8192 native nodes; an independent threshold stream uses a
separately declared 250,000-node budget. Verify the receipt with the same
`verify` command. The 72 attempts are **not** 72 distinct boards. Report
exact, verified-bounded and inconclusive results separately, with the total
claimed and independently verified interval widths. Do not infer monotone
improvement or universal coverage from a finite time-bounded sample.

Use `make explain-query-receipt RECEIPT=build/receipt.json` to rerun the independent
checker and inspect the root and each legal move's actual threshold verdicts.
An unexamined move is explicitly `not-reported`, and the recommendation is
`verified-optimal` only after the current checker verifies both the root and
that move's sufficient interval. A forged recorded result never substitutes
for replay. The command exits 3 for any inconclusive recorded claim.

### Frozen root-value scale evidence

Run `make root-campaign PROFILE=full` to generate a source-bound receipt for
10,240 distinct canonical legal positions in the four predeclared groups,
using a value-only native search and independent scalar oracle. Then replay
both root thresholds with `make verify-root-campaign`. Every unresolved native
or checker result remains visible. This complements, rather than replaces,
the move-by-move arbitrary-query campaign and never certifies all positions.
The dedicated hosted root-campaign job preserves both raw and rechecked results.

The browser's **Inspect native report** panel accepts the JSON printed by
`make explain-query-receipt` for the currently selected witness. It checks
local witness, interval/threshold consistency and the report's legal move
coverage for presentation. It never treats imported JSON as an independently
checked proof: run the native checker to verify the actual game claims. The
report stays local, does not change the saved game or trigger engine play.

The [offline query source kit](docs/query-kit.md) packages the engine,
independent checker, exact scalar sample and native campaign tools in one
reproducible archive. Use `python3 tools/package_query_kit.py verify build/query-source.tar.gz`
to independently rebuild and exercise the relocated source.
