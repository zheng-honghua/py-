"""Run regex, screenshot OCR, combined and cleaned checks on a saved crawl."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from io import StringIO
import json
import logging
from pathlib import Path
import re

from capture_ocr import HEADER_SCORE, header_reference, header_score, recognize_sources, salary_match
from trace_capture import LEDGER, write_trace
from verify_accuracy import check_summary, independent_stats, pipeline, review_labels, row_audit, rule_tests, salary_risk_scan
from verify_sources import HN, RAW_FIELDS, THREADS, digest, page_posts, read_csv, result_directory, utc_now
from verify_sources import visible_text, write_csv, write_json
from analyze import summarize

ROW_TAG = re.compile(
    r"""<tr\b(?=[^>]*\bclass\s*=\s*["'][^"']*\bcomtr\b[^"']*["'])"""
    r"""(?=[^>]*\bid\s*=\s*["'](?P<post_id>\d+)["'])[^>]*>""", re.I
)
INDENT_ZERO = re.compile(r"""\bindent\s*=\s*(?:"0"|'0'|0(?=\s|>))""", re.I)
STORY_AUTHOR = re.compile(r"""<a\b[^>]*href\s*=\s*["']user\?id=whoishiring["'][^>]*>\s*whoishiring\s*</a>""", re.I)
AGE = re.compile(
    r"""<span\b[^>]*\bclass\s*=\s*["']age["'][^>]*\btitle\s*=\s*["']"""
    r"""(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})""", re.I
)
WORDS = re.compile(r"\w+(?:[+#.-]\w+)*")
REGEX_FIELDS = ["month", "post_id", "post_url", "post_exists", "leading_comment", "timestamp_match",
                "title_match", "links_and_collection_time_match", "visible_text_match", "expected_text_sha256",
                "regex_words_match", "regex_word_count", "regex_text_sha256", "regex_header", "regex_status"]
OCR_FIELDS = ["month", "post_id", "post_url", "expected_header", "ocr_header", "ocr_header_score",
              "header_screenshot", "header_box", "header_confidence", "expected_salary_evidence",
              "ocr_salary", "salary_screenshot", "salary_box", "salary_confidence",
              "salary_evidence_match", "ocr_status"]
COMBINED_FIELDS = ["month", "post_id", "post_url", "regex_status", "ocr_status",
                   "regex_ocr_agreement_score", "combined_status"]


def metadata_by_regex(html):
    found = list(ROW_TAG.finditer(html))
    result = {}
    for i, match in enumerate(found):
        end = found[i+1].start() if i+1 < len(found) else len(html)
        segment = html[match.end():end]
        stamp = AGE.search(segment)
        if match["post_id"] in result:
            raise ValueError(f"Duplicate comment ID in archived HTML: {match['post_id']}")
        result[match["post_id"]] = (bool(INDENT_ZERO.search(segment)), stamp[1] if stamp else "")
    return result


def link_matches(row, request):
    return (row["thread_id"] == request["thread_id"] and row["thread_url"] == request["url"]
            and row["post_url"] == HN + row["post_id"]
            and row["collected_at_utc"] == request["captured_at_utc"])


def regex_month(html, request, rows):
    title, visible = page_posts(html)
    facts = metadata_by_regex(html)
    accepted = {row["post_id"] for row in rows}
    expected_story = THREADS[request["month"]]
    correct_title = title == f"Ask HN: Who is hiring? ({expected_story[1]}) | Hacker News"
    before_comments = ROW_TAG.split(html, maxsplit=1)[0]
    publisher_match = bool(STORY_AUTHOR.search(before_comments))
    coverage = ({
        "month": request["month"], "thread_url": request["url"],
        "publisher_match": publisher_match, "source_title_match": correct_title,
        "visible_post_ids_match": accepted == set(visible), "source_rows": len(visible),
        "candidate_rows": len(rows), "source_html_sha256": request["html_sha256"],
    })
    output = []
    for row in rows:
        post_id = row["post_id"]
        source = visible.get(post_id)
        leading, time = facts.get(post_id, (False, ""))
        want = visible_text(row["html_body"])
        actual = visible_text(source[1]) if source else ""
        tokens = WORDS.findall(actual)
        result = {
            "post_exists": bool(source), "leading_comment": leading,
            "timestamp_match": bool(source and time == source[0] == row["posted_at_utc"]),
            "title_match": correct_title and row["thread_title"] == title,
            "links_and_collection_time_match": link_matches(row, request),
            "visible_text_match": bool(want and want == actual),
            "regex_words_match": bool(tokens and WORDS.findall(want) == tokens),
        }
        passed = all(result.values()) and publisher_match
        output.append({"month": row["thread_month"], "post_id": post_id, "post_url": row["post_url"],
                       **result, "expected_text_sha256": digest(want), "regex_text_sha256": digest(actual),
                       "regex_word_count": len(tokens), "regex_header": header_reference(actual),
                       "regex_status": "PASS" if passed else "FAIL"})
    return output, coverage


def artifact_inputs(archive, manifest, rows):
    requests = {}
    for event in manifest["requests"]:
        if event["status"] == "OK":
            if event["month"] in requests:
                raise ValueError(f"Duplicate successful source event: {event['month']}")
            requests[event["month"]] = event
    by_month = defaultdict(list)
    for row in rows:
        by_month[row["thread_month"]].append(row)
    sources = {}
    integrity = {}
    for month, event in requests.items():
        if month not in THREADS or event["url"] != HN + THREADS[month][0]:
            raise ValueError(f"Unexpected source identity for {month}")
        file = (archive / event["html_file"]).resolve()
        if not file.is_relative_to(archive.resolve()):
            raise ValueError("Source path points outside the capture archive")
        body = file.read_bytes()
        if digest(body) != event["html_sha256"]:
            raise ValueError(f"Source HTML checksum differs for {month}")
        sources[month] = body.decode(event["encoding"])
        integrity[month] = len(by_month[month]) == event["rows"]
    return requests, sources, by_month, integrity


def cleaned_checks(raw_path, raw, output):
    data, counts = pipeline.clean([raw_path])
    target = output / "clean_data.csv"
    data.to_csv(target, index=False, encoding="utf-8-sig")
    _, rows = read_csv(target)
    expected_text = data.to_csv(index=False)
    expected = {row["post_id"]: row for row in csv.DictReader(StringIO(expected_text))}
    raw_by_id = {row["post_id"]: row for row in raw}
    clean_by_id = {row["post_id"]: row for row in rows}
    checks = row_audit(rows, raw_by_id, expected)
    all_clean = (all(row["status"] == "PASS" for row in checks) and
                 set(clean_by_id) == set(expected) and len(rows) == len(clean_by_id) == counts["clean_rows"])
    metrics = independent_stats(rows)
    produced = json.loads(json.dumps(summarize(data), ensure_ascii=False, allow_nan=False))
    statistics_error = None
    try:
        check_summary(metrics, produced)
    except AssertionError as exc:
        statistics_error = str(exc)
    labels = review_labels(raw_by_id, clean_by_id)
    risks = salary_risk_scan(raw_by_id, rows)
    rules = rule_tests()
    write_json(output / "cleaning_audit.json", dict(counts))
    write_json(output / "independent_eda.json", metrics)
    write_json(output / "pipeline_eda.json", produced)
    write_json(output / "cleaning_rule_tests.json", rules)
    write_csv(output / "clean_checks.csv", checks, list(checks[0]))
    write_csv(output / "salary_risk_flags.csv", risks,
              ["post_id", "post_url", "recorded_salary_mid_usd", "suspected_issue"])
    if labels:
        write_csv(output / "source_context_checks.csv", labels, list(labels[0]))
    policy_risk = [row["case"] for row in rules if row["status"] != "PASS"]
    context_risk = sum(row["status"].startswith("REVIEW") for row in labels)
    return clean_by_id, {
        "status": "PASS" if all_clean and not statistics_error else "FAIL", "rows": len(rows),
        "row_outcomes": dict(Counter(row["status"] for row in checks)),
        "clean_data_sha256": digest(target.read_bytes()),
        "separate_context_status": "REVIEW" if policy_risk or risks or context_risk else "PASS",
        "boundary_test_failures": policy_risk, "salary_context_flags": len(risks),
        "reviewed_post_context_differences": context_risk,
        "statistics_error": statistics_error,
    }


def ocr_records(raw, clean_by_id, records):
    results = []
    for row in raw:
        post_id = row["post_id"]
        head = records.get((post_id, "header"), {})
        pay = records.get((post_id, "salary"), {})
        reference = header_reference(visible_text(row["html_body"]))
        observed = head.get("ocr_text", "")
        similarity = header_score(reference, observed)
        evidence = clean_by_id.get(post_id, {}).get("salary_evidence", "")
        salary_text = pay.get("ocr_text", "")
        pay_ok = salary_match(evidence, salary_text) if evidence else None
        if not head or (evidence and not pay):
            status = "UNVERIFIED"
        else:
            text_ok = similarity >= HEADER_SCORE if len(reference) >= 10 else similarity == 1.0
            status = "PASS" if text_ok and pay_ok is not False else "REVIEW"
        results.append({
            "month": row["thread_month"], "post_id": post_id, "post_url": row["post_url"],
            "expected_header": reference, "ocr_header": observed, "ocr_header_score": round(similarity, 4),
            "header_screenshot": head.get("screenshot", ""), "header_box": head.get("box", ""),
            "header_confidence": head.get("confidence", ""), "expected_salary_evidence": evidence,
            "ocr_salary": salary_text, "salary_screenshot": pay.get("screenshot", ""),
            "salary_box": pay.get("box", ""), "salary_confidence": pay.get("confidence", ""),
            "salary_evidence_match": pay_ok, "ocr_status": status,
        })
    return results


def combine(regex, ocr):
    by_id = {row["post_id"]: row for row in regex}
    merged = []
    for row in ocr:
        other = by_id.get(row["post_id"], {})
        r_status, o_status = other.get("regex_status", "UNVERIFIED"), row["ocr_status"]
        reference = other.get("regex_header", "")
        agreement = header_score(reference, row["ocr_header"])
        agreed = agreement >= HEADER_SCORE if len(reference) >= 10 else agreement == 1.0
        status = "PASS" if r_status == o_status == "PASS" and agreed else "FAIL" if r_status == "FAIL" else "REVIEW"
        merged.append({"month": row["month"], "post_id": row["post_id"], "post_url": row["post_url"],
                       "regex_status": r_status, "ocr_status": o_status,
                       "regex_ocr_agreement_score": round(agreement, 4) if reference else "",
                       "combined_status": status})
    return merged


def verify(archive, output, log):
    manifest = json.loads((archive / "capture_manifest.json").read_text(encoding="utf-8"))
    raw_path = archive / "raw_data.csv"
    fields, raw = read_csv(raw_path)
    if fields != RAW_FIELDS:
        raise ValueError("Unexpected CSV header")
    raw_hash = digest(raw_path.read_bytes())
    requests, sources, by_month, integrity = artifact_inputs(archive, manifest, raw)
    regex, source_summary = [], []
    for month, html in sources.items():
        cases, coverage = regex_month(html, requests[month], by_month[month])
        regex.extend(cases)
        source_summary.append(coverage)
        log.info("REGEX %s: %s", month, dict(Counter(row["regex_status"] for row in cases)))
    write_csv(output / "regex_checks.csv", regex, REGEX_FIELDS)
    errors = {}
    try:
        clean_by_id, clean_result = cleaned_checks(raw_path, raw, output)
    except Exception as exc:
        log.exception("Cleaned data validation failed")
        errors["cleaning"] = str(exc)
        clean_by_id, clean_result = {}, {"status": "FAIL", "rows": 0}
    records, engine = {}, {}
    if sources:
        try:
            records, engine = recognize_sources(sources, by_month, clean_by_id, output, log)
        except Exception as exc:
            log.exception("OCR could not complete")
            errors["ocr"] = str(exc)
    write_json(output / "ocr_regions.json", list(records.values()))
    ocr = ocr_records(raw, clean_by_id, records)
    combined = combine(regex, ocr)
    write_csv(output / "ocr_checks.csv", ocr, OCR_FIELDS)
    write_csv(output / "combined_checks.csv", combined, COMBINED_FIELDS)
    trace_summary = write_trace(archive, output)
    raw_integrity = (
        len(raw) == len({row["post_id"] for row in raw}) == manifest["raw_rows"]
        and raw_hash == manifest["raw_sha256"]
        and set(by_month) == set(sources) == set(manifest["months_requested"])
        and all(integrity.values())
        and all(item["visible_post_ids_match"] and item["source_title_match"] and item["publisher_match"]
                for item in source_summary)
    )
    regex_counts = Counter(row["regex_status"] for row in regex)
    ocr_counts = Counter(row["ocr_status"] for row in ocr)
    combined_counts = Counter(row["combined_status"] for row in combined)
    passed = (manifest["collection_status"] == "PASS" and raw_integrity and bool(raw)
              and regex_counts["PASS"] == ocr_counts["PASS"] == combined_counts["PASS"] == len(raw)
              and clean_result["status"] == "PASS" and not errors and not engine.get("errors"))
    summary = {
        "status": "PASS" if passed else "REVIEW", "completed_at_utc": utc_now(),
        "capture_manifest_sha256": digest((archive / "capture_manifest.json").read_bytes()),
        "raw_sha256": raw_hash, "raw_records": len(raw), "raw_integrity_passed": raw_integrity,
        "collection_status": manifest["collection_status"], "sources": source_summary,
        "regex": dict(regex_counts), "ocr": dict(ocr_counts), "combined": dict(combined_counts),
        "ocr_salary_regions_expected": sum(bool(row["expected_salary_evidence"]) for row in ocr),
        "ocr_salary_regions_matched": sum(row["salary_evidence_match"] is True for row in ocr),
        "cleaned": clean_result, "ocr_engine": engine, "errors": errors,
        "trace": trace_summary,
    }
    write_json(output / "test_summary.json", summary)
    log.info("Result %s | regex %s | OCR %s | combined %s | clean %s",
             summary["status"], dict(regex_counts), dict(ocr_counts), dict(combined_counts), clean_result["status"])
    return passed


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="existing crawl archive containing source HTML and a candidate CSV")
    parser.add_argument("--primary", action="store_true",
                        help="write the first check beside the sources and raw CSV")
    args = parser.parse_args()
    archive = args.archive.resolve()
    if not (archive / "capture_manifest.json").is_file():
        parser.error("Expected an existing capture archive")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    if args.primary:
        if any((archive / name).exists() for name in (LEDGER, "test_summary.json", "test_process.log")):
            parser.error("Primary results already exist. Re-run without --primary to retain both runs.")
        output = archive
    else:
        output = result_directory("capture-check", archive / "tests" / stamp)
    log = logging.getLogger("capture_audit")
    log.setLevel(logging.INFO)
    log.handlers = [logging.StreamHandler(), logging.FileHandler(output/"test_process.log", encoding="utf-8")]
    for handler in log.handlers:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.info("Test run: %s", output)
    try:
        passed = verify(archive, output, log)
    except Exception as exc:
        log.exception("Capture validation failed")
        write_json(output / "test_summary.json", {"status": "FAIL", "completed_at_utc": utc_now(), "error": str(exc)})
        return 1
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
