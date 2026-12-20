"""Compare published fields with the local dashboard payload without recrawling."""
from pathlib import Path
import csv, json, hashlib, collections

ROOT = Path(__file__).resolve().parents[2]
web = ROOT / '05_HTML前端与联调'
d=json.loads((web/'data.js').read_text().split(' = ',1)[1].strip(';\n'))
batch=ROOT / Path(json.loads((web/'verified_batch.json').read_text())['batch'])
f=batch/'可用记录.csv'
assert hashlib.sha256(f.read_bytes()).hexdigest()==d['summary']['records_sha256']
r=list(csv.DictReader(f.open(encoding='utf-8-sig')))
assert collections.Counter(x['region'] for x in r)==d['summary']['usable_by_region']
assert [[d['months'].index(x['thread_month']),d['categories'].index(x['category']),d['modes'].index(x['work_mode']),float(x['annual_mid'])/1000 if x['annual_mid'] else None,int(float(x['experience_min_years'])) if x['experience_min_years'] else None,x['skills'].split(';') if x['skills'] else []] for x in r if x['region']=='HN']==d['rows']
assert [{k:float(x[k]) if k in ("annual_low","annual_high") and x[k] else x[k] for k in d['regional_rows'][0]} for x in r if x['region']!='HN']==d['regional_rows']
if not __debug__:
    raise RuntimeError('Run without -O to enable checks')
print(json.dumps(dict(status='PASS',records=len(r),hn=len(d['rows']),regional=len(d['regional_rows']),
    pay=sum(x[3] is not None for x in d['rows']),pairs=sum(None not in x[3:5] for x in d['rows']),
    csv_sha256=d['summary']['records_sha256'],data_js_sha256=hashlib.sha256((web/'data.js').read_bytes()).hexdigest()),indent=2))
