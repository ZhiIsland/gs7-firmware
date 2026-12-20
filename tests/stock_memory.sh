#!/usr/bin/env bash
# Offline test. Only use a trusted local build tree, never a user-supplied image.
set -euo pipefail
cd "$(dirname "$0")/.."
volume=${GS7_VOLUME:-gs7-58624-validation}
[[ "$volume" =~ ^gs7-[a-z0-9-]+$ ]]
docker volume inspect "$volume" >/dev/null
[[ -z $(git -C center status --porcelain) ]]
[[ $(git rev-parse HEAD:center) == $(git -C center rev-parse HEAD) ]]
(cd center && bash tests/arm.sh)
base=src/asuswrt/release/src-mtk-7988_7990/router/aarch64-musl/target
opts=()
for dir in bin usr/bin lib usr/lib; do
  opts+=(--mount "type=volume,src=$volume,dst=/$dir,volume-subpath=$base/$dir,readonly")
done
# Only the two identity capabilities are granted, to exercise root -> nobody.
cid=$(docker run --init --rm -d --pull=never --platform linux/arm64 --network none --read-only \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=4m --cap-drop ALL --cap-add SETUID --cap-add SETGID \
    --security-opt=no-new-privileges --pids-limit=24 --memory=64m "${opts[@]}" \
    -v "$PWD/center/out/test-api-arm64:/api:ro" -w /tmp --entrypoint /bin/sleep alpine:3.22 60)
trap 'docker stop --time 1 "$cid" >/dev/null' EXIT
python3 - "$cid" <<'PY'
import json
from pathlib import Path
import subprocess
import sys
import time


def request(body):
    response = json.loads(subprocess.check_output(
        ['docker', 'exec', sys.argv[1], '/api', body], timeout=5))
    assert response['ok'], body.splitlines()[0]
    return response


for action, name, version in [('install', 'memcheck.sh', '1.0'),
                              ('upgrade', 'memcheck-1.1.sh', '1.1')]:
    source = (Path('center/docs/plugins') / name).read_text()
    assert request(action + ':memcheck\n' + source)['memcheckVersion'] == version
    job = request('start:memcheck')
    assert job['jobState'] == 'running'
    for _ in range(30):
        time.sleep(0.1)
        poll = request('poll:memcheck:' + job['jobId'])
        assert poll['jobId'] == job['jobId']
        if poll['jobState'] != 'running':
            break
    assert poll['jobState'] == 'done' and poll['memory'][0] > 0
    assert request('run:memcheck')['memory'][0] == poll['memory'][0]
    print('PASS stock BusyBox sync and asynchronous diagnostic', version)
assert request('remove:memcheck')['memcheck'] == 'absent'
PY
