# Sources, dependencies, and assets

Column Proof contains original game state, solver, proof traversal, verifier, frontend, bench harness, and evidence code. The UI uses system fonts and CSS-drawn shapes. It fetches only same-origin resources required to run the game. No downloaded opening book or solver implementation is included.

- Victor Allis documents the first-player win and strategy reasoning. [A Knowledge-Based Approach of Connect-Four](https://tromp.github.io/c4/connect4_thesis.pdf)
- Pascal Pons documents solver scoring and benchmark conventions. The public empty-board vector is frozen in [pons-opening.json](../data/pons-opening.json). [Benchmark protocol](https://blog.gamesolver.org/solving-connect-four/02-test-protocol/) · [Opening query](https://connect4.gamesolver.org/solve?pos=)
- Berkeley's technical report describes a large-scale state exploration approach and supplies context for computational coverage. [High Efficiency Computation of Game Tree Exploration in Connect 4](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2022/EECS-2022-219.html)
- Named external positions and labeled vectors are a subset of test data from Gonnect-4 at `4e318d640f8acac3be1b3d1cc9b137eaf293bad6`, licensed MIT. Each frozen suite names a row and the digest of the upstream file. [Frozen fixtures](../data/public-positions.json) · [Upstream dataset](https://github.com/Pietot/Gonnect-4/tree/4e318d640f8acac3be1b3d1cc9b137eaf293bad6/data) · [License](../data/Gonnect-4-LICENSE.txt)

| Infrastructure | Version or constraint | License and role |
|---|---|---|
| C++ compiler and library | C++20, actual host recorded | Apple Clang or GCC distribution terms. Only the native CLI and independent checker use the standard library |
| LLVM Clang and LLD | WASM32/LLD, actual version recorded | Apache 2.0 with LLVM exception. Browser build and link |
| GNU Make | 3.81 or newer | GPL. Build orchestration |
| Python | 3.11 or newer | PSF license. Independent oracle, proof, evidence and release tooling |
| Node | 22 or newer | MIT. JavaScript tests and benchmarking |
| Playwright Core | 1.57.0 | Apache 2.0. Tests a separately installed Chrome or Chromium browser |
| Graphviz | Rendered with the local version | EPL 1.0. Editable DOT and rendered architecture diagrams |
| GitHub Actions | Checkout v4.3.0, setup-node v4.4.0, upload-artifact v4.6.2 | MIT. Pinned actions for checkout, runtime setup and diagnostics |
