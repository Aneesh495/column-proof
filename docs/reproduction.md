# Reproduction

Record `git rev-parse HEAD`, OS and CPU, compiler and linker versions, and available storage. `make acceptance` adds versions, RAM, a UTC timestamp, run identity, stable input digests, commands, elapsed time, outcomes, and stdout/stderr to a fresh bundle. Supported profiles fit within a 5 GB attributed project budget. Full native opening uses a 512 MiB cache and a 1,050 s wall budget. Independent opening replay uses up to two parallel 512 MiB caches and 480 seconds per predicate. The parent process stops an over-budget job and records its exit. The full release workflow uses a 45-minute job timeout.

Browser solver play uses 700 ms and 4,600,000 nodes. On-demand browser analysis uses 1,150 ms and 7,200,000 nodes. The shared engine checks wall time in node groups. Terminal and tactical work may finish earlier. Each browser worker allocates an 8 MiB transposition table plus linear-memory overhead. Turning a request over to a new worker discards that cache. Browser and native budgets describe distinct environments. Browser speed measurements use a host WASM worker and real Chrome interactions in separate records.

`browser/mobile-budget.json` records 12 queries at a 390 × 844 viewport. Each budget sees a certified first-drop reply, the exact midgame fixture, and a two-ply position whose known score can be used to check a bounded response. The two browser configurations set the Chrome renderer CPU rate to 1× and 4×. Elapsed and worker time are reported separately. Dedicated worker throughput can stay comparable between renderer settings. These are desktop Chrome measurements. [Chrome DevTools emulation reference](https://chromedevtools.github.io/devtools-protocol/tot/Emulation/#method-setCPUThrottlingRate)

| Workload | Command | Input |
|---|---|---|
| Toolchain | `make doctor` | Local tool versions |
| Smoke and small families | `make test` | Three tiny rule sets, public endgames, scalar and browser state tests |
| Exact tactical query | `make query MOVES=121212` | Legal 6-ply history |
| Scalar certificate generation | `make prove MOVES=7663722372177157133642212515` | Frozen 28-ply fixture |
| Opening proof | `make verify-proof PROOF=data/opening-proof.json PROOF_ARGS='--native --cache 26 --workers 2 --ms 480000'` | Released checker obligations |
| Arena | `make arena PROFILE=full ARGS='--output .evidence/arena.json'` | Seeded stratified paths and external vectors |
| Integrated demo | `make demo EVIDENCE=.evidence/demo` | Both roles, invalid import, fixture, exact column, proof, keyboard and touch |
| Benchmark | `make bench` | Cold/warm cases, cancellation and worker memory |
| Acceptance | `make acceptance PROFILE=full` | Fresh clean checkout with tools and Chrome |
| Replay | `make verify ARGS='--deep --replay-browser'` | Existing bundle and its exact source |
| Mutations | `python3 tools/negative.py .evidence/current` | A copied valid bundle per control |
| Package | `make release` | Verified acceptance and passing negative controls |

Use `make build NATIVE=-march=native` in a fresh build directory for a host-specific build. Release builds use the portable defaults. Optimization flags do not alter gameplay. Local files use UTF-8 and standard JSON. Distances are exact whole plies. Timer fields use monotonic wall time and microseconds except where names explicitly say milliseconds. Node counters record visited predicate calls. A browser bound can be wider than a native bound.

Build an Apple Silicon archive from a clean checkout with `make macos-package`. To include it in a preview, upload it to the verified tag's GitHub Release draft before the hosted workflow assembles assets. The workflow compares the tag SHA, executable architecture and digests, proof payload, and smoke results before adding the archive to the published manifest.

When recreating published evidence, unpack the evidence tarball, check out its recorded source, build the engine, and invoke `make verify EVIDENCE=/path/to/evidence`. Use target-appropriate native binaries from the release or rebuild from source. GitHub release attachments are covered by the published SHA-256 manifest.
