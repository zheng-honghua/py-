"""Put source evidence, OCR and cleaned comparisons into a per-post CSV ledger."""
from argparse import ArgumentParser
from collections import Counter
import json
import os
from pathlib import Path

from capture_ocr import HEADER_CHARS, HEADER_SCORE
from verify_sources import digest, page_posts, read_csv, visible_text, write_csv

LEDGER = "逐条核验.csv"
SOURCE_FIELDS = [
    "source_topic_url", "source_html_file", "source_post_selector", "source_html_sha256",
    "source_capture_utc", "source_posted_utc", "raw_csv_file", "raw_csv_record",
    "source_excerpt", "raw_excerpt",
]
OCR_EVIDENCE_FIELDS = [
    "header_source_excerpt", "header_screenshot_sha256", "salary_source_excerpt",
    "salary_screenshot_sha256", "ocr_explanation",
]
CLEAN_FIELDS = [
    "clean_csv_file", "clean_csv_record", "category", "category_evidence", "work_mode",
    "salary_low_usd", "salary_high_usd", "salary_mid_usd", "salary_evidence",
    "experience_min_years", "skills", "context_status", "context_explanation", "clean_explanation",
]
LEDGER_FIELDS = [
    "帖子ID", "主题月份", "逐条结论", "差异或风险说明", "原帖链接", "来源主题链接", "来源HTML文件",
    "来源定位", "发帖时间_UTC", "网页发帖时间_UTC", "采集时间_UTC", "原始CSV", "原始CSV记录号",
    "正则状态", "来源原文片段", "CSV原文片段", "正则核对说明", "来源正文SHA256", "CSV正文SHA256",
    "OCR状态", "OCR识别帖首", "帖首匹配分数", "帖首图", "帖首裁剪坐标", "帖首图SHA256",
    "薪资原文", "OCR识别薪资", "薪资匹配状态", "薪资图", "薪资裁剪坐标", "薪资图SHA256",
    "OCR核对说明", "联合状态", "正则与OCR一致分数", "清洗状态", "清洗CSV", "清洗CSV记录号",
    "岗位类别", "岗位归类证据", "办公方式", "薪资下限_USD", "薪资上限_USD", "薪资中点_USD",
    "经验下限_年", "技能", "清洗核对说明", "独立语境复核状态", "语境复核说明", "来源HTML_SHA256",
]
REGEX_LABELS = {
    "post_exists": "来源网页无该帖", "leading_comment": "一级评论定位不一致",
    "timestamp_match": "发帖时间不一致", "title_match": "主题标题不一致",
    "links_and_collection_time_match": "来源链接或采集时间不一致",
    "visible_text_match": "候选正文与来源正文不一致", "regex_words_match": "正则提取词序列不一致",
}
CLEAN_LABELS = {
    "matches_raw_id_url_month_time": "来源ID、链接、月份或时间不一致",
    "category_and_evidence_valid": "岗位或证据不一致", "work_mode_evidence": "办公方式证据缺失",
    "salary_values_match_evidence": "薪资端点、中点或原文不一致", "experience_range_and_evidence": "经验数值或证据不一致",
    "skills_unique_and_evidence": "技能重复或缺少原文证据", "token_count_nonnegative": "词数异常",
    "exact_cleaning_replay": "清洗重跑值不一致",
}


def csv_optional(path):
    return read_csv(path) if path.is_file() else ([], [])


def relative(path, output):
    return Path(os.path.relpath(path, output)).as_posix()


def spreadsheet_text(data):
    # Preserve readable excerpts while preventing formula evaluation in Excel.
    if isinstance(data, str) and data.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + data
    return data


def atomic_csv(path, rows, fields):
    temporary = path.with_suffix(path.suffix + ".tmp")
    try:
        write_csv(temporary, rows, fields)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def augment(path, extras, columns):
    fields, values = csv_optional(path)
    if not fields:
        return
    fields = [*fields, *(column for column in columns if column not in fields)]
    for row in values:
        data = extras.get(row["post_id"], {})
        row.update({column: spreadsheet_text(data.get(column, "")) for column in columns})
    atomic_csv(path, values, fields)


def source_records(archive):
    manifest = json.loads((archive / "capture_manifest.json").read_text(encoding="utf-8"))
    sources = {}
    for request in manifest["requests"]:
        if request["status"] != "OK":
            continue
        html = (archive / request["html_file"]).resolve()
        if not html.is_relative_to(archive.resolve()):
            raise ValueError("Archive source path points outside the capture")
        body = html.read_bytes()
        if digest(body) != request["html_sha256"]:
            raise ValueError(f"Archive source checksum differs: {request['month']}")
        _, posts = page_posts(body.decode(request["encoding"]))
        sources[request["month"]] = (request, html, posts)
    return sources


