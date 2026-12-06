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

.PHONY: bootstrap doctor build test serve solve query prove verify-proof arena demo bench acceptance verify docs release clean

bootstrap: doctor build

doctor:
	@$(CXX) --version | head -1
	@$(WASM_CC) --version | head -1
	@$(WASM_LD) --version
	@$(PYTHON) --version
	@node --version
	@dot -V

build: build/columnproof build/columnproof-check build/site/solver.wasm $(patsubst web/%,build/site/%,$(WEB))

build/columnproof: src/main.cpp src/board.hpp src/search.hpp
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

build/site/%: web/%
	@mkdir -p build/site
	cp $< $@

serve: build
	$(PYTHON) -m http.server --bind 127.0.0.1 --directory build/site $(PORT)

solve query: build/columnproof
	build/columnproof $@ "$(MOVES)" $(ARGS)

clean:
	rm -rf build
