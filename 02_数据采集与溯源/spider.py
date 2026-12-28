"""Collect visible first-level hiring posts, preserving the HTML body."""
from argparse import ArgumentParser
import csv
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import NamedTemporaryFile
from time import monotonic, sleep

from bs4 import BeautifulSoup
import requests

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent / "03_数据清洗与分析" / "数据验证"
BASE = "https://news.ycombinator.com/item?id="
THREADS = {
    "2025-06": "44159528",
    "2025-07": "44434576",
    "2025-08": "44757794",
    "2025-09": "45093192",
    "2025-10": "45438503",
    "2025-11": "45800465",
    "2025-12": "46108941",
    "2026-01": "46466074",
    "2026-02": "46857488",
    "2026-03": "47219668",
    "2026-04": "47601859",
    "2026-11": "50338728",
    "2026-12": "50716606",
    "2026-05": "47975571", "2026-06": "48357725", "2026-07": "48747976",
    "2026-08": "49156683", "2026-09": "49522897", "2026-10": "49922569",
}
FIELDS = ["thread_month", "thread_id", "thread_title", "thread_url", "post_id",
          "post_url", "posted_at_utc", "html_body", "collected_at_utc"]


def parse_page(html, month, thread_id, collected_at):
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else ""
    month_title = datetime.strptime(month, "%Y-%m").strftime("%B %Y")
    if f"Who is hiring? ({month_title})" not in title:
        raise ValueError(f"Unexpected thread title: {title}")
    rows = []
    for post in soup.select("tr.athing.comtr[id]"):
        if not post.select_one("td.ind[indent='0']"):
            continue
        body = post.select_one(".commtext")
        age = post.select_one(".age[title]")
        if not body or not age or not body.get_text(strip=True):
            continue
        rows.append({
            "thread_month": month, "thread_id": thread_id, "thread_title": title,
            "thread_url": BASE + thread_id, "post_id": post["id"],
            "post_url": BASE + post["id"], "posted_at_utc": age["title"].split()[0],
            "html_body": body.decode_contents(formatter="minimal"),
            "collected_at_utc": collected_at,
        })
    if not rows:
        raise ValueError("The thread returned no visible first-level posts")
    return rows


def write_csv(target, rows):
    temporary = target.with_suffix(".tmp")
    with temporary.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(target)