def provenance(row, raw_number, archive, output, sources):
    post_id = row["post_id"]
    source = sources.get(row["thread_month"])
    request, html, posts = source if source else ({}, None, {})
    stamp, body = posts.get(post_id, ("", ""))
    return {
        "source_topic_url": request.get("url", row["thread_url"]),
        "source_html_file": relative(html, output) if html else "",
        "source_post_selector": f'tr[id="{post_id}"]' if body else "",
        "source_html_sha256": request.get("html_sha256", ""),
        "source_capture_utc": request.get("captured_at_utc", row["collected_at_utc"]),
        "source_posted_utc": stamp,
        "raw_csv_file": relative(archive / "raw_data.csv", output),
        "raw_csv_record": raw_number,
        "source_excerpt": visible_text(body)[:HEADER_CHARS],
        "raw_excerpt": visible_text(row["html_body"])[:HEADER_CHARS],
    }


def checkbox_failures(row, fields):
    return "、".join(label for key, label in fields.items() if str(row.get(key)).lower() == "false")


def verify_notes(regex, ocr, combined, checked, context, risk):
    regex_notes = ("来源定位、时间、正文和词序列一致" if regex.get("regex_status") == "PASS" else
                   checkbox_failures(regex, REGEX_LABELS) or "来源未能验证，详见测试日志")
    if ocr.get("ocr_status") == "PASS":
        ocr_notes = f"帖首相似度 {ocr['ocr_header_score']}"
        if ocr.get("expected_salary_evidence"):
            ocr_notes += "，薪资金额匹配"
    else:
        reasons = []
        if not ocr.get("header_screenshot"):
            reasons.append("缺帖首截图")
        elif float(ocr.get("ocr_header_score") or 0.0) < HEADER_SCORE:
            reasons.append(f"帖首相似度只有 {ocr['ocr_header_score']}")
        if ocr.get("expected_salary_evidence") and not ocr.get("salary_screenshot"):
            reasons.append("缺薪资截图")
        elif str(ocr.get("salary_evidence_match")).lower() == "false":
            reasons.append("OCR 薪资金额与证据不一致")
        ocr_notes = "、".join(reasons) or "OCR 需复核，详见测试日志"
    clean_notes = ("来源、字段证据和数值检查通过" if checked.get("status") == "PASS" else
                   checkbox_failures(checked, CLEAN_LABELS) or "该帖未生成清洗核验记录")
    context_notes = context.get("review_basis") or risk.get("suspected_issue", "")
    context_status = context.get("status") or ("待人工核对" if risk else "未触发")
    issues = []
    if regex.get("regex_status") != "PASS":
        issues.append(regex_notes)
    if ocr.get("ocr_status") != "PASS":
        issues.append(ocr_notes)
    if combined.get("combined_status") != "PASS":
        score = combined.get("regex_ocr_agreement_score")
        issues.append(f"联合核对待复核，正则与 OCR 一致分数 {score}" if score else "联合核对证据不全")
    if checked and checked.get("status") != "PASS":
        issues.append(clean_notes)
    if context_status.startswith("REVIEW") or context_status == "待人工核对":
        issues.append(context_notes)
    conclusion = "待复核" if issues else "通过" if checked else "原始通过，未纳入清洗"
    return conclusion, "。".join(filter(None, issues)), regex_notes, ocr_notes, clean_notes, context_status, context_notes


def ledger_row(raw, source, regex, ocr, combined, cleaned, notes):
    conclusion, issues, regex_notes, ocr_notes, clean_notes, context_status, context_notes = notes
    salary_check = {"true": "金额匹配", "false": "金额不一致"}.get(
        str(ocr.get("salary_evidence_match")).lower(), ""
    )
    fields = {
        "帖子ID": raw["post_id"], "主题月份": raw["thread_month"],
        "逐条结论": conclusion, "差异或风险说明": issues,
        "原帖链接": raw["post_url"], "来源主题链接": source["source_topic_url"],
        "来源HTML文件": source["source_html_file"], "来源定位": source["source_post_selector"],
        "发帖时间_UTC": raw["posted_at_utc"], "网页发帖时间_UTC": source["source_posted_utc"],
        "采集时间_UTC": source["source_capture_utc"],
        "原始CSV": source["raw_csv_file"], "原始CSV记录号": source["raw_csv_record"],
        "正则状态": regex.get("regex_status", "UNVERIFIED"),
        "来源原文片段": source["source_excerpt"], "CSV原文片段": source["raw_excerpt"],
        "正则核对说明": regex_notes, "来源正文SHA256": regex.get("regex_text_sha256", ""),
        "CSV正文SHA256": regex.get("expected_text_sha256", ""),
        "OCR状态": ocr.get("ocr_status", "UNVERIFIED"), "OCR识别帖首": ocr.get("ocr_header", ""),
        "帖首匹配分数": ocr.get("ocr_header_score", ""), "帖首图": ocr.get("header_screenshot", ""),
        "帖首裁剪坐标": ocr.get("header_box", ""), "帖首图SHA256": ocr.get("header_screenshot_sha256", ""),
        "薪资原文": ocr.get("expected_salary_evidence", ""), "OCR识别薪资": ocr.get("ocr_salary", ""),
        "薪资匹配状态": salary_check, "薪资图": ocr.get("salary_screenshot", ""),
        "薪资裁剪坐标": ocr.get("salary_box", ""), "薪资图SHA256": ocr.get("salary_screenshot_sha256", ""),
        "OCR核对说明": ocr_notes, "联合状态": combined.get("combined_status", "UNVERIFIED"),
        "正则与OCR一致分数": combined.get("regex_ocr_agreement_score", ""),
        "清洗状态": cleaned.get("status", "未纳入"),
        "清洗CSV": cleaned.get("clean_csv_file", ""), "清洗CSV记录号": cleaned.get("clean_csv_record", ""),
        "岗位类别": cleaned.get("category", ""), "岗位归类证据": cleaned.get("category_evidence", ""),
        "办公方式": cleaned.get("work_mode", ""), "薪资下限_USD": cleaned.get("salary_low_usd", ""),
        "薪资上限_USD": cleaned.get("salary_high_usd", ""), "薪资中点_USD": cleaned.get("salary_mid_usd", ""),
        "经验下限_年": cleaned.get("experience_min_years", ""), "技能": cleaned.get("skills", ""),
        "清洗核对说明": clean_notes, "独立语境复核状态": context_status, "语境复核说明": context_notes,
        "来源HTML_SHA256": source["source_html_sha256"],
    }
    return {field: spreadsheet_text(value) for field, value in fields.items()}


