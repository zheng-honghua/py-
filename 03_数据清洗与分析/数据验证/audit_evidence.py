"""Audit the archived evidence behind every candidate and released record."""
from argparse import ArgumentParser
from review_december import CONTEXT_HOLDS
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
from statistics import median

from PIL import Image


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def unique(rows, key):
    indexed = {}
    for row in rows:
        identity = key(row)
        if identity in indexed:
            raise ValueError("Duplicate IDs in an evidence input")
        indexed[identity] = row
    return indexed


def excel_text(text):
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def check_equal(actual, expected, label, issues):
    if actual != expected:
        issues.append(label)


def file_row(rows, ordinal):
    index = int(ordinal) - 2
    return rows[index] if 0 <= index < len(rows) else {}


def amount_check(values, issues):
    if not any(values):
        return
    if not all(values):
        issues.append("薪资区间字段不齐")
        return
    low, high, mid = map(Decimal, values)
    if not 0 < low <= high or abs(mid - (low + high) / 2) > Decimal("0.005"):
        issues.append("薪资中点独立复算不一致")


def audit(batch, regional):
    checks = []
    files = {}
    published_path = batch / "可用记录.csv"
    published = unique(read_csv(published_path), lambda row: row["record_id"])
    hn_raw = read_csv(batch / "raw_data.csv")
    hn_clean = read_csv(batch / "clean_data.csv")
    hn_clean_ids = unique(hn_clean, lambda row: row["post_id"])
    hn_modes = {
        "正则状态": ("regex_status", unique(read_csv(batch / "regex_checks.csv"), lambda row: row["post_id"])),
        "OCR状态": ("ocr_status", unique(read_csv(batch / "ocr_checks.csv"), lambda row: row["post_id"])),
        "联合状态": ("combined_status", unique(read_csv(batch / "combined_checks.csv"), lambda row: row["post_id"])),
        "清洗状态": ("status", unique(read_csv(batch / "clean_checks.csv"), lambda row: row["post_id"])),
    }

    @lru_cache(maxsize=None)
    def file_info(relative):
        path = (batch / relative).resolve()
        if not path.is_relative_to(batch) or not path.is_file():
            return {}, None
        result = {"sha256": sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
        if path.suffix.lower() in {".jpeg", ".jpg"}:
            with Image.open(path) as image:
                image.verify()
                dimensions = image.size if image.format == "JPEG" else None
        else:
            dimensions = None
        files[relative] = result
        return result, dimensions

    @lru_cache(maxsize=None)
    def archived_text(relative):
        return unescape((batch / relative).read_text(encoding="utf-8", errors="replace"))

    def image_check(ocr, image, box, text, expected_hash, issues):
        if not image:
            issues.append("缺截图")
            return
        info, dimensions = file_info(image)
        check_equal(info.get("sha256"), expected_hash, "截图哈希不一致", issues)
        coords = json.loads(box) if box else []
        if (not dimensions or len(coords) != 4 or not all(isinstance(n, int) for n in coords)
                or not (0 <= coords[0] < coords[2] <= dimensions[0]
                        and 0 <= coords[1] < coords[3] <= dimensions[1])):
            issues.append("JPEG 格式或坐标越界")
        check_equal(ocr.get("box"), coords, "OCR 坐标与原始结果不一致", issues)
        check_equal(ocr.get("screenshot_sha256"), expected_hash, "OCR 原始截图哈希不一致", issues)
        check_equal(excel_text(ocr.get("ocr_text", "")), text, "OCR 原始文字不一致", issues)

    def append_check(*, record, ledger_file, ordinal, raw_ordinal, clean_ordinal,
                     url, capture, source, locator, source_digest, fragment,
                     image, box, image_digest, text, score, pay_image, pay_box, pay_digest, pay_text,
                     statuses, context, reason, expected_release, issues, currency, salary, pay_evidence):
        info, _ = file_info(source)
        check_equal(info.get("sha256"), source_digest, "来源文件哈希不一致", issues)
        if not all((url, capture, locator, fragment)):
            issues.append("来源定位、采集时间、原帖 URL 或原文片段不完整")
        release = published.get(record)
        check_equal(bool(release), expected_release, "发布名单与逐条核验表不一致", issues)
        if release:
            expected_fields = {
                "job_url": url, "captured_at_utc": capture, "source_file": source, "source_locator": locator,
                "source_sha256": source_digest, "source_excerpt": fragment, "ocr_image": image,
                "ocr_box": box, "ocr_image_sha256": image_digest, "ocr_text": text, "ocr_score": score,
                "ocr_pay_image": pay_image, "ocr_pay_box": pay_box, "ocr_pay_image_sha256": pay_digest,
                "ocr_pay_text": pay_text, "ledger_file": ledger_file, "ledger_record": str(ordinal),
            }
            expected_fields.update(dict(zip(("regex_status", "ocr_status", "joint_status", "clean_status"), statuses)))
            for k, v in expected_fields.items():
                check_equal(release[k], v, f"发布字段不一致 {k}", issues)
            if not text:
                issues.append("发布记录没有可读的 OCR 文本")
        checks.append({
            "record_id": record, "published": bool(release), "original_url": url,
            "captured_at_utc": capture, "source_file": source, "source_locator": locator,
            "source_sha256": source_digest, "source_excerpt": fragment,
            "raw_csv": (Path(ledger_file).parent / "raw_data.csv").as_posix(), "raw_csv_record": raw_ordinal,
            "clean_csv": (Path(ledger_file).parent / "clean_data.csv").as_posix() if clean_ordinal else "",
            "clean_csv_record": clean_ordinal, "ledger_file": ledger_file, "ledger_record": ordinal,
            "ocr_image": image, "ocr_box": box, "ocr_image_sha256": image_digest,
            "ocr_text": text, "ocr_score": score, "pay_ocr_image": pay_image, "pay_ocr_box": pay_box,
            "pay_ocr_sha256": pay_digest, "pay_ocr_text": pay_text, "currency": currency,
            "annual_low": salary[0], "annual_high": salary[1], "annual_mid": salary[2], "pay_evidence": pay_evidence,
            "regex_status": statuses[0],
            "ocr_status": statuses[1], "joint_status": statuses[2], "clean_status": statuses[3],
            "context_status": context, "original_review_reason": reason, "evidence_audit_errors": issues,
        })

    def optical(path):
        return unique(json.loads(path.read_text(encoding="utf-8")), lambda row: (row["post_id"], row["kind"]))

    hn_ocr = optical(batch / "ocr_regions.json")
    hn_requests = unique([row for row in json.loads((batch / "capture_manifest.json").read_text())["requests"]
                          if row["status"] == "OK"], lambda row: row["html_file"])
    hn_ledger = read_csv(batch / "逐条核验.csv")
    for ordinal, row in enumerate(hn_ledger, 1):
        post = row["帖子ID"]
        record = "HN:" + post
        issues = []
        source = row["来源HTML文件"]
        manifest = hn_requests.get(source, {})
        check_equal(manifest.get("html_sha256"), row["来源HTML_SHA256"], "来源哈希与请求清单不一致", issues)
        check_equal(manifest.get("captured_at_utc"), row["采集时间_UTC"], "采集时间与请求清单不一致", issues)
        if file_info(source)[0] and not re.search(r'<tr\b[^>]*\bid=["\']?' + re.escape(post) + r'["\'\s>]',
                                                 archived_text(source)):
            issues.append("来源 HTML 无对应帖子标签")
        raw_item = file_row(hn_raw, row["原始CSV记录号"])
        check_equal(raw_item.get("post_id"), post, "原始 CSV 记录号指向别帖", issues)
        check_equal(raw_item.get("post_url"), row["原帖链接"], "原始 CSV 链接不一致", issues)
        pay = [row[key] for key in ("薪资下限_USD", "薪资上限_USD", "薪资中点_USD")]
        if row["清洗CSV记录号"]:
            clean = file_row(hn_clean, row["清洗CSV记录号"])
            check_equal(clean.get("post_id"), post, "清洗 CSV 记录号指向别帖", issues)
            check_equal([clean.get(k) for k in ("salary_low_usd", "salary_high_usd", "salary_mid_usd")],
                        pay, "清洗 CSV 薪资字段不一致", issues)
            amount_check(pay, issues)
            if record in published:
                release = published[record]
                check_equal([release[key] for key in ("annual_low", "annual_high", "annual_mid")],
                            pay, "发布薪资与清洗 CSV 不一致", issues)
                for key in ("category", "work_mode", "experience_min_years", "skills", "thread_month"):
                    check_equal(release[key], clean.get(key), f"发布与清洗字段不一致 {key}", issues)
        else:
            check_equal(post in hn_clean_ids, False, "缺清洗 CSV 引用", issues)
        for col, (field, mode_rows) in hn_modes.items():
            entries = mode_rows.get(post, {})
            fallback = "未纳入" if col == "清洗状态" and not row["清洗CSV记录号"] else ""
            check_equal(row[col], entries.get(field, fallback), f"{col}与原检查不一致", issues)
        image_check(hn_ocr.get((post, "header"), {}), row["帖首图"], row["帖首裁剪坐标"],
                    row["OCR识别帖首"], row["帖首图SHA256"], issues)
        if row["薪资图"] or row["薪资中点_USD"]:
            image_check(hn_ocr.get((post, "salary"), {}), row["薪资图"], row["薪资裁剪坐标"],
                        row["OCR识别薪资"], row["薪资图SHA256"], issues)
        append_check(record=record, ledger_file="逐条核验.csv", ordinal=ordinal,
                     raw_ordinal=row["原始CSV记录号"], clean_ordinal=row["清洗CSV记录号"],
                     url=row["原帖链接"], capture=row["采集时间_UTC"], source=source,
                     locator=row["来源定位"], source_digest=row["来源HTML_SHA256"], fragment=row["来源原文片段"],
                     image=row["帖首图"], box=row["帖首裁剪坐标"], image_digest=row["帖首图SHA256"],
                     text=row["OCR识别帖首"], score=row["帖首匹配分数"],
                     pay_image=row["薪资图"], pay_box=row["薪资裁剪坐标"], pay_digest=row["薪资图SHA256"],
                     pay_text=row["OCR识别薪资"], statuses=tuple(row[key] for key in hn_modes),
                     context="REVIEW" if post in CONTEXT_HOLDS else row["独立语境复核状态"], reason=CONTEXT_HOLDS.get(post, row["差异或风险说明"]),
                     expected_release=row["逐条结论"] == "通过" and post not in CONTEXT_HOLDS, issues=issues,
                     currency="USD" if pay[2] else "", salary=pay, pay_evidence=row["薪资原文"])

    region_dir = batch / regional
    reg_ocr = optical(region_dir / "ocr_regions.json")
    requests = unique([row for row in json.loads((region_dir / "capture_manifest.json").read_text()) if row.get("file")],
                      lambda row: row["file"])
    reg_key = lambda row: (row["region"], row["job_url"])
    reg_raw = unique((dict(row, ordinal=i) for i, row in enumerate(read_csv(region_dir / "raw_data.csv"), 2)), reg_key)
    reg_clean = unique((dict(row, ordinal=i) for i, row in enumerate(read_csv(region_dir / "clean_data.csv"), 2)), reg_key)
    reg_ledger = read_csv(region_dir / "逐条核验.csv")
    status_keys = ("regex_status", "ocr_status", "joint_status", "clean_status")

    def nested(path):
        return (Path(regional) / path).as_posix() if path else ""

    for ordinal, row in enumerate(reg_ledger, 1):
        key = reg_key(row)
        issues = []
        post = row["job_url"]
        raw = reg_raw.get(key, {})
        clean = reg_clean.get(key, {})
        request = requests.get(row["source_file"], {})
        check_equal(request.get("sha256"), row["source_sha256"], "来源哈希与请求清单不一致", issues)
        check_equal(request.get("captured_at_utc"), row["captured_at_utc"], "来源时间与请求清单不一致", issues)
        for field in ("job_url", "source_file", "source_locator", "source_sha256", "title", "captured_at_utc"):
            check_equal(raw.get(field), row[field], f"原始 CSV 字段不一致 {field}", issues)
        pay_keys = ("annual_low", "annual_high", "annual_mid")
        for field in ("job_url", "category", "currency", *pay_keys):
            check_equal(clean.get(field), row[field], f"清洗 CSV 字段不一致 {field}", issues)
        amount_check([row[key] for key in pay_keys], issues)
        if ":".join(key) in published:
            release = published[":".join(key)]
            for field in ("category", "currency", *pay_keys):
                check_equal(release[field], clean.get(field), f"发布与清洗字段不一致 {field}", issues)
        image_check(reg_ocr.get((post, "title"), {}), nested(row["ocr_image"]), row["ocr_box"],
                    row["ocr_title"], row["ocr_image_sha256"], issues)
        if row["ocr_pay_image"] or row["currency"]:
            image_check(reg_ocr.get((post, "pay"), {}), nested(row["ocr_pay_image"]), row["ocr_pay_box"],
                        row["ocr_pay"], row["ocr_pay_sha256"], issues)
        append_check(record=":".join(key), ledger_file=nested("逐条核验.csv"), ordinal=ordinal,
                     raw_ordinal=raw.get("ordinal"), clean_ordinal=clean.get("ordinal"),
                     url=post, capture=row["captured_at_utc"], source=nested(row["source_file"]),
                     locator=row["source_locator"], source_digest=row["source_sha256"], fragment=row["source_title"],
                     image=nested(row["ocr_image"]), box=row["ocr_box"], image_digest=row["ocr_image_sha256"],
                     text=row["ocr_title"], score=row["ocr_score"], pay_image=nested(row["ocr_pay_image"]),
                     pay_box=row["ocr_pay_box"], pay_digest=row["ocr_pay_sha256"], pay_text=row["ocr_pay"],
                     statuses=tuple(row[field] for field in status_keys), context="", reason=row["reason"],
                     expected_release=all(row[field] == "PASS" for field in status_keys), issues=issues,
                     currency=row["currency"], salary=[row[key] for key in pay_keys], pay_evidence=row["pay_evidence"])

    check_index = unique(checks, lambda row: row["record_id"])
    summary = json.loads((batch / "可用记录核验汇总.json").read_text())
    groups = Counter(row["region"] for row in published.values())
    pay = defaultdict(list)
    for row in published.values():
        if row["annual_mid"]:
            pay[row["region"], row["currency"]].append(Decimal(row["annual_mid"]))
    recalculated = [{"region": region, "currency": currency, "rows": len(values), "median": float(median(values))}
                    for (region, currency), values in sorted(pay.items())]
    assert len(hn_raw) == len(hn_ledger) and len(reg_raw) == len(reg_ledger)
    assert set(published).issubset(check_index)
    assert len(published) == summary["usable_total"] and groups == summary["usable_by_region"]
    assert recalculated == summary["salary_groups"]
    assert file_info("可用记录.csv")[0]["sha256"] == summary["records_sha256"]
    for path in ("capture_manifest.json", "raw_data.csv", "clean_data.csv", "ocr_regions.json", "regex_checks.csv",
                 "ocr_checks.csv", "combined_checks.csv", "clean_checks.csv", "test_summary.json", "逐条核验.csv",
                 "可用记录核验汇总.json", "cleaning_rule_tests.json", "source_context_checks.csv",
                 "salary_risk_flags.csv", "前端核验结果.json", *(nested(p) for p in (
                     "capture_manifest.json", "raw_data.csv", "clean_data.csv", "ocr_regions.json",
                     "test_summary.json", "逐条核验.csv"))):
        if not file_info(path)[0]:
            raise ValueError(f"Missing referenced input: {path}")
    return checks, files, recalculated


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--regional", help="默认自动定位批次内唯一的地区存档")
    args = parser.parse_args()
    if not args.regional:
        (region_dir,) = args.batch.glob("*-regional-capture")
        args.regional = region_dir.name
    batch = args.batch.resolve()
    out = batch / "随件证据审计" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out.mkdir(parents=True)
    checks, files, salary = audit(batch, args.regional)
    errors = [r for r in checks if r["evidence_audit_errors"]]
    reviewed = [r for r in checks if r["original_review_reason"]]
    released = [r for r in checks if r["published"]]
    with (out / "全量逐条证据.jsonl").open("w", encoding="utf-8") as stream:
        for item in checks:
            stream.write(json.dumps(item, ensure_ascii=False) + "\n")
    with (out / "全量逐条证据.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(checks[0]))
        writer.writeheader()
        for item in checks:
            safe = {k: excel_text(v) if isinstance(v, str) and not v.startswith("'") else v for k, v in item.items()}
            safe["evidence_audit_errors"] = "；".join(item["evidence_audit_errors"])
            writer.writerow(safe)
    write_json(out / "档案文件SHA256.json", files)
    write_json(out / "异常与待复核.json", {"evidence_errors": errors, "historical_review_rows": reviewed})
    write_json(out / "审计汇总.json", {
        "status": "PASS" if not errors else "REVIEW", "path_base": batch.name,
        "audit_code_sha256": sha256(Path(__file__).read_bytes()).hexdigest(), "candidate_rows": len(checks),
        "released_rows": len(released), "archived_nonrelease_rows": len(checks) - len(released),
        "verified_files": len(files), "evidence_error_rows": len(errors),
        "historical_review_rows": len(reviewed), "released_rows_with_salary": sum(bool(r["pay_ocr_image"]) for r in released),
        "archived_empty_ocr": sum(not r["ocr_text"] for r in checks),
        "salary_independent_recalculation": salary,
    })
    print(out)
    print((out / "审计汇总.json").read_text())
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
