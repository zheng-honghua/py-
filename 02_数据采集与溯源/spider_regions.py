"""Collect and cross-check regional tech listings from five public publishers."""
from argparse import ArgumentParser
from collections import Counter
from difflib import SequenceMatcher
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import re
import shutil
import sys
from time import sleep
import unicodedata
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
import requests

AUDIT = Path(__file__).resolve().parents[1] / "03_数据清洗与分析" / "数据验证"
sys.path.insert(0, str(AUDIT))
from capture_ocr import MODEL_URL, tessdata, recognize_batch, salary_match, BATCH_SIZE
from verify_sources import digest, read_csv, result_directory, utc_now, write_csv, write_json
from trace_capture import spreadsheet_text

SITES = {
    "JP": ("Japan Dev", "https://japan-dev.com/jobs", "eng"),
    "EU": ("Arbeitnow", "https://www.arbeitnow.com/api/job-board-api", "deu+eng"),
    "KR": ("Coupang Careers", "https://api.greenhouse.io/v1/boards/coupang/jobs", "kor+eng"),
    "CN": ("V2EX 酷工作", "https://www.v2ex.com/go/jobs", "chi_sim+eng"),
    "CA": ("Canada Job Bank", "https://www.jobbank.gc.ca/jobsearch/jobsearch?searchstring=software+developer", "eng"),
}
API = {"EU", "KR"}
TECH = re.compile(r"\b(?:software|backend|frontend|full[ -]?stack|sre|developer|devops|mlops|machine learning|data (?:engineer|scientist|analyst)|security engineer|cloud engineer|softwareentwicklung|entwickler)[\w]*\b|工程师|后端|前端|开发|研发|算法|大数据|大模型|개발|엔지니어", re.I)
PLACES = {
    "JP": re.compile(r"\b(?:Tokyo|Osaka|Kyoto|Fukuoka|Nagoya|Yokohama|Sapporo|Kobe|Japan)\b", re.I),
    "CN": re.compile(r"北京|上海|杭州|深圳|广州|成都|南京|武汉|苏州|西安|宝鸡|天津|合肥|厦门|重庆|长沙|郑州|青岛|福州|珠海"),
    "EU": re.compile(r"\b(?:Germany|Deutschland|Berlin|Munich|München|Hamburg|Frankfurt|Stuttgart|Düsseldorf|Dusseldorf|Cologne|Köln|Paris|France|Amsterdam|Netherlands|Vienna|Austria|Brussels|Belgium|Zurich|Switzerland|Madrid|Spain|Stockholm|Sweden|Copenhagen|Denmark|Warsaw|Poland|Prague|Czechia|Lisbon|Portugal|London|United Kingdom|Dublin|Ireland|Milan|Italy)\b", re.I),
    "KR": re.compile(r"South Korea|Republic of Korea|서울|대한민국", re.I),
    "CA": re.compile(r"\((?:AB|BC|MB|NB|NL|NS|NT|NU|ON|PE|QC|SK|YT)\)"),
}
MODELS = {
    "deu": "19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d",
    "kor": "6b85e11d9bbf07863b97b3523b1b112844c43e713df8b66418a081fd1060b3b2",
    "chi_sim": "a5fcb6f0db1e1d6d8522f39db4e848f05984669172e584e8d76b6b3141e1f730",
}
FIELDS = ["region","publisher","source_list_url","job_url","source_locator","source_file",
          "source_sha256","captured_at_utc","title","employer","location_evidence","date_evidence","pay_evidence"]
CLEAN = ["category","currency","annual_low","annual_high","annual_mid"]
TRACE = ["source_title","ocr_title","ocr_score","ocr_confidence","ocr_image","ocr_box","ocr_image_sha256",
         "ocr_pay","ocr_pay_image","ocr_pay_box","ocr_pay_sha256","ocr_pay_status",
         "regex_status","ocr_status","joint_status","clean_status","reason"]


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", str(text or "")).split())


def select(node, key):
    item = node.select_one(key)
    return norm(item.get_text(" ", strip=True)) if item else ""


