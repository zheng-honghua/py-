"""Resolve flagged thread-page records via the official individual-comment endpoint."""
from argparse import ArgumentParser
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

import requests

from verify_sources import API, DEFAULT_RAW, digest, fetch, read_csv, result_directory, utc_now, visible_text, write_json


def compare(flagged, raw, session):
    post_id = flagged["post_id"]
    url = f"{API}{post_id}.json"
    response = fetch(session, url)
    comment = response.json()
    if not isinstance(comment, dict):
        raise ValueError("HN API no longer exposes this individual comment")
    expected_time = datetime.fromisoformat(raw["posted_at_utc"]).replace(tzinfo=timezone.utc)
    observed_time = datetime.fromtimestamp(comment["time"], timezone.utc)
    membership_matches = (str(comment.get("id")) == post_id and comment.get("type") == "comment"
                          and str(comment.get("parent")) == raw["thread_id"])
    old = visible_text(raw["html_body"]).split()
    new = visible_text(comment.get("text") or "").split()
    changes = Counter()
    for action, start_old, end_old, start_new, end_new in SequenceMatcher(
            None, old, new, autojunk=False).get_opcodes():
        if action != "equal":
            changes["removed_words"] += end_old - start_old
            changes["added_words"] += end_new - start_new
    verified = membership_matches and observed_time == expected_time
    return {
        "post_id": post_id, "post_url": flagged["post_url"], "official_comment_api": url,
        "matches_story_parent_and_type": membership_matches, "matches_posted_at_utc": observed_time == expected_time,
        "current_text_matches_historical_snapshot": old == new,
        "current_visible_text_sha256": digest(" ".join(new)),
        "historical_visible_text_sha256": digest(" ".join(old)),
        "change_word_counts": dict(changes),
        "status": "EXACT_MATCH" if verified and old == new else
                  "SOURCE_VERIFIED_TEXT_DIFFERS" if verified and new else "REVIEW",
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source_rows", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = result_directory("source-differences", args.output)
    _, snapshot = read_csv(DEFAULT_RAW)
    raw = {row["post_id"]: row for row in snapshot}
    _, audited = read_csv(args.source_rows)
    cases = []
    with requests.Session() as session:
        for flagged in audited:
            if flagged["status"] not in {"REVIEW", "UNVERIFIED", "TEXT_MATCH_HTML_DIFFERS"}:
                continue
            try:
                cases.append(compare(flagged, raw[flagged["post_id"]], session))
            except (KeyError, ValueError, TypeError, requests.RequestException) as exc:
                cases.append({"post_id": flagged["post_id"], "status": "UNVERIFIED", "error": str(exc)})
    summary = {"verified_at_utc": utc_now(), "raw_file_sha256": digest(DEFAULT_RAW.read_bytes()),
               "upstream_source_rows_sha256": digest(args.source_rows.read_bytes()), "outcomes":
                   dict(Counter(case["status"] for case in cases)), "records": cases}
    write_json(output/"source_differences.json", summary)
    print(f"{summary['outcomes']}\n{output}")
    return int(any(case["status"] != "EXACT_MATCH" for case in cases))


if __name__ == "__main__":
    raise SystemExit(main())