def by_id(path):
    return {row["post_id"]: row for row in csv_optional(path)[1]}


def write_trace(archive, output):
    _, raw = read_csv(archive / "raw_data.csv")
    sources = source_records(archive)
    regex = by_id(output / "regex_checks.csv")
    ocr = by_id(output / "ocr_checks.csv")
    combined = by_id(output / "combined_checks.csv")
    clean = by_id(output / "clean_checks.csv")
    context = by_id(output / "source_context_checks.csv")
    risks = by_id(output / "salary_risk_flags.csv")
    clean_path = output / "clean_data.csv"
    stored_clean = {row["post_id"]: {**row, "clean_csv_file": clean_path.name, "clean_csv_record": n}
                    for n, row in enumerate(csv_optional(clean_path)[1], start=2)}
    regions_path = output / "ocr_regions.json"
    regions = json.loads(regions_path.read_text(encoding="utf-8")) if regions_path.is_file() else []
    region_index = {(row["post_id"], row["kind"]): row for row in regions}
    image_hashes = {}
    result, shared = [], {}
    for number, row in enumerate(raw, start=2):
        post = row["post_id"]
        source = provenance(row, number, archive, output, sources)
        reg, optical, jointly, checked = (index.get(post, {}) for index in (regex, ocr, combined, clean))
        if not checked and (not clean_path.exists() or post in stored_clean):
            checked = {"status": "UNVERIFIED"}
        for kind in ("header", "salary"):
            entry = region_index.get((post, kind), {})
            image = entry.get("screenshot")
            if image and image not in image_hashes:
                saved = (output / image).resolve()
                if not saved.is_relative_to(output.resolve()):
                    raise ValueError("OCR screenshot path points outside the result")
                image_hashes[image] = entry.get("screenshot_sha256") or digest(saved.read_bytes())
            optical[kind + "_source_excerpt"] = entry.get("source_excerpt", "")
            optical[kind + "_screenshot_sha256"] = image_hashes.get(image, "")
        notes = verify_notes(reg, optical, jointly, checked, context.get(post, {}), risks.get(post, {}))
        _, _, regex_notes, ocr_notes, clean_notes, context_status, context_notes = notes
        optical["ocr_explanation"] = ocr_notes
        cleaned = {**stored_clean.get(post, {}), **checked, "context_status": context_status,
                   "context_explanation": context_notes, "clean_explanation": clean_notes}
        result.append(ledger_row(row, source, reg, optical, jointly, cleaned, notes))
        shared[post] = {**source, **optical, **cleaned, "regex_explanation": regex_notes,
                        "regex_header": reg.get("regex_header", "")}
    atomic_csv(output / LEDGER, result, LEDGER_FIELDS)
    augment(output / "regex_checks.csv", shared, [*SOURCE_FIELDS, "regex_explanation"])
    augment(output / "ocr_checks.csv", shared, [*SOURCE_FIELDS, *OCR_EVIDENCE_FIELDS])
    augment(output / "combined_checks.csv", shared, [*SOURCE_FIELDS, "regex_header", "ocr_header",
        "header_screenshot", "header_box", "header_screenshot_sha256", "ocr_explanation"])
    augment(output / "clean_checks.csv", shared, [*SOURCE_FIELDS, *CLEAN_FIELDS])
    return {"file": LEDGER, "rows": len(result), "outcomes": dict(Counter(r["逐条结论"] for r in result))}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--results", type=Path)
    args = parser.parse_args()
    archive = args.archive.resolve()
    output = (args.results or archive).resolve()
    print(json.dumps(write_trace(archive, output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