def fetch(region, url, robots, output):
    origin = f"https://{urlsplit(url).netloc}"
    if origin not in robots:
        response = requests.get(origin + "/robots.txt", timeout=18, allow_redirects=False)
        (output/"sources"/f"{region}-robots.txt").write_bytes(response.content)
        if response.status_code not in {200, 404}:
            raise ValueError(f"robots.txt returned HTTP {response.status_code}")
        policy = RobotFileParser()
        policy.parse(response.text.lstrip("\ufeff").splitlines() if response.ok else [])
        robots[origin] = policy
    policy = robots[origin]
    if not policy.can_fetch("*", url):
        raise ValueError("robots.txt disallows the listing")
    sleep(max(2, policy.crawl_delay("*") or 0))
    response = requests.get(url, timeout=24, allow_redirects=False)
    filename = f"sources/{region}-{len(list((output/'sources').glob(region+'-page-*')))+1:02d}"
    # Keep a consistent marker for numbering HTML and JSON files.
    filename = filename.replace(region+"-", region+"-page-") + (".json" if region in API else ".html")
    (output/filename).write_bytes(response.content)
    event = {"region":region,"url":url,"http_status":response.status_code,"file":filename,
             "sha256":digest(response.content),"captured_at_utc":utc_now()}
    return response, event


def candidates(region, body, url):
    if region in API:
        data = json.loads(body)["jobs" if region == "KR" else "data"]
        for item in data:
            location = item["location"]["name"] if region == "KR" else item["location"]
            yield (item["absolute_url"] if region == "KR" else item["url"],
                   str(item["id"] if region == "KR" else item["slug"]), item["title"],
                   item.get("company_name",""), location,
                   item.get("first_published","") if region == "KR" else
                   datetime.fromtimestamp(item["created_at"],timezone.utc).isoformat(), "")
        return
    doc = BeautifulSoup(body, "html.parser")
    selectors = {"JP":"a.job-item__title", "CN":"a.topic-link", "CA":"a.resultJobItem"}
    for anchor in doc.select(selectors[region]):
        href = anchor.get("href","")
        if not href:
            continue
        target = urljoin(url, href)
        if region == "CA":
            title = select(anchor, ".noctitle")
            employer = select(anchor, ".business")
            location = select(anchor, ".location").removeprefix("Location ")
            date = select(anchor, ".date")
            pay = select(anchor, ".salary").removeprefix("Salary ")
            target = target.split(";",1)[0].split("?",1)[0]
        elif region == "CN":
            title = norm(anchor.get_text(" ",strip=True))
            employer, date, pay = "", "", ""
            location = "、".join(dict.fromkeys(PLACES[region].findall(title)))
            target = target.split("#",1)[0]
            quote = re.search(r"\d+(?:\.\d+)?\s*[-~–至]\s*\d+(?:\.\d+)?\s*[W万]/年|\d+(?:\.\d+)?\s*元/(?:天|月|年)",title,re.I)
            if quote:
                pay = quote[0]
        else:
            card = anchor.find_parent(class_="job-item")
            if card is None:
                continue
            text = norm(card.get_text(" ",strip=True))
            title = norm(anchor.get_text(" ",strip=True))
            employer = select(card, ".job-item__contract-type").split("・")[0]
            location_text = " ".join(norm(tag.get_text(" ",strip=True)) for tag in card.select(".job__tag-desc"))
            match = PLACES[region].search(location_text)
            location, date = match[0] if match else "", ""
            quote = re.search(r"¥\s*[\d.]+M\s*[~–-]\s*¥?\s*[\d.]+M",text,re.I)
            pay = quote[0] if quote else ""
        yield target, href, title, employer, location, date, pay


def classify(title):
    if re.search(r"\b(ai|ml|machine learning|llm|mlops)\b|大模型|算法", title, re.I):
        return "AI / ML"
    if re.search(r"\bdata\b|大数据|数据|데이터", title,re.I):
        return "数据"
    return "软件与技术工程"


def pay_range(region, evidence):
    if not evidence:
        return "", "", "", ""
    patterns = {
        "JP": (r"¥\s*([\d.]+)M\s*[~–-]\s*¥?\s*([\d.]+)M", "JPY", 10**6),
        "CA": (r"^\$([\d,.]+)\s+to\s+\$([\d,.]+)\s+annually\b", "CAD", 1),
        "CN": (r"(\d+(?:\.\d+)?)\s*[-~–至]\s*(\d+(?:\.\d+)?)\s*[W万]/年", "CNY", 10**4),
    }
    if region not in patterns:
        return "", "", "", ""
    pattern,currency,scale=patterns[region]
    match=re.search(pattern,evidence,re.I)
    if match:
        low,high=(float(v.replace(",",""))*scale for v in match.groups())
        if 0 < low <= high:
            return currency,low,high,(low+high)/2
    return "", "", "", ""


def language_data():
    directory=tessdata()
    for lang, expected in MODELS.items():
        model=directory/f"{lang}.traineddata"
        if not model.is_file() or digest(model.read_bytes())!=expected:
            response=requests.get(MODEL_URL.replace("eng.traineddata",model.name),timeout=45)
            response.raise_for_status()
            if digest(response.content)!=expected:
                raise ValueError(f"OCR model hash differs: {lang}")
            model.write_bytes(response.content)
    return directory


