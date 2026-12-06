"""Observe native process startup, warm cache reuse, and WASM worker limits."""
import argparse
import json
import platform
import subprocess
from time import perf_counter

from arena import ROOT, batch
from proof import write


def benchmark():
    fixture = json.loads((ROOT / 'data/demo.json').read_bytes())['moves']
    sample = [fixture, '1212121', '44']
    cold = []
    for moves in sample:
        started = perf_counter()
        row, = batch([moves], 500, cache=22)
        cold.append({'wall_ms': (perf_counter() - started) * 1000, **row})
    warm = batch([moves for pair in zip(sample, sample) for moves in pair], 500, cache=22)
    wasm = json.loads(subprocess.check_output(['node', 'tools/benchmark.mjs', *sample], cwd=ROOT, timeout=20))
    return {'schema': 1, 'platform': platform.platform(), 'native': {'cold': cold, 'warm_pairs': warm,
            'cache_bytes': 8 << 22, 'time_limit_ms': 500}, 'wasm': wasm}


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('--output')
    args = cli.parse_args()
    result = benchmark()
    if args.output:
        write(args.output, result)
    else:
        print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
