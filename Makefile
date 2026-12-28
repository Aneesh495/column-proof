CXXFLAGS ?= -O3 -std=c++20 -Wall -Wextra -Wpedantic
NATIVE ?=
WASM_CC ?= clang++
WASM_LD ?= wasm-ld
PYTHON ?= python3
PORT ?= 8080
MOVES ?=
ARGS ?=
EVIDENCE ?= .evidence/current
WEB := $(wildcard web/*)

.PHONY: bootstrap doctor build test serve solve query prove verify-proof arena demo bench acceptance verify docs release macos-package clean

bootstrap: doctor build

doctor:
	@$(CXX) --version | head -1
	@$(WASM_CC) --version | head -1
	@$(WASM_LD) --version
	@$(PYTHON) --version
	@node --version
	@dot -V

build: build/columnproof build/columnproof-check build/site/solver.wasm build/site/opening-proof.json $(patsubst web/%,build/site/%,$(WEB))

build/columnproof: src/main.cpp src/board.hpp src/search.hpp src/history.hpp
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(NATIVE) $< -o $@

build/columnproof-check: src/checker.cpp
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(NATIVE) $< -o $@

build/browser.o: src/browser.cpp src/board.hpp src/search.hpp
	@mkdir -p build
	$(WASM_CC) --target=wasm32 -std=c++20 -O3 -nostdlib -ffreestanding -fno-exceptions -fno-rtti -mbulk-memory -c $< -o $@

build/site/solver.wasm: build/browser.o
	@mkdir -p build/site
	$(WASM_LD) --no-entry --strip-all --allow-undefined --export=input --export=evaluate $< -o $@

build/site/opening-proof.json: data/opening-proof.json
	@mkdir -p build/site
	cp $< $@

build/site/%: web/%
	@mkdir -p build/site
	cp $< $@

serve: build
	$(PYTHON) -m http.server --bind 127.0.0.1 --directory build/site $(PORT)

RECEIPT ?= build/query-receipt.json
.PHONY: query-receipt verify-query-receipt explain-query-receipt
query-receipt: build/columnproof build/columnproof-check
	$(PYTHON) tools/query_receipt.py collect "$$MOVES" "$(RECEIPT)" $(ARGS)

verify-query-receipt: build/columnproof-check
	$(PYTHON) tools/query_receipt.py verify "$(RECEIPT)"

explain-query-receipt: build/columnproof-check
	$(PYTHON) tools/query_receipt.py explain "$(RECEIPT)"

solve query: build/columnproof
	build/columnproof $@ "$$MOVES" $(ARGS)

clean:
	rm -rf build

PROFILE ?= quick
PROOF ?=
PROOF_ARGS ?=
RELEASE_DIR ?= build/release
MACOS_PACKAGE ?= build/column-proof-native-darwin-arm64.tar.gz
export MOVES

test: build
	node --test tests/game.test.mjs
	PYTHONPATH=tools $(PYTHON) -m unittest discover -s tests -p '*_test.py'
	$(PYTHON) tools/small.py
	$(PYTHON) tools/arena.py --profile fast
	$(PYTHON) tools/holdout.py --profile fast

prove: build/columnproof-check
	$(PYTHON) tools/proof.py late "$$MOVES" "$(or $(PROOF),build/proof.json)"

verify-proof: build/columnproof-check
	$(PYTHON) tools/proof.py verify "$(or $(PROOF),web/proof.json)" $(PROOF_ARGS)

arena: build/columnproof
	$(PYTHON) tools/arena.py --profile $(if $(filter full,$(PROFILE)),full,fast) $(ARGS)

demo: build
	$(PYTHON) tools/evidence.py demo
	node tests/browser.mjs "$(EVIDENCE)/browser"

bench: build
	$(PYTHON) tools/benchmark.py $(ARGS)

acceptance: build
	$(PYTHON) tools/evidence.py collect "$(EVIDENCE)" --profile "$(PROFILE)"

verify: build
	$(PYTHON) tools/evidence.py verify "$(EVIDENCE)" $(ARGS)

docs:
	$(PYTHON) tools/diagrams.py --check

release: build
	$(PYTHON) tools/release.py pack "$(EVIDENCE)" "$(RELEASE_DIR)" $(ARGS)

macos-package: build/columnproof build/columnproof-check
	$(PYTHON) tools/release.py macos "$(MACOS_PACKAGE)"

ROOT_RECEIPT ?= build/root-campaign.json
.PHONY: root-campaign verify-root-campaign
root-campaign: build/columnproof build/columnproof-check
	$(PYTHON) tools/root_campaign.py collect "$(ROOT_RECEIPT)" --profile $(if $(filter full,$(PROFILE)),full,quick)

verify-root-campaign: build/columnproof-check
	$(PYTHON) tools/root_campaign.py verify "$(ROOT_RECEIPT)"
