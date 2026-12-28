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
WEB = ROOT / "05_HTML前端与联调" / "flutter_web" / "dashboard.py"


def run(script, *args, check=True):
    print(f"▶ {script.relative_to(ROOT)}", flush=True)
    return subprocess.run([sys.executable, str(script), *map(str, args)], cwd=ROOT, check=check)


def refresh():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    previous = ROOT / config["batch"]
    manifest = json.loads((previous / "capture_manifest.json").read_text(encoding="utf-8"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = AUDIT / "results" / f"{stamp}-expanded-hn-capture"
    regional = AUDIT / "results" / f"{stamp}-regional-capture"
    regions = run(SPIDER.with_name("spider_regions.py"), "--archive", regional, check=False)
    if regions.returncode:
        # An individual OCR mismatch is quarantined by build_verified_dataset.
        result = regional / "test_summary.json"
        if not result.exists():
            regions.check_returncode()
        report = json.loads(result.read_text(encoding="utf-8"))
        if (regions.returncode != 1 or report["ocr_error"] or
                any(not report["regions"][key]["rows"] for key in ("JP", "CA", "CN", "KR", "EU"))):
            regions.check_returncode()
    capture = run(SPIDER, "--archive", target, "--months", *manifest["months_requested"],
                  "--minimum", manifest["minimum_records"], "--archive-only", check=False)
    summary_file = target / "test_summary.json"
    if capture.returncode and (not summary_file.is_file() or
                               json.loads(summary_file.read_text(encoding="utf-8"))["status"] != "REVIEW"):
        capture.check_returncode()
    run(AUDIT / "build_verified_dataset.py", target, regional)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true", help="refresh and verify HN and five regional sources")
    parser.add_argument("--web", action="store_true", help="serve the Flutter Web dashboard")
    parser.add_argument("--build-frontend", action="store_true", help="compile Flutter Web with the installed SDK")
    args = parser.parse_args()
    if (args.web or args.build_frontend) and not args.collect:
        options = ["--build" if args.web else "--build-only"] if args.build_frontend else []
        run(WEB, *options)
        return
    if CONFIG.exists():
        if args.collect:
            refresh()
    else:
        if args.collect:
            run(SPIDER)
        run(ROOT / "03_数据清洗与分析" / "clean.py")
        run(ROOT / "03_数据清洗与分析" / "analyze.py")
    run(CHARTS)
    if args.build_frontend:
        run(WEB, "--build" if args.web else "--build-only")
    elif args.web:
        run(WEB)
    print(f"Dashboard: {(ROOT / 'index.html').as_uri()}")


if __name__ == "__main__":
    main()