def compact(s):
    return "".join(c for c in norm(s).casefold() if c.isalnum())


def ocr_check(output, raw):
    from contextlib import closing
    from playwright.sync_api import Error, sync_playwright
    from tesserocr import PSM, PyTessBaseAPI
    results={}
    model_dir=language_data()
    with sync_playwright() as runtime:
        try:
            browser=runtime.chromium.launch(channel="msedge",headless=True)
        except Error:
            browser=runtime.chromium.launch(headless=True)
        with closing(browser):
            page=browser.new_page(viewport={"width":1204,"height":900},offline=True)
            for region in SITES:
                group=[r for r in raw if r["region"]==region]
                if not group:
                    continue
                directory=output/"screenshots"/region
                directory.mkdir(parents=True)
                with PyTessBaseAPI(path=str(model_dir),lang=SITES[region][2],psm=PSM.SINGLE_BLOCK) as engine:
                    for source in dict.fromkeys(r["source_file"] for r in group):
                        subset=[r for r in group if r["source_file"]==source]
                        body=(output/source).read_bytes()
                        independent={item[1]:item for item in candidates(region,body,subset[0]["source_list_url"])}
                        if region in API:
                            display="<pre>"+escape(body.decode("utf-8")[:12000])+"</pre>"
                        else:
                            display=body.decode("utf-8",errors="replace")
                        page.set_content('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'+display,wait_until="domcontentloaded")
                        prefix=Path(source).stem
                        page.screenshot(path=str(directory/f"{prefix}-page.jpg"),type="jpeg",quality=68)
                        entries=[]
                        for row in subset:
                            item=independent.get(row["source_locator"])
                            if item:
                                entries.append({"post_id":row["job_url"],"kind":"title","source_excerpt":norm(item[2])})
                                if pay_range(region,norm(item[-1]))[0]:
                                    entries.append({"post_id":row["job_url"],"kind":"pay","source_excerpt":norm(item[-1])})
                        for i in range(0,len(entries),BATCH_SIZE):
                            batch=entries[i:i+BATCH_SIZE]
                            recognize_batch(page,engine,batch,directory/f"{prefix}-{i//BATCH_SIZE+1}.jpg",output)
                            results.update({(r["post_id"],r["kind"]):r for r in batch})
    return results


def safe_rows(path, rows, fields):
    write_csv(path,[{k:spreadsheet_text(v) for k,v in row.items()} for row in rows],fields)


