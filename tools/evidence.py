"""Collect source-bound evidence, then validate and replay it independently."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import arena
from oracle import Rules, candidates, distance, label, oracle
import proof

ROOT = arena.ROOT
MAX_FILE = 60_000_000
MAX_TOTAL = 150_000_000

FAST_JOBS = ('small', 'arena', 'holdout', 'benchmark', 'proof', 'browser', 'demo')
FULL_JOBS = FAST_JOBS + ('opening-native', 'opening-check')
INPUTS = ('data/workload.json', 'data/public-positions.json', 'data/demo.json',
          'web/proof.json', 'data/opening-proof.json', 'data/opening-replies.json', 'web/opening.json')


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def digest(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def json_file(path):
    if path.stat().st_size > MAX_FILE:
        raise ValueError(f'oversized evidence at {path.name}')
    return json.loads(path.read_bytes())


def source_identity():
    return {name: digest(ROOT / name) for name in INPUTS}


def first_line(argv):
    process = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, timeout=10, check=False)
    return (process.stdout or process.stderr).partition('\n')[0]


def demo_result():
    fixture = json_file(ROOT / 'data/demo.json')
    result, = arena.batch([fixture['moves']], 2000, cache=18)
    return {'schema': 1, 'fixture': fixture, 'native': result}


def command_map(profile, directory):
    engine_profile = 'full' if profile == 'full' else 'fast'
    return {
        'small': ([sys.executable, 'tools/small.py'], 90),
        'arena': ([sys.executable, 'tools/arena.py', '--profile', engine_profile, '--output', directory / 'arena.json'], 1040),
        'holdout': ([sys.executable, 'tools/holdout.py', '--profile', engine_profile, '--output', directory / 'holdout.json'], 420),
        'benchmark': ([sys.executable, 'tools/benchmark.py', '--output', directory / 'benchmark.json'], 45),
        'proof': ([sys.executable, 'tools/proof.py', 'verify', 'web/proof.json'], 120),
        'browser': (['node', 'tests/browser.mjs', directory / 'browser'], 180),
        'demo': ([sys.executable, 'tools/evidence.py', 'demo'], 20),
        'opening-native': (['build/columnproof', 'query', '', '--cache', '26', '--ms', '1050000'], 1090),
        'opening-check': ([sys.executable, 'tools/proof.py', 'verify', 'data/opening-proof.json',
                            '--native', '--cache', '26', '--workers', '2', '--ms', '480000'], 1800),
    }


def execute(task, command, timeout, directory):
    command = [str(item) for item in command]
    started = perf_counter()
    raw_dir = directory / 'logs'
    output = raw_dir / f'{task}.stdout'
    errors = raw_dir / f'{task}.stderr'
    timed_out = False
    with output.open('wb') as stdout, errors.open('wb') as stderr:
        with subprocess.Popen(command, cwd=ROOT, stdout=stdout, stderr=stderr, start_new_session=True) as process:
            try:
                code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                os.killpg(process.pid, signal.SIGKILL)
                code = process.wait(timeout=10)
    if task in ('small', 'proof', 'demo', 'opening-native', 'opening-check') and code == 0:
        try:
            result = json_file(output)
        except (ValueError, OSError):
            code = 3
        else:
            proof.write(directory / f'{task}.json', result)
    return {'task': task, 'argv': command, 'exit': code, 'timed_out': timed_out,
            'wall_ms': round((perf_counter() - started) * 1000)}


def manifest(directory):
    files = {}
    size = 0
    for path in sorted(directory.rglob('*')):
        if path.is_symlink():
            raise ValueError('symlink in evidence')
        if path.is_file() and path != directory / 'manifest.json':
            size += path.stat().st_size
            if path.stat().st_size > MAX_FILE or size > MAX_TOTAL:
                raise ValueError('bundle exceeds size limits')
            files[path.relative_to(directory).as_posix()] = digest(path)
    return {'schema': 1, 'files': files}


def generate(directory, profile):
    if git('status', '--porcelain'):
        raise ValueError('acceptance requires an isolated, clean checkout')
    if directory.exists() and any(directory.iterdir()):
        raise ValueError('evidence directory already contains records')
    (directory / 'logs').mkdir(parents=True, exist_ok=True)
    jobs = FULL_JOBS if profile == 'full' else FAST_JOBS
    commands = command_map(profile, directory)
    sha = git('rev-parse', 'HEAD')
    stamp = datetime.now(timezone.utc).isoformat()
    proof.write(directory / 'meta.json', {
        'schema': 1, 'source': sha, 'profile': profile, 'inputs': source_identity(),
        'started_utc': stamp, 'id': f'{sha[:12]}-{stamp}', 'system': platform.platform(),
        'processor': first_line(['sysctl', '-n', 'machdep.cpu.brand_string']) if sys.platform == 'darwin' else
        next((line.partition(':')[2].strip() for line in Path('/proc/cpuinfo').read_text().splitlines()
              if line.startswith('model name')), platform.machine()),
        'cpu_count': os.cpu_count(), 'system_ram_bytes': os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') if sys.platform != 'darwin' else
        int(first_line(['sysctl', '-n', 'hw.memsize'])),
        'versions': {'cxx': first_line(['c++', '--version']), 'node': first_line(['node', '--version']),
                     'python': platform.python_version(), 'wasm_linker': first_line(['wasm-ld', '--version'])},
    })
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(execute, job, *commands[job], directory) for job in jobs]
        records = [job.result() for job in futures]
    proof.write(directory / 'run.json', {'schema': 1, 'jobs': records})
    proof.write(directory / 'manifest.json', manifest(directory))
    return all(job['exit'] == 0 and not job['timed_out'] for job in records)


def invariant(condition, problem):
    if not condition:
        raise ValueError(problem)


def valid_demo(result):
    fixture = json_file(ROOT / 'data/demo.json')
    invariant(result.get('fixture') == fixture, 'demo input mismatch')
    moves = fixture['moves']
    board, won = Rules().replay(moves)
    invariant(not won, 'demo terminal')
    evaluate = oracle(Rules())
    scores = [None] * 7
    for col, child, terminal in candidates(Rules(), board, len(moves)):
        scores[col] = 42 - len(moves) if terminal else -evaluate(child, len(moves) + 1)
    expected = {'moves': moves, 'score': max(s for s in scores if s is not None), 'scores': scores}
    mismatch = arena.reasons(expected, result['native'])
    invariant(mismatch is None, f'demo replay: {mismatch}')
    return expected


def verify_arena(directory, profile):
    record = json_file(directory / 'arena.json')
    spec = arena.config()
    original = arena.cases(spec, profile == 'quick')
    mirrored = [{**row, 'group': 'reflection', 'moves': row['moves'].translate(arena.MIRROR)}
                for row in original[::spec['mirror_step']]]
    cases = original + mirrored + arena.public_cases('full' if profile == 'full' else 'fast')
    invariant(record['seed'] == spec['seed'] and len(record['cases']) == len(cases), 'arena workload denominator mismatch')
    for case, row in zip(cases, record['cases'], strict=True):
        invariant(row['case'] == case, 'arena witness selection mismatch')
        invariant(row['failure'] == arena.reasons(case, row['actual']), 'arena false outcome or omitted failure')
        invariant(row['failure'] is None, 'arena did not pass')
    invariant(arena.check_events(record['cases']) == record['groups'], 'incorrect arena rollup')
    return len(original)


def verify_holdout(directory, profile):
    from holdout import frozen
    report = json_file(directory / 'holdout.json')
    work = frozen()
    if profile == 'quick':
        work = [row for row in work if row[0] >= 2][:12]
    invariant(len(work) == len(report['cases']), 'holdout denominator mismatch')
    for (group, moves), row in zip(work, report['cases'], strict=True):
        native = row['native']
        invariant((row['group'], row['moves'], native.get('moves')) == (group, moves, moves), 'holdout input mismatch')
        invariant(not row['failure'] and native['status'] == 'exact' and native['candidate_proved'] and len(row['checker']) == 3,
                  'holdout has unresolved query')
        score = native['range'][0]
        invariant(native['range'] == [score, score] and native['wdl'] == label(score) and
                  native['distance'] == distance(Rules(), score, len(moves)), 'holdout score labels disagree')
        for verdict, witness, goal, expected in zip(row['checker'], [moves, moves, moves + str(native['candidate'])],
                                                   [score, score + 1, 1 - score], [1, 0, 0], strict=True):
            reverse = len(witness) % 2
            invariant((verdict['moves'], verdict['threshold'], verdict['result']) ==
                      (witness, 1 - goal if reverse else goal, int(not expected) if reverse else expected),
                      'holdout checker obligation mismatch')
    return len(work)


def verify_opening(directory):
    original = json_file(directory / 'opening-native.json')
    certificate = json_file(ROOT / 'data/opening-proof.json')
    replies = json_file(ROOT / 'data/opening-replies.json')
    invariant(proof.opening_certificate(original, replies) == certificate, 'native opening certificate differs from frozen source')
    installed = json_file(ROOT / 'web/opening.json')
    invariant(installed == proof.browser_book(certificate), 'compiled opening table differs from verified certificate')
    official = json_file(ROOT / 'data/pons-opening.json')
    invariant([arena.convert(value, 0) for value in official['score']] == certificate['book'][0]['scores'],
              'public opening reference disagrees')
    checker = json_file(directory / 'opening-check.json')
    invariant(checker['book'] == certificate['book'] and checker['positions'] == certificate['positions'] and
              checker['claims'] == len(certificate['claims']), 'opening checker covers a different proof')
    claims = {(row['moves'], row['absolute_threshold']): row['holds'] for row in checker['search_frontiers']}
    for row in certificate['claims']:
        if row['rule'] != 'search':
            continue
        (moves, goal), expected = proof.absolute_claim(row)
        supported = any(history == moves and verdict == expected and (bound >= goal if expected else bound <= goal)
                        for (history, bound), verdict in claims.items())
        invariant(supported, 'missing independent opening frontier')
    return len(claims)


def verify_mobile_budget(directory, fixture):
    report = json_file(directory / 'browser/mobile-budget.json')
    invariant(report['environment'] == 'Chrome mobile emulation' and report['viewport'] == [390, 844],
              'incorrect mobile benchmark environment')
    cases = [('2', 1), (fixture, 2), ('44', 2)]
    book = json_file(ROOT / 'web/opening.json')['entries']
    invariant(book['2']['lo'] == 1 and book['4']['candidate'] == 4 and book['4']['lo'] == -2,
              'mobile benchmark positions have different certified scores')
    expected = [(rate, profile, moves, score) for rate in (1, 4)
                for profile in ('solver', 'analysis') for moves, score in cases]
    invariant(len(report['samples']) == len(expected), 'incorrect mobile benchmark denominator')
    for (rate, profile, moves, score), row in zip(expected, report['samples'], strict=True):
        invariant((row['rate'], row['profile'], row['moves']) == (rate, profile, moves),
                  'mobile benchmark input mismatch')
        answer = row['answer']
        invariant(answer['lo'] <= score <= answer['hi'] and
                  answer['status'] == ('exact' if answer['lo'] == answer['hi'] else 'bounded') and
                  row['elapsed_ms'] >= 0 and 0 <= answer['nodes'] <= (4_600_000 if profile == 'solver' else 7_200_000),
                  'incorrect mobile result or node budget')
        if moves == '2':
            invariant(answer['provenance'] == 'verified-opening' and answer['candidate'] == book[moves]['candidate'] and
                      answer['lo'] == score and answer['hi'] == score, 'cached mobile opening result mismatch')
        if moves == fixture:
            invariant(answer['candidate'] == 6 and answer['lo'] == score and answer['hi'] == score,
                      'mobile midgame recommendation mismatch')
    return len(expected)


def verify(directory, replay_browser=False, deep=False):
    actual = manifest(directory)
    invariant(actual == json_file(directory / 'manifest.json'), 'manifest mismatch')
    meta = json_file(directory / 'meta.json')
    invariant(meta['source'] == git('rev-parse', 'HEAD'), 'source mismatch')
    invariant(meta['inputs'] == source_identity(), 'frozen input mismatch')
    profile = meta['profile']
    invariant(profile in ('quick', 'full'), 'invalid acceptance profile')
    required = FULL_JOBS if profile == 'full' else FAST_JOBS
    recorded = json_file(directory / 'run.json')['jobs']
    invariant(tuple(row['task'] for row in recorded) == required, 'missing acceptance step')
    invariant(all(row['exit'] == 0 and not row['timed_out'] for row in recorded), 'a required step failed or timed out')

    expected = valid_demo(json_file(directory / 'demo.json'))
    saved_proof = json_file(directory / 'proof.json')
    check = proof.check(json_file(ROOT / 'web/proof.json'))
    invariant(check == saved_proof, 'midgame proof report was falsified')
    counts = verify_arena(directory, profile)
    checked = verify_holdout(directory, profile)
    exhaustive = json_file(directory / 'small.json')
    subprocess_result = subprocess.check_output([sys.executable, 'tools/small.py'], cwd=ROOT, timeout=90)
    invariant(json.loads(subprocess_result) == exhaustive, 'tiny exhaustive totals changed on replay')
    fresh = demo_result()
    invariant(arena.reasons(expected, fresh['native']) is None, 'failed native replay')
    browser = json_file(directory / 'browser/browser.json')
    required_browser_steps = [
        'keyboard play as Ruby',
        'branch, export, reload, and keep both futures',
        'play second and inspect every certified opening reply',
        'reject a post-terminal move and recover',
        'resolve the midgame and step its proof',
        'cancel a worker and recover with a bounded reply',
        'reject a terminal board drop and resize cleanly',
        'resume a pending analysis on the engine turn',
        'tap, confirm reply, and inspect a mobile layout',
    ]
    invariant(browser.get('passed') and
              [row.get('label') for row in browser.get('steps', [])] == required_browser_steps and
              all(row['pass'] for row in browser['steps']) and not browser.get('errors'), 'missing browser coverage')
    for name in ('desktop.png', 'mobile.png'):
        invariant((directory / 'browser' / name).read_bytes().startswith(b'\x89PNG\r\n\x1a\n'), 'invalid browser capture')
    mobile_queries = verify_mobile_budget(directory, expected['moves'])
    bench = json_file(directory / 'benchmark.json')
    invariant(bench['native']['cache_bytes'] == 8 << 22 and len(bench['native']['cold']) == 3 and
              len(bench['native']['warm_pairs']) == 6 and len(bench['wasm']['cold']) == len(bench['wasm']['warm']) == 3,
              'benchmark denominator or resource mismatch')
    invariant(bench['native']['cold'][0]['range'] == [expected['score']] * 2 and
              bench['wasm']['cold'][0]['lower'] == bench['wasm']['cold'][0]['upper'] == expected['score'],
              'benchmark did not reconstruct the demo position')
    frontier = verify_opening(directory) if profile == 'full' else 0
    if deep and profile == 'full':
        proof.check(json_file(ROOT / 'data/opening-proof.json'), native=True, cache=26, workers=2, milliseconds=480_000)
    if replay_browser:
        (ROOT / '.evidence').mkdir(exist_ok=True)
        with TemporaryDirectory(prefix='browser-replay-', dir=ROOT / '.evidence') as temp:
            process = subprocess.run(['node', 'tests/browser.mjs', temp], cwd=ROOT, timeout=180, check=False)
            invariant(process.returncode == 0, 'failed browser replay')
            captured = json_file(Path(temp) / 'browser.json')
            invariant([step['label'] for step in captured['steps']] == [step['label'] for step in browser['steps']],
                      'browser replay step mismatch')
    return {'source': meta['source'], 'profile': profile, 'scalar_positions': counts, 'independent_queries': checked,
            'opening_frontiers': frontier, 'browser_steps': 8, 'mobile_queries': mobile_queries, 'passed': True}


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    collect = commands.add_parser('collect')
    collect.add_argument('directory', type=Path)
    collect.add_argument('--profile', choices=['quick', 'full'], default='quick')
    replay = commands.add_parser('verify')
    replay.add_argument('directory', type=Path)
    replay.add_argument('--replay-browser', action='store_true')
    replay.add_argument('--deep', action='store_true')
    commands.add_parser('demo')
    options = parser.parse_args()
    try:
        if options.command == 'demo':
            result = demo_result()
            valid_demo(result)
            print(json.dumps(result, separators=(',', ':')))
            return 0
        directory = options.directory.resolve()
        if options.command == 'collect':
            return int(not generate(directory, options.profile))
        print(json.dumps(verify(directory, options.replay_browser, options.deep), separators=(',', ':')))
        return 0
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(2, f'evidence rejected: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
