"""Check every raw recruiting post against the public HN thread and official API."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from time import monotonic, sleep
import unicodedata

from bs4 import BeautifulSoup
import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEFAULT_RAW = ROOT / "02_数据采集与溯源" / "raw_data.csv"
HN = "https://news.ycombinator.com/item?id="
API = "https://hacker-news.firebaseio.com/v0/item/"
ROBOTS = "https://news.ycombinator.com/robots.txt"
THREADS = {
    "2025-06": ("44159528", "June 2025"),
    "2025-07": ("44434576", "July 2025"),
    "2025-08": ("44757794", "August 2025"),
    "2025-09": ("45093192", "September 2025"),
    "2025-10": ("45438503", "October 2025"),
    "2025-11": ("45800465", "November 2025"),
    "2025-12": ("46108941", "December 2025"),
    "2026-01": ("46466074", "January 2026"),
    "2026-02": ("46857488", "February 2026"),
    "2026-03": ("47219668", "March 2026"),
    "2026-04": ("47601859", "April 2026"),
    "2026-11": ("50338728", "November 2026"),
    "2026-12": ("50716606", "December 2026"),
    "2026-05": ("47975571", "May 2026"),
    "2026-06": ("48357725", "June 2026"),
    "2026-07": ("48747976", "July 2026"),
    "2026-08": ("49156683", "August 2026"),
    "2026-09": ("49522897", "September 2026"),
    "2026-10": ("49922569", "October 2026"),
}
RAW_FIELDS = ["thread_month", "thread_id", "thread_title", "thread_url", "post_id",
              "post_url", "posted_at_utc", "html_body", "collected_at_utc"]
AUDIT_FIELDS = ["month", "thread_id", "post_id", "post_url", "present_in_html", "api_direct_child",
                "title_match", "utc_time_match", "visible_text_match", "html_body_match",
                "raw_html_sha256", "hn_html_sha256", "status"]


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        return reader.fieldnames, list(reader)


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def result_directory(kind, target):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = target or HERE / "results" / f"{stamp}-{kind}"
    target.mkdir(parents=True, exist_ok=False)
    return target


def digest(value):
    return sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def visible_text(fragment):
    # Compare text independently of tag attributes and equivalent spacing.
    raw = BeautifulSoup(fragment, "html.parser").get_text(" ", strip=True)
    return " ".join(unicodedata.normalize("NFKC", raw).split())


def page_posts(html):
    document = BeautifulSoup(html, "html.parser")
    title = document.title.get_text(strip=True) if document.title else ""
    visible = {}
    for row in document.find_all("tr", class_="comtr"):
        indent = row.find("td", class_="ind")
        content = row.find(class_="commtext")
        timestamp = row.find(class_="age")
        if not row.get("id") or indent is None or indent.get("indent") != "0":
            continue
        if content is None or not content.get_text(strip=True) or timestamp is None or not timestamp.get("title"):
            continue
        post_id = row["id"]
        if post_id in visible:
            raise ValueError(f"Duplicate post ID on HN page: {post_id}")
        visible[post_id] = (timestamp["title"].split()[0], content.decode_contents(formatter="minimal"))
    return title, visible


def fetch(session, url):
    # The check only accepts HTTPS responses from the exact published item URL.
    response = session.get(url, timeout=25, allow_redirects=False)
    if response.status_code != 200:
        raise ValueError(f"HTTP {response.status_code} at {url}")
    return response


def verify(raw_path, session):
    fields, raw = read_csv(raw_path)
    if fields != RAW_FIELDS or not raw or any(not row["post_id"].isdigit() for row in raw):
        raise ValueError("Raw schema or post IDs do not match the source format")
    rows_by_month = defaultdict(list)
    for row in raw:
        rows_by_month[row["thread_month"]].append(row)
    expected_months = {month for month in THREADS if "2026-05" <= month <= "2026-10"}
    if set(rows_by_month) != expected_months:
        raise ValueError("Collected months differ from the independently checked source list")
    raw_hash = digest(raw_path.read_bytes())
    log_text = raw_path.with_suffix(".log").read_text(encoding="utf-8")
    hashes = dict(re.findall(r"(\d{4}-\d{2}) \d+ \d+ posts, HTML SHA-256 ([a-f0-9]{64})", log_text))
    audits, summaries = [], []
    # The two HN hosts provide separate evidence. Only the HTML site declares a crawl delay.
    delay = 30.0
    next_html_request = monotonic()
    robots_error = None
    try:
        robots = fetch(session, ROBOTS)
        raw_delay = re.findall(r"^Crawl-delay:\s*([0-9.]+)", robots.text, re.I | re.M)
        delay = max([delay, *map(float, raw_delay)])
        next_html_request += delay
    except (requests.RequestException, ValueError) as exc:
        robots_error = str(exc)
        next_html_request += delay
    for month in sorted(expected_months):
        thread_id, title_month = THREADS[month]
        records = rows_by_month[month]
        title_prefix = f"Ask HN: Who is hiring? ({title_month})"
        api_url = f"{API}{thread_id}.json"
        page_url = HN + thread_id
        api_ok, title_ok = False, False
        top_level_ids, visible = set(), {}
        errors = {}
        web_hash = api_hash = None
        try:
            response = fetch(session, api_url)
            story = response.json()
            api_ok = (story.get("type") == "story" and str(story.get("id")) == thread_id
                      and story.get("by") == "whoishiring" and story.get("title") == title_prefix)
            top_level_ids = {str(item) for item in story.get("kids", [])}
            api_hash = digest(response.content)
        except (requests.RequestException, ValueError, AttributeError, TypeError) as exc:
            errors["api"] = str(exc)
        sleep(max(0, next_html_request - monotonic()))
        next_html_request = monotonic() + delay
        try:
            response = fetch(session, page_url)
            title, visible = page_posts(response.content)
            title_ok = title == title_prefix + " | Hacker News"
            web_hash = digest(response.content)
        except (requests.RequestException, ValueError) as exc:
            errors["website"] = str(exc)
            title = None

        outcomes = Counter()
        for row in records:
            post_id = row["post_id"]
            source = visible.get(post_id)
            time_match = source is not None and row["posted_at_utc"] == source[0]
            text_match = source is not None and visible_text(row["html_body"]) == visible_text(source[1])
            body_match = source is not None and row["html_body"] == source[1]
            title_match = bool(title_ok and row["thread_title"] == title)
            link_match = (row["thread_id"] == thread_id and row["thread_url"] == page_url
                          and row["post_url"] == HN + post_id)
            api_child = post_id in top_level_ids
            if errors:
                status = "UNVERIFIED"
            elif all((link_match, title_match, api_ok, api_child, time_match, text_match)):
                status = "MATCH" if body_match else "TEXT_MATCH_HTML_DIFFERS"
            else:
                status = "REVIEW"
            outcomes[status] += 1
            audits.append({
                "month": month, "thread_id": thread_id, "post_id": post_id, "post_url": row["post_url"],
                "present_in_html": source is not None, "api_direct_child": api_child, "title_match": title_match,
                "utc_time_match": time_match, "visible_text_match": text_match, "html_body_match": body_match,
                "raw_html_sha256": digest(row["html_body"]),
                "hn_html_sha256": digest(source[1]) if source else "", "status": status,
            })
        summaries.append({
            "month": month, "page_url": page_url, "official_api_url": api_url,
            "verified_at_utc": utc_now(), "web_title_match": title_ok, "official_story_match": api_ok,
            "raw_rows": len(records), "public_top_level_posts": len(visible),
            "public_posts_not_in_original_snapshot": len(set(visible)-{r["post_id"] for r in records}),
            "original_page_sha256_log": hashes.get(month), "checked_page_sha256": web_hash,
            "official_api_response_sha256": api_hash, "outcomes": dict(outcomes), "errors": errors,
        })
        print(f"{month}: {dict(outcomes)}", flush=True)
    counts = Counter(item["status"] for item in audits)
    log_match = re.search(r"(\d+) rows written, CSV SHA-256 ([a-f0-9]{64})", log_text)
    log_ok = bool(log_match and int(log_match[1]) == len(raw) and log_match[2] == raw_hash)
    duplicate_ids = len(raw) - len({r["post_id"] for r in raw})
    status = ("FAIL" if not log_ok or duplicate_ids else
              "REVIEW" if counts["REVIEW"] or counts["UNVERIFIED"] or robots_error else "PASS")
    summary = {
        "status": status, "verified_at_utc": utc_now(), "raw_file_sha256": raw_hash,
        "raw_rows": len(raw), "duplicate_post_ids": duplicate_ids, "raw_hash_and_count_match_log": log_ok,
        "robots_url": ROBOTS, "robot_crawl_delay_seconds_applied": delay, "robots_error": robots_error,
        "api_documentation": "https://github.com/HackerNews/API",
        "outcomes": dict(counts), "months": summaries,
    }
    return audits, summary


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = result_directory("sources", args.output)
    try:
        with requests.Session() as session:
            audits, summary = verify(args.raw, session)
    except (OSError, ValueError) as exc:
        write_json(output / "source_summary.json", {"status": "FAIL", "verified_at_utc": utc_now(), "error": str(exc)})
        print(f"FAIL: {exc}\n{output}")
        return 1
    write_csv(output / "source_rows.csv", audits, AUDIT_FIELDS)
    write_json(output / "source_summary.json", summary)
    print(f"{summary['status']}: {len(audits)} rows\n{output}")
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
