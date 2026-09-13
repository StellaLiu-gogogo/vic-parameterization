#!/usr/bin/env python
"""Inline every local image of an HTML page as a data URI.

A documentation page that references its figures by relative path stops
showing them the moment it is downloaded on its own. This rewrites each
``<img src="...">`` that points at a local PNG/JPEG/GIF/SVG into a
``data:`` URI, so the page is one self-contained file. Remote (http) and
already-inlined (data:) sources are left alone.

Usage:
    python inline_html_figures.py --html docs/page.html --out docs/page.html
    python inline_html_figures.py --html docs/page.html --out /tmp/page_standalone.html --base docs
"""
import argparse
import base64
import os
import re

MIME = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
        '.gif': 'image/gif', '.svg': 'image/svg+xml', '.webp': 'image/webp'}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--html', required=True, help='input HTML file')
    ap.add_argument('--out', required=True, help='output HTML file (may equal --html)')
    ap.add_argument('--base', default=None,
                    help='directory relative paths are resolved against '
                         '(default: the directory of --html)')
    args = ap.parse_args()
    base = args.base or os.path.dirname(os.path.abspath(args.html))
    html = open(args.html, encoding='utf-8').read()
    n_done, n_skip, missing = 0, 0, []

    def repl(m):
        nonlocal n_done, n_skip
        src = m.group(2)
        if src.startswith(('http://', 'https://', 'data:', '//')):
            n_skip += 1
            return m.group(0)
        path = os.path.join(base, src)
        ext = os.path.splitext(src)[1].lower()
        if ext not in MIME or not os.path.exists(path):
            missing.append(src)
            return m.group(0)
        with open(path, 'rb') as fh:
            b64 = base64.b64encode(fh.read()).decode('ascii')
        n_done += 1
        return f'{m.group(1)}data:{MIME[ext]};base64,{b64}{m.group(3)}'

    out = re.sub(r'(<img\b[^>]*?\bsrc=")([^"]+)(")', repl, html, flags=re.IGNORECASE)
    with open(args.out, 'w', encoding='utf-8') as fh:
        fh.write(out)
    print(f'inlined {n_done} image(s), left {n_skip} remote/data source(s) untouched; '
          f'output {os.path.getsize(args.out) / 1e6:.1f} MB -> {args.out}')
    if missing:
        print('NOT inlined (missing or unsupported):')
        for s in missing:
            print('  ', s)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
