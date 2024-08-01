"""Regenerate diagram sources or verify topology against checked-in SVG."""
import argparse
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET


def diagram_ids(svg):
    root = ET.fromstring(svg)
    namespace = {'svg': 'http://www.w3.org/2000/svg'}
    return sorted((group.get('class'), group.find('svg:title', namespace).text)
                  for group in root.findall('.//svg:g', namespace)
                  if group.get('class') in ('node', 'edge'))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('--check', action='store_true')
    args = cli.parse_args()
    sources = sorted(Path('docs/diagrams').glob('*.dot'))
    if len(sources) != 12:
        cli.exit(2, 'expected twelve editable diagrams\n')
    for path in sources:
        new = subprocess.check_output(['dot', '-Tsvg', str(path)])
        rendered = path.with_suffix('.svg')
        if args.check:
            if diagram_ids(rendered.read_bytes()) != diagram_ids(new):
                cli.exit(2, f'diagram topology differs: {path}\n')
        else:
            rendered.write_bytes(new)


if __name__ == '__main__':
    main()
