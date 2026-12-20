"""Run fixed jq smoke tests against trusted local GS7 ARM64 build volumes."""
import argparse
import re
import subprocess
import uuid

TARGET = 'src/asuswrt/release/src-mtk-7988_7990/router/aarch64-musl/target'
CASES = [
    ('.items | map(select(.enabled)) | map(.id) | sort',
     '{"items":[{"id":4,"enabled":true},{"id":1,"enabled":true},{"id":8}]}', '[1,4]\n', 0),
    ('[.[] | .name | select(test("^路由"))]', '[{"name":"路由器"},{"name":"其他"}]', '["路由器"]\n', 0),
    ('[.[] | (.n // 0)] | add', '[{"n":1.25},{},{"n":2.5}]', '3.75\n', 0),
    ('.enabled', '{"enabled":false}', 'false\n', 1),
    ('.', '{"incomplete":', '', 5),
]


def check(volume):
    if not re.fullmatch(r'gs7-58624-[a-z0-9-]+', volume):
        raise ValueError('expected a local GS7 build volume')
    subprocess.run(['docker', 'volume', 'inspect', volume], check=True, stdout=subprocess.DEVNULL)
    name = 'gs7-jq-' + uuid.uuid4().hex
    script = '''
set -eu
for filter do
    IFS= read -r data
    rc=0
    printf '%s\\n' "$data" | /target/lib/ld-musl-aarch64.so.1 --library-path /target/lib:/target/usr/lib /target/usr/bin/jq -ce "$filter" || rc=$?
    printf 'exit=%s\\n' "$rc"
done
'''
    cmd = ['docker', 'run', '--rm', '-i', '--name', name, '--pull=never',
           '--platform=linux/arm64', '--network=none', '--read-only', '--user=65534:65534',
           '--cap-drop=ALL', '--security-opt=no-new-privileges', '--memory=64m', '--pids-limit=12',
           '--mount', f'type=volume,src={volume},dst=/target,volume-subpath={TARGET},readonly',
           'alpine:3.22', 'sh', '-c', script, 'test', *(case[0] for case in CASES)]
    try:
        result = subprocess.run(cmd, input=''.join(data+'\n' for _, data, _, _ in CASES).encode(),
                                capture_output=True, timeout=20)
    except subprocess.TimeoutExpired:
        subprocess.run(['docker', 'rm', '-f', name], timeout=10, stdout=subprocess.DEVNULL)
        raise
    expected = ''.join(f'{output}exit={rc}\n' for _, _, output, rc in CASES).encode()
    if result.returncode or result.stdout != expected:
        raise RuntimeError('Unexpected jq output or exit codes. Check build volume and ARM64 image.')
    return result.stdout


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('first')
    parser.add_argument('second')
    args = parser.parse_args()
    if args.first == args.second:
        parser.error('expected two different volumes')
    if check(args.first) != check(args.second):
        raise SystemExit('jq outputs differ')
    print(f'PASS {len(CASES)} fixed jq cases per ARM64 volume, stdout and exit codes')
