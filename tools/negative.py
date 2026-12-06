"""Mutate complete bundles and run the production verifier on each."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from evidence import ROOT, json_file, manifest
from proof import write


def altered(path, name):
    if name == 'wdl':
        doc = json_file(path / 'demo.json')
        doc['native']['wdl'] = 'draw'
        write(path / 'demo.json', doc)
    elif name == 'best-move':
        doc = json_file(path / 'demo.json')
        doc['native']['candidate'] = 1
        doc['native']['optimal'] = [1]
        write(path / 'demo.json', doc)
    elif name == 'input':
        doc = json_file(path / 'demo.json')
        doc['fixture']['moves'] = '4' + doc['fixture']['moves'][1:]
        write(path / 'demo.json', doc)
    elif name == 'proof':
        doc = json_file(path / 'proof.json')
        doc['positions'][0]['score'] += 1
        write(path / 'proof.json', doc)
    elif name == 'rollup':
        doc = json_file(path / 'arena.json')
        doc['cases'].pop()
        write(path / 'arena.json', doc)
    elif name == 'replay':
        doc = json_file(path / 'holdout.json')
        doc['cases'][0]['checker'][0]['result'] ^= 1
        write(path / 'holdout.json', doc)
    elif name == 'missing':
        (path / 'small.json').unlink()
    elif name == 'corruption':
        with (path / 'demo.json').open('ab') as stream:
            stream.write(b'@')
        return
    write(path / 'manifest.json', manifest(path))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    expected = {
        'wdl': 'exact score, WDL or distance mismatch',
        'best-move': 'suboptimal recommendation',
        'input': 'demo input mismatch',
        'proof': 'midgame proof report was falsified',
        'rollup': 'arena workload denominator mismatch',
        'replay': 'holdout checker obligation mismatch',
        'missing': 'small.json',
        'corruption': 'manifest mismatch',
    }
    parent = args.directory.resolve().parent
    results = []
    for name, reason in expected.items():
        with TemporaryDirectory(prefix='negative-', dir=parent) as scratch:
            candidate = Path(scratch) / 'bundle'
            shutil.copytree(args.directory, candidate)
            altered(candidate, name)
            command = [sys.executable, 'tools/evidence.py', 'verify', str(candidate)]
            start = perf_counter()
            process = subprocess.run(command, cwd=ROOT, timeout=120, capture_output=True, text=True, check=False)
            results.append({'case': name, 'expected': reason, 'exit': process.returncode, 'stderr': process.stderr,
                            'milliseconds': round((perf_counter() - start) * 1000),
                            'rejected_for_reason': process.returncode == 2 and reason in process.stderr})
    report = {'schema': 1, 'cases': results, 'passed': all(row['rejected_for_reason'] for row in results)}
    if args.output:
        write(args.output, report)
    else:
        print(json.dumps(report, indent=2))
    return int(not report['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