def write_manifest(archive, data):
    (archive / "capture_manifest.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def publish_file(source, target):
    with NamedTemporaryFile(prefix=".capture-", dir=target.parent, delete=False) as stream:
        temporary = Path(stream.name)
        with source.open("rb") as original:
            shutil.copyfileobj(original, stream)
    try:
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "raw_data.csv")
    parser.add_argument("--interval", type=float, default=30)
    parser.add_argument("--months", nargs="+", choices=THREADS, default=[month for month in THREADS if "2026-05" <= month <= "2026-10"])
    parser.add_argument("--minimum", type=int, default=1000)
    parser.add_argument("--archive", type=Path, help="new directory for source snapshots and all test evidence")
    parser.add_argument("--reuse", type=Path, help="include hash-verified HTML from a previous capture")
    parser.add_argument("--archive-only", action="store_true", help="retain the batch without replacing the default CSV")
    args = parser.parse_args()
    if args.interval < 30:
        parser.error("HN robots.txt declares a 30-second crawl delay")
    if args.minimum < 1:
        parser.error("--minimum must be positive")
    reused = {}
    if args.reuse:
        previous = json.loads((args.reuse / "capture_manifest.json").read_text(encoding="utf-8"))
        reused = {event["month"]: event for event in previous["requests"] if event["status"] == "OK"}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    archive = args.archive or AUDIT / "results" / f"{stamp}-capture"
    archive.mkdir(parents=True, exist_ok=False)
    (archive / "sources").mkdir()
    log_path = archive / "raw_data.log"
    manifest = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "interval_seconds": args.interval,
        "months_requested": list(dict.fromkeys(args.months)),
        "minimum_records": args.minimum,
        "collection_status": "IN_PROGRESS",
        "requests": [],
    }
    write_manifest(archive, manifest)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s",
                        handlers=[logging.FileHandler(log_path, mode="w", encoding="utf-8"),
                                  logging.StreamHandler()])
    logging.info("Source and audit archive: %s", archive)
    rows = []
    next_request = 0.0
    collection_error = None
    with requests.Session() as session:
        session.headers["User-Agent"] = requests.utils.default_user_agent()
        for month in dict.fromkeys(args.months):
            thread_id = THREADS[month]
            if month in reused:
                event = reused[month].copy()
                relative = Path("sources") / f"{month}-reused.html"
                original = (args.reuse / event["html_file"]).read_bytes()
                if (event["thread_id"] != thread_id or
                        hashlib.sha256(original).hexdigest() != event["html_sha256"]):
                    raise ValueError(f"Reused source failed integrity check: {month}")
                (archive / relative).write_bytes(original)
                event.update({"html_file": relative.as_posix(), "reused_from_batch": args.reuse.name})
                records = parse_page(original.decode(event["encoding"]), month, thread_id, event["captured_at_utc"])
                rows.extend(records)
                manifest["requests"].append(event)
                write_manifest(archive, manifest)
                logging.info("%s %s reused from %s (%s posts)", month, thread_id, args.reuse.name, len(records))
                continue
            for attempt in (1, 2):
                sleep(max(0, next_request - monotonic()))
                next_request = monotonic() + args.interval
                started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
                url = BASE + thread_id
                request = {"month": month, "thread_id": thread_id, "url": url, "attempt": attempt,
                           "requested_at_utc": started_at, "status": "ERROR"}
                try:
                    response = session.get(url, timeout=25, allow_redirects=False)
                    collected_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    html_path = archive / "sources" / f"{month}-attempt-{attempt}.html"
                    html_path.write_bytes(response.content)
                    request.update({
                        "http_status": response.status_code, "captured_at_utc": collected_at,
                        "html_file": html_path.relative_to(archive).as_posix(),
                        "html_sha256": hashlib.sha256(response.content).hexdigest(),
                        "content_type": response.headers.get("Content-Type", ""),
                        "encoding": response.encoding or "utf-8",
                    })
                    if response.status_code != 200:
                        raise ValueError(f"HTTP {response.status_code}")
                    records = parse_page(response.text, month, thread_id, collected_at)
                    rows.extend(records)
                    request.update({"status": "OK", "rows": len(records)})
                    logging.info("%s %s %s %s posts, HTML SHA-256 %s", collected_at,
                                 month, thread_id, len(records), request["html_sha256"])
                    break
                except (requests.RequestException, ValueError) as exc:
                    request["error"] = str(exc)
                    logging.warning("%s attempt %s: %s", month, attempt, exc)
                    if request.get("http_status") in {403, 429}:
                        break
                finally:
                    manifest["requests"].append(request)
                    write_manifest(archive, manifest)
            if request["status"] != "OK":
                collection_error = f"Collection incomplete: {month}"
                break
    unique_rows = len({row["post_id"] for row in rows})
    if collection_error is None and unique_rows < args.minimum:
        collection_error = f"Only {unique_rows} unique posts, minimum is {args.minimum}"
    candidate = archive / "raw_data.csv"
    write_csv(candidate, rows)
    raw_hash = hashlib.sha256(candidate.read_bytes()).hexdigest()
    logging.info("%s rows written, CSV SHA-256 %s", len(rows), raw_hash)
    manifest.update({
        "collection_status": "FAIL" if collection_error else "PASS",
        "collection_error": collection_error,
        "raw_rows": len(rows), "raw_sha256": raw_hash,
    })
    write_manifest(archive, manifest)
    runner = AUDIT / "verify_capture.py"
    audit_status = subprocess.run(
        [sys.executable, str(runner), str(archive.resolve()), "--primary"], check=False
    ).returncode
    publish_status = {"requested_output": str(args.output), "test_exit_code": audit_status, "status": "ARCHIVED"}
    status_file = archive / "publication.json"
    status_file.write_text(json.dumps(publish_status, indent=2) + "\n", encoding="utf-8")
    if collection_error or audit_status:
        logging.error("Capture requires review. Candidate CSV and evidence: %s", archive)
        return 1
    if args.archive_only:
        return 0
    output_lock = args.output.with_suffix(args.output.suffix + ".publish.lock")
    try:
        with output_lock.open("x", encoding="utf-8") as stream:
            stream.write(str(archive))
    except FileExistsError:
        logging.error("Output is being published by another capture: %s", args.output)
        return 1
    try:
        publish_file(candidate, args.output)
        publish_file(log_path, args.output.with_suffix(".log"))
        publish_status["status"] = "PUBLISHED"
        status_file.write_text(json.dumps(publish_status, indent=2) + "\n", encoding="utf-8")
    finally:
        output_lock.unlink()
    logging.info("Verified capture published to %s", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
