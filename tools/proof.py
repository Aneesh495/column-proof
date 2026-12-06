"""Build and validate threshold proof certificates with scalar witness replay."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess

from oracle import Rules, candidates, oracle

RULES = Rules()
MAX_BYTES = 4_000_000
MAX_NODES = 30_000
CHECKER = Path('build/columnproof-check').resolve()
MIRROR = str.maketrans('1234567', '7654321')


def absolute_claim(node):
    """Translate a relative claim to the checker's Ruby-side predicate."""
    moves, threshold, holds = node['moves'], node['threshold'], node['holds']
    canonical = min(moves, moves.translate(MIRROR))
    if len(moves) % 2:
        return (canonical, 1 - threshold), not holds
    return (canonical, threshold), holds


def read(path):
    with Path(path).open('rb') as file:
        raw = file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('certificate exceeds size limit')
    return json.loads(raw)


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(path.suffix + '.tmp')
    with draft.open('w', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')
    draft.replace(path)


def known(rules, solve, moves):
    board, won = rules.replay(moves)
    ply = len(moves)
    return ply - rules.capacity - 1 if won else solve(board, ply)


def late_certificate(moves, levels):
    if len(moves) < 28:
        raise ValueError('scalar proof generation requires a witness of at least 28 plies')
    solve = oracle(RULES)
    score = known(RULES, solve, moves)
    search = {'schema': 1, 'claims': [], 'roots': [], 'positions': [], 'book': []}
    memo = {}

    def add(history, threshold, depth):
        key = (history, threshold)
        if key in memo:
            return memo[key]
        score = known(RULES, solve, history)
        holds = score >= threshold
        board, won = RULES.replay(history)
        node = {'moves': history, 'threshold': threshold, 'holds': holds, 'rule': 'terminal', 'children': []}
        index = len(search['claims'])
        search['claims'].append(node)
        memo[key] = index
        legal = () if won else RULES.legal(board)
        if legal and depth > 0:
            node['rule'] = 'branch'
            for col in legal:
                child = history + str(col + 1)
                verdict = known(RULES, solve, child) >= 1 - threshold
                if not holds or not verdict:
                    node['children'].append(add(child, 1 - threshold, depth - 1))
                if holds and node['children']:
                    break
        elif legal:
            node['rule'] = 'scalar'
        return index

    roots = [add(moves, score, levels), add(moves, score + 1, levels)]
    search['roots'].extend(roots)
    search['positions'].append({'moves': moves, 'score': score, 'lower': roots[0], 'upper': roots[1]})
    return search


def opening_certificate(native, replies=None):
    if native.get('moves') != '' or native.get('status') != 'exact' or not native.get('alternatives_complete'):
        raise ValueError('opening statement requires a complete native root query')
    lo, hi = native['range']
    if lo != hi:
        raise ValueError('opening range is nonexact')
    rows = native['movescores']
    scores = [row['range'][0] for row in rows]
    if len(scores) != 7 or any(row['range'][0] != row['range'][1] for row in rows) or max(scores) != lo:
        raise ValueError('opening alternatives are inconsistent')
    certificate = {'schema': 1, 'claims': [], 'roots': [], 'positions': [], 'book': []}
    claims = certificate['claims']
    by_key = {}

    def add(moves, threshold, holds, rule, children):
        key = (moves, threshold)
        if key in by_key:
            index = by_key[key]
            if claims[index]['holds'] != holds:
                raise ValueError('contradictory claim from opening results')
            return index
        index = len(claims)
        by_key[key] = index
        claims.append({'moves': moves, 'threshold': threshold, 'holds': holds, 'rule': rule, 'children': children})
        return index

    lower = []
    upper = []
    for col, score in enumerate(scores, start=1):
        child = str(col)
        # Scores in the native vector use the parent's perspective.
        lower.append(add(child, -score, True, 'search', []))
        upper.append(add(child, 1 - score, False, 'search', []))
        certificate['positions'].append({'moves': child, 'score': -score, 'lower': lower[-1], 'upper': upper[-1]})
    best = scores.index(lo) + 1
    low_child = add(str(best), 1 - lo, False, 'search', [])
    high_children = [add(str(col), -lo, True, 'search', []) for col in range(1, 8)]
    roots = [add('', lo, True, 'branch', [low_child]), add('', lo + 1, False, 'branch', high_children)]
    certificate['roots'] = roots
    certificate['positions'].insert(0, {'moves': '', 'score': lo, 'lower': roots[0], 'upper': roots[1]})
    certificate['book'].append({'moves': '', 'columns': list(range(1, 8)), 'scores': scores, 'best': best})
    if replies is not None:
        if set(replies) != set('1234') or any(type(col) is not int or not 1 <= col <= 7 for col in replies.values()):
            fail('expected a candidate for each canonical first move')
        for position in certificate['positions'][1:]:
            moves, score = position['moves'], position['score']
            reflected = moves.translate(MIRROR)
            col = replies[min(moves, reflected)]
            if reflected < moves:
                col = 8 - col
            witness = add(moves + str(col), 1 - score, False, 'search', [])
            lower_claim = claims[position['lower']]
            lower_claim.update(rule='branch', children=[witness])
            certificate['book'].append({'moves': moves, 'columns': [col], 'scores': [score], 'best': col})
    return certificate


def fail(message):
    raise ValueError(message)


def check(document, native=False, cache=25, milliseconds=300_000, workers=1):
    if type(document) is not dict or document.get('schema') != 1:
        fail('unsupported certificate')
    claims = document.get('claims')
    roots = document.get('roots')
    positions = document.get('positions')
    book = document.get('book')
    if not all(type(part) is list for part in (claims, roots, positions, book)) or not 1 <= len(claims) <= MAX_NODES:
        fail('certificate size or shape')
    if not roots or not positions or len(roots) > len(claims) or len(positions) > len(claims):
        fail('missing claims or positions')

    def get(index):
        if type(index) is not int or not 0 <= index < len(claims):
            fail('invalid child identifier')
        return claims[index]

    visited = set()
    scalar = oracle(RULES)
    # Reflected search leaves reduce separate checker work. All witnesses
    # are still replayed by the scalar rules before frontier evaluation.
    jobs = {}
    scalar_leaves = 0

    def visit(index):
        nonlocal scalar_leaves
        node = get(index)
        if index in visited:
            return
        if type(node) is not dict or set(node) != {'moves', 'threshold', 'holds', 'rule', 'children'}:
            fail('unexpected claim structure')
        moves, threshold, holds = node['moves'], node['threshold'], node['holds']
        if type(threshold) is not int or not -43 <= threshold <= 43 or type(holds) is not bool:
            fail('invalid threshold or verdict')
        board, won = RULES.replay(moves)
        ply = len(moves)
        legal = () if won else RULES.legal(board)
        children = node['children']
        if type(children) is not list or len(children) > 7:
            fail('invalid branch fanout')
        rule = node['rule']
        visited.add(index)
        if rule == 'branch':
            if not legal or not children:
                fail('branch without a legal child')
            columns_seen = set()
            for child_id in children:
                child = get(child_id)
                if type(child) is not dict:
                    fail('invalid child object')
                child_moves = child.get('moves')
                if not isinstance(child_moves, str) or child_moves[:-1] != moves or not child_moves[-1:] in '1234567':
                    fail('child does not extend parent witness by one drop')
                column = int(child_moves[-1]) - 1
                if column not in legal or column in columns_seen:
                    fail('duplicate or illegal child')
                columns_seen.add(column)
                if child.get('threshold') != 1 - threshold or child.get('holds') is not (not holds):
                    fail('child claim does not justify parent')
                visit(child_id)
            if len(children) != (1 if holds else len(legal)):
                fail('insufficient AND/OR branches')
            return
        if children:
            fail('leaf contains child edges')
        if rule == 'terminal':
            if legal or ((ply - 43 if won else 0) >= threshold) is not holds:
                fail('invalid terminal verdict')
        elif rule == 'scalar':
            if not legal or ply < 28 or (scalar(board, ply) >= threshold) is not holds:
                fail('scalar leaf verdict is false')
            scalar_leaves += 1
        elif rule == 'search':
            if not native or not legal:
                fail('independent search leaf requires the native profile')
            absolute, truth = absolute_claim(node)
            if absolute in jobs and jobs[absolute] != truth:
                fail('contradictory search frontier')
            jobs[absolute] = truth
        else:
            fail('unknown proof method')

    scores = {}
    lowers = {}
    for position in positions:
        if type(position) is not dict or set(position) != {'moves', 'score', 'lower', 'upper'}:
            fail('unexpected exact-position statement')
        history, score = position['moves'], position['score']
        if type(score) is not int or not -42 <= score <= 42 or history in scores:
            fail('invalid or duplicate exact position')
        for kind, threshold, holds in [('lower', score, True), ('upper', score + 1, False)]:
            idx = position[kind]
            visit(idx)
            node = get(idx)
            if node['moves'] != history or node['threshold'] != threshold or node['holds'] is not holds:
                fail('score is not implied by proof bounds')
        scores[history] = score
        lowers[history] = get(position['lower'])
    for root in roots:
        visit(root)
    if len(visited) != len(claims) or len(set(roots)) != len(roots):
        fail('detached or duplicate claims')

    listed = set()
    for row in book:
        if type(row) is not dict or set(row) != {'moves', 'columns', 'scores', 'best'}:
            fail('invalid book row')
        moves = row['moves']
        board, won = RULES.replay(moves)
        legal = [] if won else [col + 1 for col in RULES.legal(board)]
        columns = row['columns']
        best = row['best']
        if moves in listed or type(best) is not int or best not in legal or moves not in scores:
            fail('invalid book position or candidate')
        listed.add(moves)
        if columns != legal:
            lower = lowers[moves]
            if (columns != [best] or row['scores'] != [scores[moves]] or lower['rule'] != 'branch' or
                    get(lower['children'][0])['moves'] != moves + str(best)):
                fail('book candidate lacks a matching optimal witness')
            continue
        source = [-scores.get(moves + str(col), 99) for col in legal]
        if row['scores'] != source or -99 in source:
            fail('book alternatives lack exact child support')
        if source[legal.index(best)] != scores[moves] or max(source) != scores[moves]:
            fail('book recommends a suboptimal move')

    strongest = {}
    for (moves, threshold), expected in jobs.items():
        key = (moves, expected)
        if key not in strongest or (threshold > strongest[key] if expected else threshold < strongest[key]):
            strongest[key] = threshold
    by_move = {}
    for (moves, expected), goal in strongest.items():
        by_move.setdefault(moves, []).append((goal, expected))
    for bounds in by_move.values():
        if len(bounds) == 2 and max(bounds)[1]:
            fail('contradictory frontier bounds')

    def replay_frontier(pair):
        moves, obligations = pair
        payload = ''.join(f'{moves or "."} {threshold}\n' for threshold, _ in obligations)
        proc = subprocess.run([CHECKER, str(cache), str(milliseconds)], text=True, input=payload,
                              capture_output=True, timeout=(milliseconds / 1000 + 5) * len(obligations) + 5, check=False)
        if proc.returncode:
            fail('checker failed replay: ' + proc.stderr.strip())
        lines = proc.stdout.splitlines()
        if len(lines) != len(obligations):
            fail('checker replay omitted a frontier')
        records = []
        for (threshold, expected), line in zip(obligations, lines, strict=True):
            verdict, nodes, microseconds = map(int, line.split())
            if verdict != int(expected):
                fail(f'independent search rejected frontier {moves} {threshold}')
            records.append({'moves': moves, 'absolute_threshold': threshold, 'holds': expected,
                            'nodes': nodes, 'microseconds': microseconds})
        return records

    if not 1 <= workers <= 4 or not 12 <= cache <= 27 or workers * (8 << cache) > 2_147_483_648:
        fail('checker resource envelope exceeded')
    with ThreadPoolExecutor(max_workers=workers) as pool:
        replay_stats = [row for records in pool.map(replay_frontier, by_move.items()) for row in records]
    return {'claims': len(visited), 'scalar_leaves': scalar_leaves, 'search_frontiers': replay_stats,
            'frontiers_implied': len(jobs) - len(replay_stats), 'positions': positions, 'book': book}


def browser_book(certificate):
    entries = {}
    for line in certificate['book']:
        moves = line['moves']
        best = max(line['scores'])
        mask = sum(1 << (col - 1) for col, score in zip(line['columns'], line['scores'], strict=True) if score == best)
        entries[moves] = {'status': 'exact', 'lo': best, 'hi': best, 'candidate': line['best'], 'optimal': mask,
                          'stopped': False, 'alternatives': [{'column': col, 'lower': score, 'upper': score, 'proved': score == best}
                          for col, score in zip(line['columns'], line['scores'], strict=True)]}
    return {'schema': 1, 'entries': entries}


def main():
    cli = argparse.ArgumentParser()
    actions = cli.add_subparsers(dest='command', required=True)
    late = actions.add_parser('late')
    late.add_argument('moves')
    late.add_argument('output')
    late.add_argument('--levels', type=int, choices=range(1, 5), default=3)
    root = actions.add_parser('opening')
    root.add_argument('source')
    root.add_argument('output')
    root.add_argument('--book')
    root.add_argument('--replies', help='frozen map of first moves 1 through 4 to candidate columns')
    verify = actions.add_parser('verify')
    verify.add_argument('certificate')
    verify.add_argument('--native', action='store_true')
    verify.add_argument('--cache', type=int, default=25)
    verify.add_argument('--ms', type=int, default=300_000)
    verify.add_argument('--workers', type=int, default=1)
    args = cli.parse_args()
    try:
        if args.command == 'late':
            write(args.output, late_certificate(args.moves, args.levels))
        elif args.command == 'opening':
            result = opening_certificate(read(args.source), read(args.replies) if args.replies else None)
            write(args.output, result)
            if args.book:
                write(args.book, browser_book(result))
        else:
            print(json.dumps(check(read(args.certificate), args.native, args.cache, args.ms, args.workers), separators=(',', ':')))
    except (ValueError, OSError, IndexError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        cli.exit(2, f'proof rejected: {error}\n')


if __name__ == '__main__':
    main()
