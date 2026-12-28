"""Publish only traceable records that pass the source and cleaning checks."""
from argparse import ArgumentParser
from review_december import CONTEXT_HOLDS
from collections import Counter, defaultdict
from pathlib import Path
from shutil import copytree
from statistics import median
import json

from verify_sources import digest, read_csv, write_csv, write_json

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "05_HTML前端与联调" / "verified_batch.json"
REGIONS = {"JP": "日本", "EU": "欧洲", "KR": "韩国", "CN": "中国", "CA": "加拿大"}
FIELDS = [
    "record_id", "region", "publisher", "source_url", "job_url", "source_locator",
    "posted_at", "captured_at_utc", "thread_month", "title", "employer", "location_evidence",
    "category", "work_mode", "experience_min_years", "skills", "currency", "annual_low",
    "annual_high", "annual_mid", "pay_evidence", "source_excerpt", "ocr_text", "ocr_score",
    "source_file", "source_sha256", "ocr_image", "ocr_box", "ocr_image_sha256",
    "ocr_pay_text", "ocr_pay_image", "ocr_pay_box", "ocr_pay_image_sha256",
    "regex_status", "ocr_status", "joint_status", "clean_status", "context_status",
    "ledger_file", "ledger_record",
]


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def hn_rows(batch):
    summary = load_json(batch / "test_summary.json")
    if (summary["collection_status"] != "PASS" or not summary["raw_integrity_passed"] or summary["errors"] or
            summary["cleaned"]["status"] != "PASS"):
        raise ValueError("Hacker News batch failed source integrity or clean-data validation")
    if summary["cleaned"]["clean_data_sha256"] != digest((batch / "clean_data.csv").read_bytes()):
        raise ValueError("Hacker News clean CSV checksum differs")
    _, clean = read_csv(batch / "clean_data.csv")
    by_id = {row["post_id"]: row for row in clean}
    _, ledger = read_csv(batch / "逐条核验.csv")
    selected = []
    excluded = Counter()
    for index, row in enumerate(ledger, 1):
        item = by_id.get(row["帖子ID"])
        if item is None:
            excluded["outside_technical_or_duplicate"] += 1
            continue
        if row["逐条结论"] != "通过" or row["帖子ID"] in CONTEXT_HOLDS:
            excluded["technical_record_needs_review"] += 1
            continue
        selected.append({
            "record_id": "HN:" + row["帖子ID"], "region": "HN", "publisher": "Hacker News",
            "source_url": row["来源主题链接"], "job_url": item["post_url"],
            "source_locator": row["来源定位"], "posted_at": item["posted_at_utc"],
            "captured_at_utc": row["采集时间_UTC"], "thread_month": item["thread_month"],
            "title": row["来源原文片段"], "category": item["category"], "work_mode": item["work_mode"],
            "experience_min_years": item["experience_min_years"], "skills": item["skills"],
            "currency": "USD" if item["salary_mid_usd"] else "",
            "annual_low": item["salary_low_usd"], "annual_high": item["salary_high_usd"],
            "annual_mid": item["salary_mid_usd"], "pay_evidence": item["salary_evidence"],
            "source_excerpt": row["来源原文片段"], "ocr_text": row["OCR识别帖首"],
            "ocr_score": row["帖首匹配分数"], "source_file": row["来源HTML文件"],
            "source_sha256": row["来源HTML_SHA256"], "ocr_image": row["帖首图"],
            "ocr_box": row["帖首裁剪坐标"], "ocr_image_sha256": row["帖首图SHA256"],
            "ocr_pay_text": row["OCR识别薪资"], "ocr_pay_image": row["薪资图"],
            "ocr_pay_box": row["薪资裁剪坐标"], "ocr_pay_image_sha256": row["薪资图SHA256"],
            "regex_status": row["正则状态"], "ocr_status": row["OCR状态"],
            "joint_status": row["联合状态"], "clean_status": row["清洗状态"],
            "context_status": row["独立语境复核状态"], "ledger_file": "逐条核验.csv", "ledger_record": index,
        })
    if len(selected) + excluded["technical_record_needs_review"] != len(clean):
        raise ValueError("Hacker News clean/ledger coverage differs")
    return selected, excluded, summary


def regional_rows(batch, regional_name):
    regional = batch / regional_name
    summary = load_json(regional / "test_summary.json")
    if summary["clean_csv_sha256"] != digest((regional / "clean_data.csv").read_bytes()):
        raise ValueError("Regional clean CSV checksum differs")
    _, clean = read_csv(regional / "clean_data.csv")
    by_key = {(row["region"], row["job_url"]): row for row in clean}
    _, ledger = read_csv(regional / "逐条核验.csv")
    selected = []
    statuses = ("regex_status", "ocr_status", "joint_status", "clean_status")
    for index, row in enumerate(ledger, 1):
        if any(row[key] != "PASS" for key in statuses):
            continue
        item = by_key[row["region"], row["job_url"]]
        regional_fields = ("region", "publisher", "job_url", "source_locator", "captured_at_utc", "title",
                           "employer", "location_evidence", "category", "currency", "annual_low", "annual_high",
                           "annual_mid", "pay_evidence", "source_sha256")
        record = {key: item[key] for key in regional_fields}
        record.update({
            "record_id": item["region"] + ":" + item["job_url"],
            "source_url": item["source_list_url"], "posted_at": item["date_evidence"],
            "source_excerpt": row["source_title"], "ocr_text": row["ocr_title"],
            "ocr_score": row["ocr_score"], "ocr_box": row["ocr_box"], "ocr_image_sha256": row["ocr_image_sha256"],
            "ocr_pay_text": row["ocr_pay"], "ocr_pay_box": row["ocr_pay_box"],
            "ocr_pay_image_sha256": row["ocr_pay_sha256"], "context_status": "位置字段已核对",
            "ledger_file": f"{regional_name}/逐条核验.csv", "ledger_record": index,
            **{key: row[key] for key in statuses},
        })
        for target, source in (("source_file", "source_file"), ("ocr_image", "ocr_image"),
                               ("ocr_pay_image", "ocr_pay_image")):
            record[target] = f"{regional_name}/{row[source]}" if row[source] else ""
        selected.append(record)
    return selected, len(ledger) - len(selected)


