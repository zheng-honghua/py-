"""Export contextual excerpts for the additional December 2026 salary review."""
import csv, sys, re, html
from pathlib import Path

# Exclude these multi-role posts in the release layer only. Retain original checks unchanged.
CONTEXT_HOLDS = {
    "50808083": "标注区间对应 CPA 产品岗，技术岗位的薪资归属无法确认",
    "50841946": "多岗位合发，年薪与两个小时费率并列，无法逐岗对应",
}

def review(batch):
    def rows(name):
        with (batch / name).open(encoding='utf-8-sig') as source:
            return list(csv.DictReader(source))
    raw = {r['post_id']:r for r in rows('raw_data.csv')}
    with (batch/'12月薪资语境.csv').open('w',encoding='utf-8-sig') as out:
        writer=csv.writer(out)
        writer.writerow(['post_id','post_url','collected_at_utc','salary_evidence','salary_mid_usd','context','复核说明'])
        for row in rows('clean_data.csv'):
            if row['thread_month']!='2026-12' or not row['salary_evidence']:
                continue
            item=raw[row['post_id']]
            text=' '.join(html.unescape(re.sub('<[^>]+>', ' ',item['html_body'])).split())
            start=text.find(row['salary_evidence'])
            excerpt=text[max(0,start-60):start+85] if start>=0 else text
            writer.writerow([item['post_id'],item['post_url'],item['collected_at_utc'],row['salary_evidence'],row['salary_mid_usd'],excerpt,CONTEXT_HOLDS.get(row['post_id'], '上限带加号，按风险标记复核' if row['post_id']=='50718246' else '片段含薪酬区间，仅作帖子级统计')])
            print(row['post_id'],excerpt[:150])

if __name__=='__main__':
    review(Path(sys.argv[1]))
