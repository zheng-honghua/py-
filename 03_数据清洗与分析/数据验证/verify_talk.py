"""Run from project root. Read-only technical talk demonstrations."""
from pathlib import Path
import csv, json
from playwright.sync_api import sync_playwright
import pypdf

root = Path(__file__).resolve().parents[2]
web = root/'05_HTML前端与联调'
batch = root / json.loads((web/'verified_batch.json').read_text())['batch']
data = json.loads((web/'data.js').read_text().split(' = ',1)[1].strip(';\n'))
with (batch/'可用记录.csv').open(encoding='utf-8-sig') as stream:
    rows = list(csv.DictReader(stream))
assert __debug__, 'Run without -O'
assert not any(r['record_id'] in ('HN:50808083','HN:50841946') for r in rows)
print('pypdf',pypdf.__version__, 'holds absent PASS')
for r in rows:
    if r['record_id']=='HN:44160563':
        print('sample',data['rows'][[x['record_id'] for x in rows if x['region']=='HN'].index(r['record_id'])])
reg = [r for r in rows if r['region']!='HN']
diff = 0
for r, item in zip(reg,data['regional_rows'], strict=True):
    for k in ('annual_low','annual_high'):
        if r[k] and r[k]!=item[k]:
            diff+=1
            assert float(r[k])==item[k]
assert diff
print('annual_low/high string vs number mismatches', diff,'after normalization 0')
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge')
    page=browser.new_page(viewport={'width':1280,'height':720},reduced_motion='reduce')
    page.goto((root/'index.html').as_uri())
    page.wait_for_selector('#trend-chart canvas')
    for slide,chart in [('hn-overview','skills'),('pay','scatter')]:
        page.click('[data-section="'+slide+'"]')
        page.wait_for_timeout(600)
        opt=page.evaluate("id=>echarts.getInstanceByDom(document.getElementById(id+'-chart')).getOption()",chart)
        if chart=='skills':
            a=opt['yAxis'][0]
            assert len(a['data'])==10 and a['axisLabel']['interval']==0 and not a['axisLabel']['hideOverlap']
            print('skills',len(a['data']),'interval=0 hideOverlap=false')
        else:
            assert all(d['start']==0 and d['end']==100 for d in opt['dataZoom']) and len(opt['dataZoom'])==2
            print('scatter full extent',len(opt['series'][0]['data']),'points')
    browser.close()
print('PASS')
