"""Deterministic independent coverage and public benchmark comparison."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import subprocess
import sys

from oracle import Rules, distance, label, oracle, quick

ROOT = Path(__file__).resolve().parent.parent
RULES = Rules()
MIRROR = str.maketrans('1234567', '7654321')


def config():
    return json.loads((ROOT / 'data/workload.json').read_text())


def cases(spec, quick_mode=False):
    rng = Random(spec['seed'])
    quotas = {item['id']: min(item['limit'], 35) if quick_mode else item['limit'] for item in spec['groups']}
    seen = {group: set() for group in quotas}
    samples = []
    exact = oracle(RULES)
    for _ in range(spec['walk_limit']):
        moves = ''
        board = RULES.empty()
        for ply in range(1, RULES.capacity + 1):
            col = rng.choice(RULES.legal(board))
            board, won = RULES.drop(board, col, (ply - 1) % 2 + 1)
            moves += str(col + 1)
            if won:
                break
            for group in spec['groups']:
                tag = group['id']
                if len(seen[tag]) == quotas[tag] or not group['plies'][0] <= ply <= group['plies'][1]:
                    continue
                identity = min(board, board[::-1])
                if identity in seen[tag]:
                    continue
                score = quick(RULES, board, moves)
                selection = group['selection']
                if selection == 'win-in-one' and (score is None or score <= 0):
                    continue
                if selection == 'loss-in-two' and (score is None or score >= 0):
                    continue
                if selection == 'decided-in-two' and score is None:
                    continue
                if score is None:
                    score = exact(board, ply)
                seen[tag].add(identity)
                samples.append({'group': tag, 'moves': moves, 'score': score})
        if len(samples) == sum(quotas.values()):
            return samples
    raise ValueError(f'walk limit exceeded: {[(tag, len(rows)) for tag, rows in seen.items()]}')


def batch(moves, milliseconds=3000, timeout=300, cache=20):
    run = subprocess.run([ROOT / 'build/columnproof', 'batch', '--ms', str(milliseconds), '--cache', str(cache)],
                         input=''.join(line + '\n' for line in moves), text=True, capture_output=True,
                         check=False, timeout=timeout, cwd=ROOT)
    if run.returncode:
        raise ValueError(run.stderr.strip() or f'batch exited {run.returncode}')
    rows = [json.loads(line) for line in run.stdout.splitlines()]
    if len(rows) != len(moves):
        raise ValueError('batch omitted queries')
    return rows


def solve(moves, milliseconds=3000, cache=20):
    run = subprocess.run([ROOT / 'build/columnproof', 'solve', moves, '--ms', str(milliseconds), '--cache', str(cache)],
                         text=True, capture_output=True, timeout=milliseconds / 1000 + 5, check=True, cwd=ROOT)
    return json.loads(run.stdout)


def root_stream(moves, milliseconds, cache, timeout):
    # The native query supports pooled tables, but a root-only workload avoids
    # spending the early tactical budget on intentionally bad alternatives.
    run = subprocess.run([ROOT / 'build/columnproof', 'batch', '--value-only',
                          '--ms', str(milliseconds), '--cache', str(cache)], cwd=ROOT,
                         text=True, capture_output=True, timeout=timeout, check=True,
                         input=''.join(history + '\n' for history in moves))
    rows = [json.loads(line) for line in run.stdout.splitlines()]
    if len(rows) != len(moves):
        raise ValueError('root batch omitted queries')
    return rows


def reasons(entry, result):
    moves, score = entry['moves'], entry['score']
    expected = [score, score]
    if result.get('moves') != moves:
        return 'history mismatch'
    bounds = result.get('range')
    if type(bounds) is not list or len(bounds) != 2 or not bounds[0] <= score <= bounds[1]:
        return 'oracle outside native bounds'
    if result.get('status') != 'exact':
        return 'deadline or node limit'
    if (bounds != expected or result.get('wdl') != label(score) or
            result.get('distance') != distance(RULES, score, len(moves))):
        return 'exact score, WDL or distance mismatch'
    if 'scores' not in entry:
        return None
    vector = {row['column']: row['range'] for row in result.get('movescores', [])}
    answer = {ix + 1: [s, s] for ix, s in enumerate(entry['scores']) if s is not None}
    if result.get('alternatives_complete') is not True:
        return 'alternatives did not complete'
    if vector != answer:
        return 'external move scores differ'
    best = sorted(col for col, pair in answer.items() if pair == expected)
    if result.get('optimal') != best or result.get('candidate') not in best:
        return 'suboptimal recommendation'
    return None


def convert(legacy, n):
    if legacy is None or legacy == 0:
        return legacy
    return 2 * legacy - (n % 2) if legacy > 0 else 2 * legacy + (1 - n % 2)


def public_cases(profile):
    frozen = json.loads((ROOT / 'data/public-positions.json').read_text())
    selected = []
    for suite in frozen['cases']:
        group = suite['suite']
        if profile == 'fast' and group not in ('easy_end', 'medium_end'):
            continue
        for record in suite['rows']:
            n = len(record['sequence'])
            selected.append({'group': f'public/{group}', 'moves': record['sequence'], 'public_row': record['row'],
                             'score': convert(record['score'], n),
                             'scores': [convert(score, n) for score in record['analysis']]})
    return selected


def check_events(rows):
    groups = {}
    for row in rows:
        item = groups.setdefault(row['case']['group'], Counter())
        item['attempted'] += 1
        item['passed' if row['failure'] is None else 'failed'] += 1
        item[label(row['case']['score'])] += 1
    return groups


def compare(work, results):
    return [{'case': case, 'actual': actual, 'failure': reasons(case, actual)}
            for case, actual in zip(work, results, strict=True)]


def run(profile):
    spec = config()
    corpus = cases(spec, profile == 'fast')
    mirrors = [{**record, 'group': 'reflection', 'moves': record['moves'].translate(MIRROR)}
               for record in corpus[::spec['mirror_step']]]
    rows = compare(corpus + mirrors, root_stream([r['moves'] for r in corpus + mirrors],
                   spec['query_milliseconds'], spec['cache_bits'], spec['process_seconds']))
    external = public_cases(profile)
    rows += compare(external, batch([case['moves'] for case in external],
                   15_000 if profile == 'fast' else 150_000, timeout=900, cache=22 if profile == 'fast' else 25))
    return {'schema': 1, 'profile': profile, 'seed': spec['seed'], 'cases': rows, 'groups': check_events(rows)}


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('--profile', choices=['fast', 'full'], default='fast')
    cli.add_argument('--output', default='-')
    args = cli.parse_args()
    evidence = run(args.profile)
    if args.output == '-':
        print(json.dumps(evidence['groups'], sort_keys=True))
    else:
        from proof import write
        write(args.output, evidence)
    return int(any(row['failure'] for row in evidence['cases']))


if __name__ == '__main__':
    sys.exit(main())
