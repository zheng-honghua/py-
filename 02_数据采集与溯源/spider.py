"""Collect visible first-level hiring posts, preserving the HTML body."""
from argparse import ArgumentParser
import csv
from datetime import datetime, timezone
import hashlib
import logging
from pathlib import Path
from time import monotonic, sleep

from bs4 import BeautifulSoup
import requests

HERE = Path(__file__).resolve().parent
BASE = "https://news.ycombinator.com/item?id="
THREADS = {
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


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "raw_data.csv")
    parser.add_argument("--interval", type=float, default=30)
    parser.add_argument("--months", nargs="+", choices=THREADS, default=list(THREADS))
    parser.add_argument("--minimum", type=int, default=1000)
    args = parser.parse_args()
    if args.interval < 30:
        parser.error("HN robots.txt declares a 30-second crawl delay")
    log_path = args.output.with_suffix(".log")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s",
                        handlers=[logging.FileHandler(log_path, mode="w", encoding="utf-8"),
                                  logging.StreamHandler()])
    rows = []
    next_request = 0.0
    with requests.Session() as session:
        session.headers["User-Agent"] = requests.utils.default_user_agent()
        for month in dict.fromkeys(args.months):
            thread_id = THREADS[month]
            for attempt in range(1, 3):
                sleep(max(0, next_request - monotonic()))
                next_request = monotonic() + args.interval
                try:
                    response = session.get(BASE + thread_id, timeout=25)
                    response.raise_for_status()
                    collected_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    records = parse_page(response.text, month, thread_id, collected_at)
                    rows.extend(records)
                    logging.info("%s %s %s %s posts, HTML SHA-256 %s", collected_at,
                                 month, thread_id, len(records),
                                 hashlib.sha256(response.content).hexdigest())
                    break
                except (requests.RequestException, ValueError) as exc:
                    logging.warning("%s attempt %s: %s", month, attempt, exc)
                    if getattr(getattr(exc, "response", None), "status_code", None) in {403, 429}:
                        raise SystemExit("Access limited by source. Wait before collecting again.") from exc
            else:
                raise SystemExit(f"Collection incomplete: {month}. Existing CSV preserved.")
    if len({row["post_id"] for row in rows}) < args.minimum:
        raise SystemExit(f"Only {len(rows)} posts. Existing CSV preserved.")
    write_csv(args.output, rows)
    logging.info("%s rows written, CSV SHA-256 %s", len(rows),
                 hashlib.sha256(args.output.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
