"""第六周离线复算。将标准输出保存至批次的独立时间目录。"""
import csv,json,hashlib,sys,statistics,collections
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'03_数据清洗与分析'))
import clean
from pyecharts import options as opts
from pyecharts.charts import Pie
if not __debug__: raise RuntimeError("请勿禁用断言")
batch=root/json.loads((root/'05_HTML前端与联调/verified_batch.json').read_text())['batch']
archive=max(a.parent for a in (batch/'随件证据审计').glob('*/审计汇总.json') if json.loads(a.read_text())['status']=='PASS')
summary=json.loads((batch/'可用记录核验汇总.json').read_text())
assert summary['status']=='PASS' and summary['records_sha256']==hashlib.sha256((batch/'可用记录.csv').read_bytes()).hexdigest()
files=json.loads((archive/'档案文件SHA256.json').read_text())
for name,m in files.items():
 assert hashlib.sha256((batch/name).read_bytes()).hexdigest()==m['sha256'],name
print('证据哈希通过',len(files))
with (batch/'可用记录.csv').open(encoding='utf-8-sig') as f: rows=list(csv.DictReader(f))
assert len(set(r['record_id'] for r in rows))==len(rows)==summary['usable_total']
for r in rows:
 if r['annual_mid']: assert abs((float(r['annual_low'])+float(r['annual_high']))/2-float(r['annual_mid']))<.01
hn=[r for r in rows if r['region']=='HN']
pay=[float(r['annual_mid']) for r in hn if r['annual_mid']]
print('全部、HN、披露年薪、其中披露经验、中位数',len(rows),len(hn),len(pay),sum(bool(r['annual_mid'] and r['experience_min_years']) for r in hn),statistics.median(pay))
for key in ['thread_month','work_mode','category']:print(key,collections.Counter(r[key] for r in hn))
print('技能',collections.Counter(s for r in hn for s in set(r['skills'].split(';')) if s).most_common(10))
print('分箱',collections.Counter(max(0,min(6,int(x//50000)-1)) for x in pay))
for r in hn:
 if r['record_id']=='HN:44160563': print('样例',r['pay_evidence'],r['annual_mid'],r['ocr_image'],r['ocr_box'])
for trial in [lambda:Pie().add('办公方式',[]),lambda:opts.TooltipOpts(confine=True)]:
 try:trial()
 except (TypeError,IndexError) as e: print(type(e).__name__,str(e))
 else:raise AssertionError('未复现旧版错误')
assert opts.TooltipOpts(is_confine=True).opts['confine']
print('is_confine 通过')
for s in ['USD annual salary $180,000--$250,000','USD salary $150k–$200k']:
 print(s,clean.salary(s))
assert clean.salary('USD annual salary $180,000--$250,000')[:2]==(180000,250000)
assert clean.salary('USD salary $150k–$200k')[:2]==(150000,200000)
print('PASS')
