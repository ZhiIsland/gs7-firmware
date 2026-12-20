"""Check the pinned UI integration on a synthetic tree without redistributing vendor files."""
import pathlib, re, subprocess, sys, tempfile
from device_fixtures import payloads

root = pathlib.Path(__file__).resolve().parents[1]
center = root / 'center'
pin = subprocess.check_output(['git', 'rev-parse', 'HEAD:center'], cwd=root).strip()
assert pin == subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=center).strip()
with tempfile.TemporaryDirectory() as temp:
    www = pathlib.Path(temp)
    (www/'images').mkdir()
    menu = www/'require/modules/menuTree.js'
    menu.parent.mkdir(parents=True)
    menu.write_text('var menus=[{\nmenuName: "admin",\nindex: "menu_Setting"\n}];')
    (www/'Main_RouteStatus_Content.asp').write_text(
        '<form action="apply.cgi"><td><div class="formfonttitle">test</div></td></form>')
    subprocess.run(['python3', center/'src/integrate.py', www], check=True)
    html = (www/'GS7_Center.asp').read_text()
    assert menu.read_text().index('menu_GS7Center') < menu.read_text().index('menu_Setting')
    assert 'gs7_center.cgi' in html and 'apply.cgi' not in html
    for token in ("runDiagnostic(signal,idType='memcheck')", "runDiagnostic(signal,'uptime')",
                  "'start:'+idType", "'poll:'+idType+':'+id", "'cancel:'+idType+':'+id",
                  'memcheckAsync', 'uptimeAsync', 'diagnosticCancel',
                  'function trafficRates(', 'function mountSpeed(', 'speedStartGS',
                  '/images/New_ui/GT-bg_header_18.png', 'planResultGS', "postCenter('schedule:'"):
        assert token in html, token
    if (center/'src/preferences.h').exists():
        for token in ("'uptime-'+target+'.tar.gz'", "uptimeArchive(target)", "pluginPreferences",
                      "preferencesOpenGS", "postCenter('preferences:'+command"):
            assert token in html, token
        for header in ('preferences.h', 'boot_check.h'):
            assert '/src/' + header in (center/'src/native.sh').read_text()
        payloads(center, html)
    else:
        assert 'uptime-1.0.tar.gz' in html
    assert '/*SPEED*/' not in html and '/*TRAFFIC*/' not in html
    for header in ('traffic.h', 'schedule.h'):
        assert '/src/' + header in (center/'src/native.sh').read_text()
    assert '/src/async_memory.h' in (center/'src/native.sh').read_text()
    assert '/*SCRIPT*/' not in html and '/*CHART*/' not in html
    assert '/*BUNDLE*/' not in html and '/*SPACE*/' not in html
    assert 'function decodeDeviceBundle(' in html and 'function drawSpaceBudget(' in html
    assert 'function decodeDeviceArchive(' in html and 'function decodePanelArchive(' in html
    assert 'memcheck-1.0.tar.gz' in html and 'memcheck-1.1.tar.gz' in html
    assert '/tmp/root/usr/sbin/gs7-ddns-install' in (root/'build.sh').read_text()
    assert '/tmp/root/usr/sbin/gs7-smart-service' in (root/'build.sh').read_text()
    assert 'filterOpenGS' in html and 'filterRulesGS' in html and '/*FILTER*/' not in html
    assert html.count('class="marketGridGS"') == 2 and 'marketIconGS' in html
    assert 'id="installGS"' not in html and 'marketGridGS article:hover' not in html
    assert 'compatibility.json' in html and 'beforeDownload' in html and 'expireOffers' in html
    assert 'ddnsUpgradeGS' in html and 'ddnsRollbackGS' in html and 'ddns:begin-upgrade' in html
    assert 'smartTrialGS' in html and 'sdns:poll ' in html and '/*SMART*/' not in html
    assert '/tmp/root/usr/sbin/gs7-smart-install' in (root/'build.sh').read_text()
    assert '/tmp/root/usr/sbin/gs7-volume' in (root/'build.sh').read_text()
    for command in ('begin','download','chunk ','abort ','commit ','poll ','remove'):
        assert 'ddns:'+command in html
    for operation in ('ddns-export','ddns-check','ddns-start','ddns-restore','ddns-remove'):
        assert operation in html and operation in (center/'src/volume_web.h').read_text()
    assert 'volumeDdns' in html
    assert len(list((www/'images/gs7-center').glob('*.png'))) == 6
    js = html.split('<script>')[-1].split('</script>')[0]
    subprocess.run(['node','--check'], input=js.encode(),check=True)


# Keep the offline worksheet aligned with the exact acceptance plan under test.
sys.path.insert(0, str(root / 'tools'))
from acceptance import ORDER
plan = (center / 'handbook/planning/pending-manual-tests.md').read_text()
assert tuple(re.findall(r'^\| (M[0-9]{2}) ·', plan, re.M)) == ORDER
print('PASS pinned center, synthetic firmware page and acceptance order')
