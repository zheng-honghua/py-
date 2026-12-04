"""Check every analyzed row and independently recalculate the published metrics."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from datetime import datetime
from io import BytesIO, StringIO
import json
from math import isclose
from pathlib import Path
import re
from statistics import correlation, fmean, median, stdev
import sys
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from verify_sources import (
    DEFAULT_RAW, HN, ROOT, THREADS, digest, read_csv, result_directory,
    utc_now, visible_text, write_csv, write_json,
)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import clean as pipeline

DATA = HERE.parent
MEMBER_ONE = ROOT / "01_项目统筹与答辩"
WEB = ROOT / "05_HTML前端与联调"
FIELDS = ["post_id", "post_url", "thread_month", "posted_at_utc", "category", "category_evidence",
          "work_mode", "salary_low_usd", "salary_high_usd", "salary_mid_usd", "salary_evidence",
          "experience_min_years", "skills", "unique_tokens"]
MODES = {"远程", "混合", "现场", "多种方式", "未明确"}
CATEGORIES = {"AI / ML", "数据工程", "平台与安全", "前端与全栈", "后端与通用软件", "其他技术岗位"}
SLIDE_TAG = "{http://schemas.openxmlformats.org/drawingml/2006/main}t"
CHART_TAG = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
SHEET_TAG = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
MODE_EVIDENCE = {
    "混合": r"\bhybrid\b", "现场": r"\b(?:on[- ]?site|in[- ]person|in[- ]office|no remote)\b",
    "远程": r"\bremote(?:ly)?\b",
}
VALIDATION_ERRORS = (AssertionError, ValueError, KeyError, IndexError, OSError, TypeError, AttributeError,
                     BadZipFile, ET.ParseError, PdfReadError)


class Checks:
    def __init__(self):
        self.items = []

    def add(self, name, passed, details):
        self.items.append({"test": name, "status": "PASS" if passed else "FAIL", "details": details})

    def run(self, name, check):
        try:
            check()
        except VALIDATION_ERRORS as exc:
            self.add(name, False, str(exc))
        else:
            self.add(name, True, "Matched")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def check_money(row, source_text):
    values = [row[key] for key in ("salary_low_usd", "salary_high_usd", "salary_mid_usd")]
    evidence = row["salary_evidence"]
    if not any(values):
        return not evidence
    if not all(values) or not evidence or evidence not in source_text:
        return False
    low, high, mid = map(float, values)
    amounts = re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*([kK]?)", evidence)
    if len(amounts) not in (1, 2):
        return False
    has_thousand = any(unit for _, unit in amounts)
    parsed = []
    for text, unit in amounts:
        number = float(text.replace(",", ""))
        parsed.append(round(number * 1000) if unit or (has_thousand and number < 1000) else round(number))
    expected = (parsed[0], parsed[-1])
    return ((low, high) == expected and 40_000 <= low <= high <= 800_000
            and mid == (low + high) / 2)


def row_audit(rows, raw_by_id, replay_by_id):
    output = []
    for row in rows:
        post_id = row["post_id"]
        raw = raw_by_id.get(post_id)
        source_text = visible_text(raw["html_body"]) if raw else ""
        mode = row["work_mode"]
        years = row["experience_min_years"]
        skills = list(filter(None, row["skills"].split(";")))
        mode_markers = {"现场", "远程"} if mode == "多种方式" else {mode} & MODE_EVIDENCE.keys()
        fields = {
            "matches_raw_id_url_month_time": bool(raw and row["post_url"] == raw["post_url"]
                and row["thread_month"] == raw["thread_month"]
                and datetime.fromisoformat(row["posted_at_utc"]).replace(tzinfo=None)
                    == datetime.fromisoformat(raw["posted_at_utc"])),
            "category_and_evidence_valid": (row["category"] in CATEGORIES and bool(row["category_evidence"])
                and row["category_evidence"] in source_text),
            "work_mode_evidence": mode in MODES and all(re.search(MODE_EVIDENCE[item], source_text, re.I)
                for item in mode_markers),
            "salary_values_match_evidence": check_money(row, source_text),
            "experience_range_and_evidence": (not years or (1 <= int(years) <= 20 and bool(re.search(
                rf"\b{years}(?:\s*[-–]\s*\d{{1,2}})?\s*\+?\s*(?:years?|yrs?)\b", source_text, re.I)))),
            "skills_unique_and_evidence": len(skills) == len(set(skills)) and all(
                skill in pipeline.SKILL_PATTERNS and pipeline.SKILL_PATTERNS[skill].search(source_text)
                for skill in skills),
            "token_count_nonnegative": int(row["unique_tokens"]) >= 0,
            "exact_cleaning_replay": row == replay_by_id.get(post_id),
        }
        output.append({"post_id": post_id, "post_url": row["post_url"],
                       "has_salary": str(bool(row["salary_mid_usd"])), **fields,
                       "status": "PASS" if all(fields.values()) else "FAIL"})
    return output


def salary_values(rows):
    return [float(row["salary_mid_usd"]) for row in rows if row["salary_mid_usd"]]


def quantile(values, probability):
    if not values:
        return None
    values = sorted(values)
    at = (len(values) - 1) * probability
    left = int(at)
    right = min(left + 1, len(values) - 1)
    return values[left] + (at - left) * (values[right] - values[left])


def independent_stats(rows):
    monthly, categories = defaultdict(list), defaultdict(list)
    skills = Counter()
    for row in rows:
        monthly[row["thread_month"]].append(row)
        categories[row["category"]].append(row)
        skills.update(filter(None, row["skills"].split(";")))
    pay = salary_values(rows)
    paired = [(int(r["experience_min_years"]), float(r["salary_mid_usd"]))
              for r in rows if r["experience_min_years"] and r["salary_mid_usd"]]
    x, y = zip(*paired) if paired else ((), ())
    pearson = correlation(x, y) if len(paired) > 2 and len(set(x)) > 1 and len(set(y)) > 1 else None
    return {
        "posts": len(rows), "ai": len(categories["AI / ML"]), "salary_n": len(pay),
        "salary_median": median(pay) if pay else None, "salary_p25": quantile(pay, .25),
        "salary_p75": quantile(pay, .75), "mode_counts": dict(Counter(row["work_mode"] for row in rows)),
        "monthly": [{"month": month, "posts": len(group), "ai": sum(r["category"] == "AI / ML" for r in group),
                     "salary_n": len(salary_values(group))} for month, group in sorted(monthly.items())],
        "salary_by_category": [{"category": cat, "posts": len(group), "salary_n": len(values),
                                "median": median(values) if values else None}
                               for cat, group in sorted(categories.items()) if group
                               for values in [salary_values(group)]],
        "skills": [list(item) for item in skills.most_common(15)],
        "experience_n": sum(bool(row["experience_min_years"]) for row in rows),
        "paired_n": len(paired), "experience_salary_pearson": pearson,
    }


def check_summary(expected, provided):
    require(set(expected) == set(provided), "EDA fields differ")
    for key, value in expected.items():
        actual = provided[key]
        match = isclose(value, actual, abs_tol=1e-10) if isinstance(value, float) and isinstance(actual, (int, float)) else value == actual
        require(match, f"EDA value differs for {key}: {actual!r} versus {value!r}")


def verify_descriptive_csv(rows):
    fields, table = read_csv(DATA / "eda_describe.csv")
    require(fields == ["", *FIELDS], "Describe table headers differ")
    observed = {row[""]: row for row in table}
    numeric = {"post_id", "salary_low_usd", "salary_high_usd", "salary_mid_usd",
               "experience_min_years", "unique_tokens"}
    for field in FIELDS:
        populated = [row[field] for row in rows if row[field]]
        require(float(observed["count"][field]) == len(populated), f"Describe count differs for {field}")
        if not populated:
            continue
        if field in numeric:
            values = list(map(float, populated))
            metrics = {
                "mean": fmean(values), "std": stdev(values) if len(values) > 1 else None,
                "min": min(values), "25%": quantile(values, .25), "50%": median(values),
                "75%": quantile(values, .75), "max": max(values),
            }
            for key, value in metrics.items():
                if value is not None:
                    require(isclose(float(observed[key][field]), value, rel_tol=1e-12, abs_tol=1e-9),
                            f"Describe {field}.{key} differs")
        else:
            counts = Counter(populated)
            require(int(observed["unique"][field]) == len(counts), f"Describe unique count differs for {field}")
            mode = observed["top"][field]
            require(counts[mode] == max(counts.values()) == int(observed["freq"][field]),
                    f"Describe top value or frequency differs for {field}")


def verify_payload(rows, raw_count):
    data_path = WEB / "data.js"
    expression = re.fullmatch(r"window\.HIRING_DATA = (.+);\s*", data_path.read_text(encoding="utf-8"), re.S)
    require(expression, "Invalid dashboard serialization wrapper")
    data = json.loads(expression[1])
    require(data["raw_count"] == raw_count, "Dashboard raw count differs")
    require(len(data["rows"]) == len(rows), "Dashboard row count differs")
    require(set(data["months"]) == set(r["thread_month"] for r in rows), "Dashboard month labels differ")
    require(set(data["categories"]) == CATEGORIES and set(data["modes"]) == MODES, "Dashboard data dictionary differs")
    require(len(data["options"]) == 8, "Expected eight chart templates")
    for row, compact in zip(rows, data["rows"]):
        month, category, mode, amount, year, skills = compact
        require(min(month, category, mode) >= 0, "Dashboard indices must be nonnegative")
        actual = [data["months"][month], data["categories"][category], data["modes"][mode], amount, year, skills]
        expected = [row["thread_month"], row["category"], row["work_mode"],
                    float(row["salary_mid_usd"])/1000 if row["salary_mid_usd"] else None,
                    int(row["experience_min_years"]) if row["experience_min_years"] else None,
                    row["skills"].split(";") if row["skills"] else []]
        require(actual == expected, f"Dashboard row differs for {row['post_id']}")
    for filename in (ROOT/"index.html", WEB/"index.html"):
        html = filename.read_text(encoding="utf-8")
        require(re.search(r'<script\b[^>]*\bsrc="[^"]*data\.js"', html), f"No data.js on {filename.name}")


def check_sources_in_docs(raw):
    notes = (DEFAULT_RAW.parent/"数据来源与字段.md").read_text(encoding="utf-8")
    counts = Counter(row["thread_month"] for row in raw)
    for month in sorted(counts):
        thread_id, _ = THREADS[month]
        row = next((line for line in notes.splitlines() if line.startswith(f"| {month} |")), "")
        require(f"| {counts[month]} |" in row and HN+thread_id in row, f"Source notes mismatch in {month}")
    app = (WEB/"app.js").read_text(encoding="utf-8")
    require(all(f'"{month}": "{thread_id}"' in app for month, (thread_id, _) in THREADS.items() if month in counts),
            "Dashboard source links differ")


def canonical_document(text):
    return re.sub(r"\s+", "", text).replace("，", ",").replace("–", "-")


def assert_terms(text, terms):
    normalized = canonical_document(text)
    for term in terms:
        require(canonical_document(str(term)) in normalized, f"Missing published metric: {term}")


def pptx_text(archive):
    return "\n".join(node.text for name in archive.namelist()
        if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        for node in ET.fromstring(archive.read(name)).iter(SLIDE_TAG) if node.text)


def verify_chart_workbook(archive, monthly):
    workbooks = [name for name in archive.namelist() if name.endswith(".xlsx")]
    require(len(workbooks) == 1, "Expected one embedded chart workbook")
    with ZipFile(BytesIO(archive.read(workbooks[0]))) as workbook:
        worksheet = ET.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
    rows = worksheet.find(SHEET_TAG + "sheetData").findall(SHEET_TAG + "row")[1:]
    observed = []
    for row in rows:
        cells = row.findall(SHEET_TAG + "c")
        month_all, count_all, month_ai, count_ai = (
            "".join(node.itertext()) for node in cells
        )
        require(month_all == month_ai, "Month labels differ inside the embedded workbook")
        observed.append((month_all, int(count_all), int(count_ai)))
    require(observed == [(r["month"], r["posts"], r["ai"]) for r in monthly],
            "Embedded workbook does not match the monthly rollup")


def verify_presentation(summary, raw_count):
    with ZipFile(MEMBER_ONE/"答辩演示.pptx") as archive:
        assert_terms(pptx_text(archive), [f"{raw_count:,}", f"{summary['posts']:,}", f"${summary['salary_median']:,.0f}",
            summary["salary_n"], f"{summary['ai'] / summary['posts']:.1%}", summary["paired_n"]])
        chart_parts = [name for name in archive.namelist() if re.search(r"/charts/chart\d+\.xml$", name)]
        require(len(chart_parts) == 1, "Expected one editable monthly trend chart")
        chart = ET.fromstring(archive.read(chart_parts[0]))
        series = [[int(float(node.text)) for node in s.find(CHART_TAG+"val").find(".//"+CHART_TAG+"numCache").iter(CHART_TAG+"v")]
                  for s in chart.iter(CHART_TAG+"ser")]
        expected = [[row[field] for row in summary["monthly"]] for field in ("posts", "ai")]
        require(series == expected, "Slide chart counts differ from independent monthly rollup")
        verify_chart_workbook(archive, summary["monthly"])
    with ZipFile(MEMBER_ONE/"选题立项.pptx") as archive:
        assert_terms(pptx_text(archive), ["2026 年 5–10 月", "20 条真实原始样本"])


def verify_pdf(summary, raw_count):
    text = "\n".join(page.extract_text() or "" for page in PdfReader(MEMBER_ONE/"数据分析报告.pdf").pages)
    assert_terms(text, [f"{raw_count:,}", f"{summary['posts']:,}", f"{summary['salary_median']:,.0f}",
        f"n={summary['salary_n']}", f"{summary['ai'] / summary['posts']:.1%}", f"n={summary['paired_n']}"])
    if summary["experience_salary_pearson"] is not None:
        assert_terms(text, [f"Pearson r={summary['experience_salary_pearson']:.2f}"])
    for row in summary["monthly"]:
        assert_terms(text, [f"{row['month']} {row['posts']} {row['ai']}"])


def verify_eda_md(summary):
    text = (DATA/"EDA摘要.md").read_text(encoding="utf-8")
    for row in summary["monthly"]:
        assert_terms(text, [f"| {row['month']} | {row['posts']} | {row['ai']} | {row['salary_n']} |"])
    assert_terms(text, [f"{summary['posts']:,}", summary["ai"], summary["salary_n"], f"{summary['salary_median']:,.0f}"])


def rule_tests():
    cases = [
        ("salary_compact", pipeline.salary, "NYC | Salary $150–200k", (150000, 200000)),
        ("salary_double_hyphen", pipeline.salary, "Seattle | Base $180,000--$250,000", (180000, 250000)),
        ("salary_usd_explicit", pipeline.salary, "Base salary USD 100k to 140k", (100000, 140000)),
        ("salary_monthly_rejected", pipeline.salary, "NYC | Salary $80k–$90k per month", (None, None)),
        ("salary_foreign_currency_rejected", pipeline.salary, "Sydney | Salary AUD $110k–$160k", (None, None)),
        ("salary_two_ranges_rejected", pipeline.salary, "NYC | Salary $80–120k or $160–200k", (None, None)),
        ("salary_open_ended_rejected", pipeline.salary, "NYC | Base $200k–$350k+ depending on level", (None, None)),
        ("salary_funding_rejected", pipeline.salary, "NYC | Funding $80k–$120k", (None, None)),
        ("experience_minimum", pipeline.experience, "At least 3–5 years of relevant experience.", 3),
        ("experience_multiple_thresholds", pipeline.experience,
         "Presales needs 3 years of experience. Engineering needs 5 years of experience.", None),
        ("mode_negative_remote", pipeline.work_mode, "Seattle | no remote", "现场"),
        ("mode_mixed", pipeline.work_mode, "Remote US or onsite in NY", "多种方式"),
        ("skills_alias_dedup", pipeline.get_skills, "React, React.js, postgres, PostgreSQL", "React;PostgreSQL"),
        ("ai_role_priority", pipeline.classify, "Hiring an AI / ML Engineer and a Backend Engineer to build our product.", "AI / ML"),
    ]
    results = []
    for name, function, value, expected in cases:
        actual = function(value)
        if function is pipeline.salary:
            actual = actual[:2]
        elif function in (pipeline.get_skills, pipeline.classify):
            actual = actual[0]
        results.append({"case": name, "status": "PASS" if actual == expected else "FAIL",
                        "input": value, "expected": expected, "actual": actual})
    return results


def review_labels(raw_by_id, clean_by_id):
    output = []
    labels = HERE/"review_labels.csv"
    if not labels.exists():
        return output
    _, cases = read_csv(labels)
    for case in cases:
        post_id = case["post_id"]
        source = raw_by_id.get(post_id)
        observed = clean_by_id.get(post_id, {}).get("salary_mid_usd", "")
        expected = case["expected_salary_mid_usd"]
        observed_tech = "1" if post_id in clean_by_id else "0"
        if source is None:
            status = "SKIP"
        elif digest(source["html_body"]) != case["reviewed_raw_html_sha256"]:
            status = "REVIEW_SOURCE_CHANGED"
        else:
            amount_matches = float(observed) == float(expected) if observed and expected else not (observed or expected)
            status = "PASS" if amount_matches and observed_tech == case["expected_tech_record"] else "REVIEW"
        output.append({**case, "post_url": HN+post_id, "observed_salary_mid_usd": observed,
                       "observed_tech_record": observed_tech, "status": status})
    return output


def salary_risk_scan(raw_by_id, rows):
    # Flag context for review. A separate monetary value may be a benefit
    # or the pay for a different role, so a flag does not declare an error.
    currency = re.compile(r"(?:\$\s*|\bUSD\s*)(\d[\d,]*(?:\.\d+)?)\s*(k?)", re.I)
    open_upper = re.compile(
        r"\s*\+(?!\s*(?:equity|bonus|benefits?|stock|commission|rsus?|options?)\b|\s*\d)", re.I
    )
    flags = []
    for row in rows:
        evidence = row["salary_evidence"]
        if not evidence:
            continue
        post_id = row["post_id"]
        text = pipeline.plain_text(raw_by_id[post_id]["html_body"])
        risks = set()
        for line in text.splitlines():
            start = line.find(evidence)
            if start < 0:
                continue
            remainder = line[start+len(evidence):]
            if open_upper.match(remainder):
                risks.add("possible_open_upper_limit")
            other_amounts = [match.groups() for part in (line[:start], remainder) for match in currency.finditer(part)]
            if any(40000 <= float(amount.replace(",", "")) * (1000 if unit else 1) <= 800000
                   for amount, unit in other_amounts):
                risks.add("additional_pay_sized_amount_in_same_line")
        if risks:
            flags.append({"post_id": post_id, "post_url": row["post_url"],
                          "recorded_salary_mid_usd": row["salary_mid_usd"], "suspected_issue": ";".join(sorted(risks))})
    return flags


def verify():
    checks = Checks()
    _, raw = read_csv(DEFAULT_RAW)
    fields, rows = read_csv(DATA/"clean_data.csv")
    _, sample = read_csv(DEFAULT_RAW.parent/"week1_sample_20.csv")
    require(fields == FIELDS and rows, "Clean dataset schema or row count is invalid")
    raw_by_id = {row["post_id"]: row for row in raw}
    clean_by_id = {row["post_id"]: row for row in rows}
    checks.add("raw_and_clean_unique_ids", len(raw)==len(raw_by_id) and len(rows)==len(clean_by_id),
               {"raw": len(raw), "clean": len(rows)})
    checks.add("week_1_raw_sample", sample==raw[:20] and len(sample)==20, {"sample_rows":len(sample)})
    checks.add("raw_provenance_links", all(
        row["post_url"]==HN+row["post_id"] and row["thread_url"]==HN+row["thread_id"]
        and row["thread_id"]==THREADS[row["thread_month"]][0] for row in raw
    ), {"rows_checked":len(raw)})
    replay, replay_counts = pipeline.clean([DEFAULT_RAW])
    reread = {row["post_id"]: row for row in csv.DictReader(StringIO(replay.to_csv(index=False)))}
    checks.add("cleaning_replay_row_set", set(reread)==set(clean_by_id),
               {"expected": len(reread), "stored": len(clean_by_id)})
    checks.add("cleaning_audit_replay", replay_counts==json.loads((DATA/"cleaning_audit.json").read_text()),
               dict(replay_counts))
    details = row_audit(rows, raw_by_id, reread)
    failing = [row for row in details if row["status"]!="PASS"]
    checks.add("all_clean_rows", not failing, {"checked": len(details),
               "failed_ids": [r["post_id"] for r in failing]})
    summary = independent_stats(rows)
    checks.run("independent_eda_summary", lambda: check_summary(
        summary, json.loads((DATA/"eda_summary.json").read_text(encoding="utf-8"))))
    checks.run("eda_markdown", lambda: verify_eda_md(summary))
    checks.run("eda_describe_full_table", lambda: verify_descriptive_csv(rows))
    checks.run("all_dashboard_rows", lambda: verify_payload(rows, len(raw)))
    checks.run("source_links_in_docs_and_dashboard", lambda: check_sources_in_docs(raw))
    checks.run("presentation_metrics_and_chart", lambda: verify_presentation(summary, len(raw)))
    checks.run("pdf_metrics", lambda: verify_pdf(summary, len(raw)))
    rules = rule_tests()
    checks.add("rule_boundary_cases", all(c["status"]=="PASS" for c in rules),
               {"failed_cases":[c["case"] for c in rules if c["status"]=="FAIL"]})
    labels = review_labels(raw_by_id, clean_by_id)
    risks = salary_risk_scan(raw_by_id, rows)
    flags = sum(case["status"].startswith("REVIEW") for case in labels)
    failed = sum(c["status"]=="FAIL" for c in checks.items)
    meta = {
        "status": "REVIEW" if flags or failed or risks else "PASS", "verified_at_utc": utc_now(),
        "verification_script_sha256": digest(Path(__file__).read_bytes()),
        "raw_file_sha256": digest(DEFAULT_RAW.read_bytes()),
        "clean_file_sha256": digest((DATA/"clean_data.csv").read_bytes()),
        "checks": checks.items, "rule_tests": rules, "context_review_count": len(labels),
        "context_review_flags": flags, "salary_risk_scan_checked": summary["salary_n"],
        "salary_risk_scan_flags": len(risks), "independent_metrics": summary,
    }
    return meta, details, labels, risks


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = result_directory("accuracy", args.output)
    try:
        meta, rows, labels, risks = verify()
    except VALIDATION_ERRORS as exc:
        write_json(output/"accuracy_summary.json", {"status":"FAIL", "verified_at_utc":utc_now(), "error":str(exc)})
        print(f"FAIL: {exc}\n{output}")
        return 1
    write_json(output/"accuracy_summary.json", meta)
    write_csv(output/"clean_row_checks.csv", rows, list(rows[0]))
    write_csv(output/"salary_risk_flags.csv", risks,
              ["post_id", "post_url", "recorded_salary_mid_usd", "suspected_issue"])
    if labels:
        write_csv(output/"source_context_checks.csv", labels, list(labels[0]))
    print("\n".join(f"{c['status']} {c['test']}: {c['details']}" for c in meta["checks"]))
    print(f"{meta['status']}: {meta['context_review_flags']} reviewed discrepancies, "
          f"{meta['salary_risk_scan_flags']} heuristic flags\n{output}")
    return 0 if meta["status"]=="PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
