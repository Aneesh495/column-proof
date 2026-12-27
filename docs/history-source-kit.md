# Native history study source kit

This archive contains the actual Column Proof native C++ game CLI and its
history-population/ordinal source, plus independent scalar regression tests.
It does not contain the web app, opening book, third-party data, or a claim
that the full standard game's outcomes can be solved within a fixed budget.

From a fresh extraction with a C++20 compiler and Python 3.11 or later:

```sh
mkdir -p build
c++ -O2 -std=c++20 -Wall -Wextra -Wpedantic src/main.cpp -o build/columnproof
python3 -m unittest discover -s tests -p history_count_test.py -v
build/columnproof history-count 152637754
build/columnproof history-unrank 12345671234567123456 226290816
```

The package script captures only the declared exact source files and source
manifest. It preserves bytes and normalized metadata. No downloaded book,
training data, binary cache, or existing acceptance output is included.
`tools/verify_history_study.py OUTPUT.tar.gz` checks two independent
builds, exact member hashes and clean relocation, and rebuilds and tests
the native CLI from the extracted archive before preserving the output.
