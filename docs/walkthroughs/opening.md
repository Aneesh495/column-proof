# Reproduce the opening certificate

First choose a machine with space for the checkout and at least 2 GB of available RAM for the independent verifier and its child processes. Build the tools and replay the partitioned proof:

```sh
make build
make verify-proof PROOF=data/opening-proof.json PROOF_ARGS='--native --cache 26 --workers 2 --ms 480000'
```

The output reports exact +2 at the empty board. The lower-bound witness starts in column 4. The upper bound covers every starting column. The book also proves every alternative's exact score. To reproduce the original solver:

```sh
make query ARGS='--cache 26 --ms 1050000'
```

This may take several minutes. Preserve an unresolved range if interrupted. [Original search](../../src/search.hpp) · [Witnesses](../../data/opening-proof.json) · [Independent native checker](../../src/checker.cpp)