def metrics(rows, batch):
    checked_files = {}
    ids, counts, months = set(), Counter(), Counter()
    pay = defaultdict(list)
    for row in rows:
        if not row["record_id"] or row["record_id"] in ids:
            raise ValueError(f"Missing or duplicate record ID: {row['record_id']}")
        ids.add(row["record_id"])
        if any(row[key] != "PASS" for key in ("regex_status", "ocr_status", "joint_status", "clean_status")):
            raise ValueError(f"Unverified record in export: {row['record_id']}")
        if not all(row[key] for key in ("job_url", "source_url", "captured_at_utc", "source_excerpt",
                                       "ocr_text", "ocr_score", "ocr_box", "ledger_file")):
            raise ValueError(f"Incomplete record trace: {row['record_id']}")
        counts[row["region"]] += 1
        if row["region"] == "HN":
            months[row["thread_month"]] += 1
        evidence = [("source_file", "source_sha256"), ("ocr_image", "ocr_image_sha256")]
        if row["annual_mid"]:
            low, high, mid = (float(row[key]) for key in ("annual_low", "annual_high", "annual_mid"))
            if not (0 < low <= high and abs(mid - (low + high) / 2) < .01 and row["currency"]):
                raise ValueError(f"Invalid annual salary: {row['record_id']}")
            if not all(row[key] for key in ("ocr_pay_text", "ocr_pay_box", "pay_evidence")):
                raise ValueError(f"Missing salary OCR evidence: {row['record_id']}")
            evidence.append(("ocr_pay_image", "ocr_pay_image_sha256"))
            pay[(row["region"], row["currency"])].append(mid)
        for path_key, hash_key in evidence:
            file = (batch / row[path_key]).resolve()
            if not row[path_key] or not file.is_relative_to(batch):
                raise ValueError(f"Evidence path is outside the batch: {row['record_id']}")
            if file not in checked_files:
                checked_files[file] = digest(file.read_bytes())
            if checked_files[file] != row[hash_key]:
                raise ValueError(f"Evidence checksum differs: {file}")
    return {
        "usable_total": len(ids), "usable_by_region": dict(counts), "hn_usable_by_month": dict(sorted(months.items())),
        "salary_groups": [
            {"region": region, "currency": currency, "rows": len(values), "median": median(values)}
            for (region, currency), values in sorted(pay.items())
        ],
        "verified_evidence_files": len(checked_files),
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("hn_batch", type=Path)
    parser.add_argument("regional_batch", type=Path)
    parser.add_argument("--minimum", type=int, default=3000)
    args = parser.parse_args()
    batch = args.hn_batch.resolve()
    regional = args.regional_batch.resolve()
    archived_region = batch / regional.name
    if not archived_region.exists():
        copytree(regional, archived_region)
    elif any(digest((archived_region / name).read_bytes()) != digest((regional / name).read_bytes())
             for name in ("test_summary.json", "逐条核验.csv")):
        raise ValueError("Conflicting regional archive in the combined batch")

    hn, excluded, hn_summary = hn_rows(batch)
    regions, regional_excluded = regional_rows(batch, regional.name)
    export = batch / "可用记录.csv"
    write_csv(export, hn + regions, FIELDS)
    _, stored = read_csv(export)
    result = metrics(stored, batch)
    complete = (result["usable_total"] >= args.minimum and
                set(result["usable_by_region"]) == {"HN", *REGIONS})
    result.update({"status": "PASS" if complete else "REVIEW", "minimum": args.minimum,
                   "hn_raw": hn_summary["raw_records"], "hn_clean_candidates": hn_summary["cleaned"]["rows"],
                   "hn_excluded": dict(excluded), "regional_ledger_rows_excluded": regional_excluded,
                   "sources": {source["month"]: source["thread_url"] for source in hn_summary["sources"]},
                   "hn_source_modes": {key: hn_summary[key] for key in ("regex", "ocr", "combined")},
                   "records_sha256": digest(export.read_bytes())})
    write_json(batch / "可用记录核验汇总.json", result)
    if not complete:
        raise ValueError(f"Only {result['usable_total']} usable records or regional coverage is incomplete")
    write_json(CONFIG, {"batch": batch.relative_to(ROOT).as_posix(), "regional_archive": regional.name})
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
