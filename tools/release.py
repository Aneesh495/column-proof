"""Package only a verified source-bound preview and record its SHA-256 manifest."""
import argparse
import gzip
import os
from pathlib import Path
import platform
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import zipfile

from evidence import ROOT, digest, json_file, verify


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


def pack(evidence, output, negative):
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
        identity = temp / 'SOURCE.txt'
        identity.write_text(f'{version}\n')
        instructions = temp / 'NATIVE.txt'
        instructions.write_text('Make the package directory current.\n'
                                'Run ./columnproof query 7663722372177157133642212515\n'
                                'Run ./columnproof-check 22 30000 (reads witness and absolute threshold pairs).\n')
        tar_package(temp / f'column-proof-native-{target}.tar.gz', [
            (ROOT / 'build/columnproof', 'column-proof/columnproof'),
            (ROOT / 'build/columnproof-check', 'column-proof/columnproof-check'),
            (ROOT / 'data/opening-proof.json', 'column-proof/opening-proof.json'),
            (instructions, 'column-proof/START.txt'), (identity, 'column-proof/SOURCE.txt'),
        ])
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
            'opening frontiers, Chrome keyboard and touch flows, and eight evidence tampering controls.\n\n'
            'The standard opening is a first-player win in 41 plies with column 4 as the unique optimal start. '
            'Some legal early positions exceed browser or native budgets. The measured coverage is sampled. '
            'The project scope remains a preview.\n\n'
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
    cli.add_argument('evidence', type=Path)
    cli.add_argument('output', type=Path)
    cli.add_argument('--negative', type=Path, default=Path('.evidence/negative.json'))
    args = cli.parse_args()
    try:
        pack(args.evidence.resolve(), args.output.resolve(), args.negative.resolve())
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        cli.exit(2, f'release build rejected: {error}\n')


if __name__ == '__main__':
    main()
