"""Rebuild the offline dashboard from the included verified batch."""
from argparse import ArgumentParser
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
AUDIT = ROOT / "03_数据清洗与分析" / "数据验证"
CONFIG = ROOT / "05_HTML前端与联调" / "verified_batch.json"
SPIDER = ROOT / "02_数据采集与溯源" / "spider.py"
CHARTS = ROOT / "04_Pyecharts图表" / "charts.py"


def run(script, *args, check=True):
    print(f"▶ {script.relative_to(ROOT)}", flush=True)
    return subprocess.run([sys.executable, str(script), *map(str, args)], cwd=ROOT, check=check)


def refresh():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    previous = ROOT / config["batch"]
    regional = previous / config["regional_archive"]
    manifest = json.loads((previous / "capture_manifest.json").read_text(encoding="utf-8"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = AUDIT / "results" / f"{stamp}-expanded-hn-capture"
    capture = run(SPIDER, "--archive", target, "--months", *manifest["months_requested"],
                  "--minimum", manifest["minimum_records"], "--archive-only", check=False)
    summary_file = target / "test_summary.json"
    if capture.returncode and (not summary_file.is_file() or
                               json.loads(summary_file.read_text(encoding="utf-8"))["status"] != "REVIEW"):
        capture.check_returncode()
    run(AUDIT / "build_verified_dataset.py", target, regional)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true", help="refresh and verify the Hacker News source snapshots")
    args = parser.parse_args()
    if CONFIG.exists():
        if args.collect:
            refresh()
    else:
        if args.collect:
            run(SPIDER)
        run(ROOT / "03_数据清洗与分析" / "clean.py")
        run(ROOT / "03_数据清洗与分析" / "analyze.py")
    run(CHARTS)
    print(f"Dashboard: {(ROOT / 'index.html').as_uri()}")


if __name__ == "__main__":
    main()
