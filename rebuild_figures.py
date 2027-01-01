"""Build the four manuscript figures from public inputs in a separate output folder."""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from verify import ROOT, check


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--plots-only', action='store_true', help='Build Figs. 2–4 without TeX')
    ap.add_argument('--cached', action='store_true', help='Use only local Tectonic packages')
    args = ap.parse_args()
    check()
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        inputs = tmp/'data'
        inputs.mkdir()
        for f in (ROOT/'data').glob('*.csv'):
            shutil.copyfile(f, inputs/f.name)
        for script in ('draw_2.py','draw_3_4.py'):
            subprocess.run([sys.executable, '-B', str(ROOT/'figures'/script), str(inputs)], check=True)
        if not args.plots_only:
            shutil.copyfile(ROOT/'figures'/'fig1.tex', tmp/'fig1.tex')
            if shutil.which('tectonic'):
                flags = ['--only-cached'] if args.cached else []
                subprocess.run(['tectonic', *flags, 'fig1.tex'], cwd=tmp, check=True)
            elif shutil.which('pdflatex') and not args.cached:
                for _ in range(2):
                    subprocess.run(['pdflatex','-halt-on-error','fig1.tex'],cwd=tmp,check=True)
            else:
                raise SystemExit('Install Tectonic with TikZ or use --plots-only for Figs. 2–4.')
        out = ROOT/'build'
        out.mkdir(exist_ok=True)
        for i in range(2 if args.plots_only else 1,5):
            file = tmp/f'fig{i}.pdf'
            if not file.read_bytes().startswith(b'%PDF-'):
                raise ValueError(file.name)
            shutil.copyfile(file, out/file.name)
            print('Wrote', out/file.name)


if __name__=='__main__':
    main()
