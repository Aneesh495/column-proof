"""Recompute a frozen, unfiltered midgame sample in the separate checker."""

import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import subprocess

from arena import ROOT, RULES, root_stream
from proof import write

SEED = 0x61DA791
PLAN = ((16, 20), (21, 25), (26, 29), (30, 35))


def frozen():
    rng = Random(SEED)
    groups = [[] for _ in PLAN]
    visited = set()
    for _ in range(15_000):
        n = rng.randrange(len(PLAN))
        if len(groups[n]) >= 20:
            continue
        steps = rng.randint(*PLAN[n])
        board = RULES.empty()
        moves = ''
        for ply in range(steps):
            col = rng.choice(RULES.legal(board))
            board, win = RULES.drop(board, col, (ply % 2) + 1)
            moves += str(col + 1)
            if win:
                break
        else:
            if min(board, board[::-1]) not in visited:
                visited.add(min(board, board[::-1]))
                groups[n].append(moves)
        if all(len(group) >= 20 for group in groups):
            return [(n, moves) for n, group in enumerate(groups) for moves in group]
    raise ValueError('holdout generation exceeded its walk limit')


def test(profile):
    workload = frozen()
    if profile == 'fast':
        workload = [row for row in workload if row[0] >= 2][:12]
    native = root_stream([moves for _, moves in workload], 5000, 22, 160)
    obligations = []
    records = []
    by_phase = {}
    for (group, moves), result in zip(workload, native, strict=True):
        row = {'group': group, 'moves': moves, 'native': result, 'checker': [], 'failure': None}
        records.append(row)
        by_phase.setdefault(str(group), Counter())['attempted'] += 1
        if result.get('status') != 'exact' or not result.get('candidate_proved'):
            row['failure'] = 'native budget'
            continue
        score = result['range'][0]
        for witness, threshold, expected in ((moves, score, True), (moves, score + 1, False),
                                             (moves + str(result['candidate']), 1 - score, False)):
            reverse = len(witness) % 2 == 1
            obligations.append((row, witness, 1 - threshold if reverse else threshold, not expected if reverse else expected))
    payload = ''.join(f'{moves} {goal}\n' for _, moves, goal, _ in obligations)
    process = subprocess.run([ROOT / 'build/columnproof-check', '22', '30000'], input=payload, text=True,
                             capture_output=True, timeout=200, check=False, cwd=ROOT)
    replies = process.stdout.splitlines()
    for (row, moves, goal, expected), line in zip(obligations, replies):
        verdict, nodes, microseconds = map(int, line.split())
        row['checker'].append({'moves': moves, 'threshold': goal, 'result': verdict,
                               'nodes': nodes, 'microseconds': microseconds})
        if verdict != int(expected):
            row['failure'] = 'independent checker disagreed'
    for row in records:
        if not row['failure'] and len(row['checker']) != 3:
            row['failure'] = 'incomplete independent replay'
        by_phase[str(row['group'])]['failed' if row['failure'] else 'passed'] += 1
    return {'schema': 1, 'profile': profile, 'seed': SEED, 'cases': records, 'groups': by_phase,
            'checker_exit': process.returncode, 'checker_stderr': process.stderr}


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('--profile', choices=['fast', 'full'], default='fast')
    cli.add_argument('--output')
    args = cli.parse_args()
    report = test(args.profile)
    if args.output:
        write(Path(args.output), report)
    print(json.dumps(report['groups'], sort_keys=True))
    return int(any(row['failure'] for row in report['cases']))


if __name__ == '__main__':
    raise SystemExit(main())
