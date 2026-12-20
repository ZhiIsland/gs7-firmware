"""Check single/batch orchestration, never invoke Docker or load a vendor file."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
STUB = r'''#!/usr/bin/env bash
set -eu
if [[ $1 == volume || $1 == image ]]; then exit 0; fi
[[ $1 == run ]]
args="$*"
for arg in "$@"; do
 case "$arg" in
  *:/build) stage=${arg%:/build} ;;
  GS7_UU=*) feature=${arg#*=} ;;
  PROFILE=*) layout=${arg#*=} ;;
 esac
done
case "$args" in
 *"image/GS7.trx"*) echo verify >>events ;;
 *"/src/native.sh"*)
    echo compile >>events
    for f in httpd gs7-volume gs7-ddns-install gs7-smart-install gs7-smart-service; do echo helper >"$stage/$f"; done ;;
 *"/uu_off.py native"*)
    echo optout >>events
    touch "$stage/off-rc" "$stage/off-ntp" ;;
 *"/src/integrate.py"*)
    [[ -s $stage/httpd && -s $stage/gs7-volume && -s $stage/gs7-ddns-install && -s $stage/gs7-smart-install && -s $stage/gs7-smart-service ]]
    if [[ $feature == off ]]; then test -f "$stage/off-rc"; else test ! -f "$stage/off-rc"; fi
    echo "$layout-$feature" >>events
    if [[ $layout-$feature == ${FAIL_VARIANT:-} ]]; then exit 55; fi
    echo "$layout-$feature" >"$stage/GS7_Center.asp"
    touch "$stage/menuTree.js" "$stage/index_style.css" ;;
 *"mkimage -f"*) cp "$stage/GS7_Center.asp" "$stage/center.trx" ;;
 *"/src/compare.py"*) test -s "$stage/center.trx"; echo check >>events ;;
 *) exit 91 ;;
esac
'''


def check(folder, expected, failure=False, **args):
    folder.mkdir()
    shutil.copy(ROOT / 'build.sh', folder)
    (folder / 'tools').mkdir()
    (folder / 'tools/uu_off.py').touch()
    (folder / 'center').symlink_to(ROOT / 'center')
    (folder / 'docker').write_text(STUB)
    (folder / 'docker').chmod(0o700)
    # Reuse the read-only index and revision. The build has a disposable cwd.
    (folder / '.git').symlink_to(ROOT / '.git')
    env = {k:v for k,v in os.environ.items() if not k.startswith('GS7_') and k!='FAIL_VARIANT'}
    env.update(args, PATH=str(folder)+os.pathsep+env['PATH'])
    result = subprocess.run(['bash','build.sh'],cwd=folder,env=env,text=True,
                            capture_output=True,timeout=15)
    assert (result.returncode!=0)==failure, (result.stdout,result.stderr)
    if not expected:
        assert not (folder / 'events').exists()
        return
    events = (folder / 'events').read_text().splitlines()
    assert events.count('compile')==events.count('verify')==1, events
    assert events.count('optout')==int(any(k.endswith('-off') for k in expected))
    assert all(events.count(k)==1 for k in expected)
    if failure:
        assert 'Batch verified' not in result.stdout
        expected = expected-{args['FAIL_VARIANT']}
    assert events.count('check')==len(expected), events
    images = list((folder/'out').rglob('*.trx'))
    assert len(images)==len(expected)
    assert {f.read_text().strip() for f in images}==expected
    assert not list((folder/'out').rglob('stage.*'))
    for f in images:
        layout,feature = f.read_text().strip().split('-')
        record = (f.parent/'build-record.txt').read_text().splitlines()
        assert 'profile='+layout in record and 'uu='+feature in record


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        four = {l+'-'+u for l in ('standard','compact') for u in ('stock','off')}
        check(base/'single', {'standard-stock'})
        check(base/'single-off', {'compact-off'}, GS7_UU='off', GS7_PROFILE='compact')
        check(base/'pair', {'standard-stock','compact-stock'}, GS7_BATCH='layouts')
        check(base/'four', four, GS7_BATCH='all')
        check(base/'fault', four, True, GS7_BATCH='all', FAIL_VARIANT='compact-stock')
        check(base/'conflict', set(), True, GS7_BATCH='all', GS7_UU='stock')
        check(base/'invalid', set(), True, GS7_BATCH='unrecognized')
    print('PASS synthetic build dispatch, native reuse, strict variant outputs, partial failure and cleanup')
