"""Check the CI progress wrapper against a temporary build with synthetic data."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

tools = Path(__file__).resolve().parents[1] / 'tools'
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    (root / 'baseline').mkdir()
    script = root / 'baseline/runner.sh'
    for status in (0, 17):
        script.write_text(f'echo PRIVATE_OUT; echo PRIVATE_ERR >&2; sleep 0.25; exit {status}\n')
        result = subprocess.run(
            [sys.executable, '-B', '-c', "from baseline_progress import build, Path; "
             "raise SystemExit(build(Path('build.log'), 0.05))"],
            env={**os.environ, 'PYTHONPATH': str(tools)}, cwd=root,
            capture_output=True, text=True, timeout=5)
        assert result.returncode == status, result
        assert 'Baseline running' in result.stdout and 'MiB' in result.stdout
        assert 'PRIVATE' not in result.stdout + result.stderr
        assert (root / 'build.log').read_text() == 'PRIVATE_OUT\nPRIVATE_ERR\n'
print('PASS progress, private logs and build exit status')
