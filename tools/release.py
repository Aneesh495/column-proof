"""Package only a verified source-bound preview and record its SHA-256 manifest."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import zipfile

from evidence import ROOT, digest, git, json_file, valid_demo, verify

MAC_ASSET = 'column-proof-native-darwin-arm64.tar.gz'


def tar_package(target, files):
    with target.open('wb') as output:
        with gzip.GzipFile(filename='', mode='wb', fileobj=output, mtime=0) as zipped:
            with tarfile.open(mode='w|', fileobj=zipped) as tar:
                for source, name in files:
                    info = tar.gettarinfo(str(source), name)
                    info.uid = info.gid = 0
                    info.uname = info.gname = ''
                    info.mtime = 0
                    info.mode = 0o755 if os.access(source, os.X_OK) else 0o644
                    with source.open('rb') as data:
                        tar.addfile(info, data)


def native_package(target, source):
    fixture = json_file(ROOT / 'data/demo.json')
    moves = fixture['moves']
    score = fixture['expected']['score']
    binaries = [ROOT / 'build/columnproof', ROOT / 'build/columnproof-check']
    result = json.loads(subprocess.check_output(
        [binaries[0], 'query', moves, '--cache', '18', '--ms', '2000'], text=True, timeout=10))
    valid_demo({'fixture': fixture, 'native': result})
    checks = subprocess.check_output(
        [binaries[1], '18', '2000'], input=f'{moves} {score}\n{moves} {score + 1}\n', text=True, timeout=10).splitlines()
    if [int(row.split()[0]) for row in checks] != [1, 0]:
        raise ValueError('native checker smoke disagrees with the fixture')
    with TemporaryDirectory(prefix='native-package-', dir=target.parent) as temp:
        stage = Path(temp)
        identity = stage / 'SOURCE.txt'
        identity.write_text(f'{source}\n')
        instructions = stage / 'START.txt'
        instructions.write_text('Make the package directory current.\n'
                                f'Run ./columnproof query {moves}\n'
                                'Run ./columnproof-check 22 30000 (reads witness and absolute threshold pairs).\n')
        smoke = stage / 'SMOKE.json'
        smoke.write_text(json.dumps({
            'source': source, 'system': platform.system(), 'arch': platform.machine(),
            'native': result, 'checker': checks, 'binary_sha256': {path.name: digest(path) for path in binaries},
        }, indent=2) + '\n')
        archive = stage / target.name
        tar_package(archive, [(path, f'column-proof/{path.name}') for path in
                              [*binaries, ROOT / 'data/opening-proof.json', instructions, identity, smoke]])
        archive.replace(target)


def verify_macos(archive, source):
    if archive.stat().st_size > 2_000_000:
        raise ValueError('oversized native package')
    with tarfile.open(archive, 'r:gz') as tar:
        expected = {'columnproof', 'columnproof-check', 'opening-proof.json', 'START.txt', 'SOURCE.txt', 'SMOKE.json'}
        files = tar.getmembers()
        if (len(files) != len(expected) or {member.name for member in files} != {f'column-proof/{name}' for name in expected}
                or any(not member.isfile() or member.size > 1_000_000 for member in files)):
            raise ValueError('unexpected native archive contents')

        def contents(name):
            with tar.extractfile('column-proof/' + name) as file:
                return file.read()

        smoke = json.loads(contents('SMOKE.json'))
        if (contents('SOURCE.txt').decode().strip() != source or smoke['source'] != source or
                smoke['system'] != 'Darwin' or smoke['arch'] != 'arm64'):
            raise ValueError('native Apple Silicon source or architecture mismatch')
        for name in ('columnproof', 'columnproof-check'):
            data = contents(name)
            if (len(data) < 16 or struct.unpack_from('<Iiii', data)[:2] != (0xfeedfacf, 0x0100000c)
                    or hashlib.sha256(data).hexdigest() != smoke['binary_sha256'][name]):
                raise ValueError('native Apple Silicon executable does not match its smoke record')
        fixture = json_file(ROOT / 'data/demo.json')
        valid_demo({'fixture': fixture, 'native': smoke['native']})
        if ([int(row.split()[0]) for row in smoke['checker']] != [1, 0] or
                contents('opening-proof.json') != (ROOT / 'data/opening-proof.json').read_bytes()):
            raise ValueError('native Apple Silicon proof or smoke verdict mismatch')


def pack(evidence, output, negative, macos=None):
    summary = verify(evidence)
    controls = json_file(negative)
    if (controls.get('passed') is not True or len(controls.get('cases', [])) != 8 or
            any(row['rejected_for_reason'] is not True or row['exit'] != 2 for row in controls['cases'])):
        raise ValueError('semantic negative controls did not pass')
    if output.exists() and any(output.iterdir()):
        raise ValueError('release directory already contains files')
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='column-proof-release-', dir=output.parent) as stage:
        temp = Path(stage)
        version = summary['source']
        with zipfile.ZipFile(temp / 'column-proof-web.zip', 'w', compression=zipfile.ZIP_DEFLATED) as web:
            for asset in sorted((ROOT / 'build/site').iterdir()):
                info = zipfile.ZipInfo(f'column-proof/{asset.name}')
                info.external_attr = 0o644 << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                web.writestr(info, asset.read_bytes())
            info = zipfile.ZipInfo('column-proof/START.txt')
            web.writestr(info, f'Column Proof\nSource {version}\n\nIn this directory, run:\n'
                               '  python3 -m http.server --bind 127.0.0.1 8080\n'
                               'Open http://127.0.0.1:8080 in your browser.\n')
        target = f'{platform.system().lower()}-{platform.machine()}'
        native_package(temp / f'column-proof-native-{target}.tar.gz', version)
        if macos:
            verify_macos(macos, version)
            shutil.copyfile(macos, temp / MAC_ASSET)
        tar_package(temp / 'column-proof-evidence.tar.gz', [
            *[(path, 'evidence/' + path.relative_to(evidence).as_posix())
              for path in sorted(evidence.rglob('*')) if path.is_file()],
            (negative, 'negative-controls.json'),
        ])
        notes = temp / 'RELEASE.md'
        notes.write_text(
            '# Column Proof preview\n\n'
            f'Source commit `{version}`.\n\n'
            'Play either side, explore replay branches, import or export a game, and request '
            'position analysis or inspect a sample proof. The native engine supports replayable exact-query limits.\n\n'
            f'The {summary["profile"]} evidence bundle covers {summary["scalar_positions"]:,} stratified queries, '
            f'{summary["independent_queries"]} independently checked midgame queries, {summary["opening_frontiers"]} '
            f'opening frontiers, Chrome keyboard and touch flows, {summary["mobile_queries"]} mobile-emulated '
            'budget queries, and eight evidence tampering controls.\n\n'
            'The standard opening is a first-player win in 41 plies with column 4 as the unique optimal start. '
            'The browser has a verified score and an optimal reply after each legal first move. '
            'Some later positions exceed browser or native budgets. The project scope remains a preview.\n\n'
            'Unzip the web package, run the Python HTTP server command in START.txt, and open the loopback URL. '
            'Use the native archive on the matching OS and CPU. Verify downloads against SHA256SUMS.\n'
        )
        assets = sorted(path for path in temp.iterdir() if path.suffix in ('.zip', '.gz', '.md'))
        as_lines = ''.join(f'{digest(path)}  {path.name}\n' for path in assets)
        (temp / 'SHA256SUMS').write_text(as_lines)
        output.mkdir(exist_ok=True)
        for asset in [*assets, temp / 'SHA256SUMS']:
            asset.replace(output / asset.name)


def main():
    cli = argparse.ArgumentParser()
    modes = cli.add_subparsers(dest='command', required=True)
    release = modes.add_parser('pack')
    release.add_argument('evidence', type=Path)
    release.add_argument('output', type=Path)
    release.add_argument('--negative', type=Path, default=Path('.evidence/negative.json'))
    release.add_argument('--macos', type=Path)
    mac = modes.add_parser('macos')
    mac.add_argument('output', type=Path)
    args = cli.parse_args()
    try:
        if args.command == 'macos':
            if git('status', '--porcelain') or platform.system() != 'Darwin' or platform.machine() != 'arm64':
                raise ValueError('Apple Silicon packaging requires a clean Apple Silicon checkout')
            output = args.output.resolve()
            output.parent.mkdir(parents=True, exist_ok=True)
            source = git('rev-parse', 'HEAD')
            native_package(output, source)
            verify_macos(output, source)
        else:
            pack(args.evidence.resolve(), args.output.resolve(), args.negative.resolve(),
                 args.macos.resolve() if args.macos else None)
    except (ValueError, OSError, KeyError, subprocess.SubprocessError, tarfile.TarError) as error:
        cli.exit(2, f'release build rejected: {error}\n')


if __name__ == '__main__':
    main()
