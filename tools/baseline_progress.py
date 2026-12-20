"""Run the CI-only baseline script, reporting counts without printing vendor logs."""
from pathlib import Path
import shutil
import subprocess
import sys
import time


def build(log, interval=60):
    started = time.monotonic()
    with log.open('wb') as output:
        with subprocess.Popen(['bash', 'baseline/runner.sh'], stdout=output,
                              stderr=subprocess.STDOUT) as proc:
            previous = 0
            while True:
                try:
                    return proc.wait(timeout=interval)
                except subprocess.TimeoutExpired:
                    size = log.stat().st_size
                    free = shutil.disk_usage('/var/lib').free // (1024 ** 2)
                    elapsed = int(time.monotonic() - started)
                    print(f'Baseline running {elapsed}s | log {size} bytes '
                          f'({size - previous:+d}) | free {free} MiB', flush=True)
                    previous = size


if __name__ == '__main__':
    sys.exit(build(Path(sys.argv[1])))