def collect(out, pages):
    events,robots=[],{}
    for region,(publisher,url,_) in SITES.items():
        urls=[url+("?p="+str(p) if p>1 else "") for p in range(1,pages+1)] if region=="CN" else [url]
        for target in urls:
            try:
                response,event=fetch(region,target,robots,out)
                events.append(event)
                if response.status_code!=200:
                    break
            except (ValueError,KeyError,requests.RequestException) as exc:
                events.append({"region":region,"url":target,"error":str(exc)})
                break
    return events


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--cn-pages",type=int,default=4,choices=range(1,11))
    parser.add_argument("--replay",type=Path,help="verify existing archived responses in a new batch")
    parser.add_argument("--archive",type=Path)
    args=parser.parse_args()
    out=result_directory("regional-capture",args.archive)
    if args.replay:
        shutil.copytree(args.replay/"sources",out/"sources")
        events=json.loads((args.replay/"capture_manifest.json").read_text(encoding="utf-8"))
    else:
        (out/"sources").mkdir()
        events=collect(out,args.cn_pages)
    write_json(out/"capture_manifest.json",events)
    raw,seen,source_records=[],set(),{}
    rejected = Counter()
    for event in events:
        if event.get("http_status")!=200:
            continue
        region,url=event["region"],event["url"]
        body=(out/event["file"]).read_bytes()
        if digest(body)!=event["sha256"]:
            raise ValueError(f"Archived response checksum differs: {event['file']}")
        for link,locator,title,employer,location,date,pay in candidates(region,body,url):
            vals=[norm(x) for x in (title,employer,location,date,pay)]
            if not TECH.search(vals[0]) or not PLACES[region].search(vals[2]) or link in seen:
                rejected[region] += 1
                continue
            if region=="CN" and re.search(r"待业|求职|找工作|求内推", vals[0]):
                rejected[region] += 1
                continue
            if urlsplit(link).scheme!="https":
                continue
            seen.add(link)
            raw.append(dict(zip(FIELDS,[region,SITES[region][0],url,link,locator,event["file"],
                event["sha256"],event["captured_at_utc"],*vals],strict=True)))
        source_records[event["file"]]={item[1]:[norm(x) for x in item[2:]]
                                       for item in candidates(region,body,url)}
    safe_rows(out/"raw_data.csv",raw,FIELDS)
    clean=[]
    for row in raw:
        fields=dict(zip(CLEAN,[classify(row["title"]),*pay_range(row["region"],row["pay_evidence"])],strict=True))
        clean.append({**row,**fields})
    safe_rows(out/"clean_data.csv",clean,[*FIELDS,*CLEAN])
    _, stored_clean=read_csv(out/"clean_data.csv")
    print(out,dict(Counter(r["region"] for r in raw)),flush=True)
    ocr_error=None
    try:
        optical=ocr_check(out,raw)
    except Exception as exc:
        ocr_error=str(exc)
        optical={}
    ledger=[]
    for row,saved in zip(clean,stored_clean,strict=True):
        o=optical.get((row["job_url"],"title"),{})
        pay=optical.get((row["job_url"],"pay"),{})
        original=source_records[row["source_file"]].get(row["source_locator"],["","","","",""])
        source=original[0]
        # Match exact Unicode word sequence with boundaries, independent of OCR.
        words=re.findall(r"\w+",row["title"].casefold())
        pattern=r"(?<!\w)"+r"\W*".join(map(re.escape,words))+r"(?!\w)"
        r_ok=bool(words and re.fullmatch(pattern,source.casefold().strip(" -/|【】[]()!?.,:")))
        # Source bytes and ID are separately retained; exact title equality covers punctuated edges.
        r_ok=r_ok or bool(source and source==row["title"] and words and re.search(pattern,source.casefold()))
        ocr=o.get("ocr_text","")
        score=SequenceMatcher(None,compact(row["title"]),compact(ocr),autojunk=False).ratio() if ocr else 0
        pay_ok=not row["currency"] or salary_match(row["pay_evidence"],pay.get("ocr_text",""))
        o_ok=score>=.85 and pay_ok
        amounts=[row[k] for k in CLEAN[2:]]
        c_ok=(all(saved[key]==str(spreadsheet_text(row[key])) for key in (*FIELDS,*CLEAN))
              and original==[row[key] for key in ("title","employer","location_evidence","date_evidence","pay_evidence")]
              and bool(PLACES[row["region"]].search(row["location_evidence"]))
              and (not any(amounts) or (0<amounts[0]<=amounts[1] and (amounts[0]+amounts[1])/2==amounts[2])))
        ledger.append({**row,"source_title":source,"ocr_title":ocr,"ocr_score":round(score,4),
            "ocr_confidence":o.get("confidence",""),"ocr_image":o.get("screenshot",""),
            "ocr_box":o.get("box",""),"ocr_image_sha256":o.get("screenshot_sha256",""),
            "ocr_pay":pay.get("ocr_text",""),"ocr_pay_image":pay.get("screenshot",""),
            "ocr_pay_box":pay.get("box",""),"ocr_pay_sha256":pay.get("screenshot_sha256",""),
            "ocr_pay_status":("PASS" if pay_ok else "REVIEW") if row["currency"] else "",
            "regex_status":"PASS" if r_ok else "REVIEW","ocr_status":"PASS" if o_ok else "REVIEW",
            "joint_status":"PASS" if r_ok and o_ok else "REVIEW","clean_status":"PASS" if c_ok else "REVIEW",
            "reason":"、".join(label for ok,label in ((r_ok,"来源标题"),(score>=.85,"OCR 标题"),
                (pay_ok,"OCR 薪资"),(c_ok,"清洗字段")) if not ok)})
    safe_rows(out/"逐条核验.csv",ledger,[*FIELDS,*CLEAN,*TRACE])
    write_json(out/"ocr_regions.json",list(optical.values()))
    summary={region:{"rows":sum(r["region"]==region for r in ledger),
                    "annual_salary_rows":sum(r["region"]==region and bool(r["currency"]) for r in ledger),
                    **{key:dict(Counter(r[key] for r in ledger if r["region"]==region))
                       for key in ("regex_status","ocr_status","joint_status","clean_status")}}
             for region in SITES}
    write_json(out/"test_summary.json",{"regions":summary,"excluded_records_by_region":dict(rejected),
               "ocr_error":ocr_error,"verified_at_utc":utc_now(),
               "ocr_model_hashes":MODELS,"raw_csv_sha256":digest((out/"raw_data.csv").read_bytes()),
               "clean_csv_sha256":digest((out/"clean_data.csv").read_bytes())})
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    return int(any(not item["rows"] or item["joint_status"].get("REVIEW") for item in summary.values()))


if __name__=="__main__":
    raise SystemExit(main())
