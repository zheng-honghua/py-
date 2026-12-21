"""Check the published CSV and ECharts dashboard at desktop widths."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from statistics import median
from urllib.parse import unquote, urlsplit

from playwright.sync_api import Error, sync_playwright

from verify_sources import read_csv, utc_now, write_json

ROOT = Path(__file__).resolve().parents[2]


def verify(batch, output=None):
    if output is None:
        stamp = utc_now().replace(":", "").replace("+", "_")
        output = batch / "平面前端核验" / stamp
    output.mkdir(parents=True, exist_ok=True)
    csv_path = batch / "可用记录.csv"
    _, rows = read_csv(csv_path)
    counts = Counter(row["region"] for row in rows)
    monthly = Counter(row["thread_month"] for row in rows if row["region"] == "HN")
    salary = defaultdict(list)
    for row in rows:
        if row["annual_mid"]:
            salary[row["region"], row["currency"]].append(float(row["annual_mid"]))
    check = {
        "run_at_utc": utc_now(),
        "csv_rows": len(rows),
        "counts_by_region": dict(counts),
        "hn_counts_by_month": dict(sorted(monthly.items())),
        "median_by_source_and_currency": [
            {"region": region, "currency": currency, "n": len(values), "median": median(values)}
            for (region, currency), values in sorted(salary.items())
        ],
        "pages": [],
    }
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
        except Error:
            browser = playwright.chromium.launch(headless=True)
        for page_path in (ROOT / "index.html", ROOT / "05_HTML前端与联调" / "index.html"):
            for width in (1440, 1120):
                page = browser.new_page(viewport={"width": width, "height": 960},
                                        offline=True, reduced_motion="reduce")
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(page_path.as_uri(), wait_until="load")
                assert page.locator("body").get_attribute("data-slide") == "top"
                page.locator("#switch-view").click()
                assert page.locator("#coverage").is_visible()
                assert page.locator("#coverage-total").inner_text() == f"{len(rows):,}"
                assert page.locator("#kpi-posts").inner_text() == f"{counts['HN']:,}"
                if salary["HN", "USD"]:
                    mid = Decimal(str(median(salary["HN", "USD"]))) / 1000
                    rounded = mid.quantize(Decimal(".1"), rounding=ROUND_HALF_UP)
                    expected = f"${rounded:,.1f}".rstrip("0").rstrip(".") + "k"
                    assert page.locator("#kpi-salary").inner_text() == expected
                posted_counts = page.locator("#source-counts strong").all_inner_texts()
                assert posted_counts == [f"{counts[key]:,}" for key in ("HN", "JP", "EU", "KR", "CN", "CA")]
                csv_href = page.locator("#records-download").evaluate("(node) => node.href")
                assert Path(unquote(urlsplit(csv_href).path)).resolve() == csv_path.resolve()
                page.wait_for_function("document.querySelectorAll('.chart canvas').length >= 8")
                data = page.evaluate("""() => {
                    const {summary, rows, months, thread_urls} = window.HIRING_DATA;
                    const trend = id => echarts.getInstanceByDom(document.getElementById(id)).getOption().series[0].data;
                    return {summary, months, thread_urls, chart: trend('trend-chart'),
                            preview: trend('hero-trend'), rowCount: rows.length};
                }""")
                assert data["rowCount"] == counts["HN"]
                assert dict(zip(data["months"], data["chart"], strict=True)) == dict(monthly)
                assert data["preview"] == data["chart"]
                assert data["summary"]["usable_by_region"] == counts
                assert data["summary"]["salary_groups"] == [
                    {"region": group["region"], "currency": group["currency"],
                     "rows": group["n"], "median": group["median"]}
                    for group in check["median_by_source_and_currency"]
                ]
                assert set(data["thread_urls"]) == set(monthly)
                for key in ("JP", "EU", "KR", "CN", "CA"):
                    page.locator("#region").select_option(key)
                    assert page.locator("#region-summary").inner_text().startswith(f"{counts[key]:,} 条")
                    first = page.locator("#regional-jobs a").first.get_attribute("href")
                    assert first == next(row["job_url"] for row in rows if row["region"] == key)
                    if counts[key] > 8:
                        page.locator("#region-next").click()
                        assert page.locator("#region-page").inner_text().startswith("2 / ")
                index = data["months"].index(max(monthly))
                page.locator("#month").select_option(str(index))
                assert page.locator("#kpi-posts").inner_text() == f"{monthly[max(monthly)]:,}"
                page.locator("#reset").click()
                page.wait_for_function("(n) => document.querySelector('#kpi-posts').textContent === n",
                                       arg=f"{counts['HN']:,}")
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
                assert not errors, errors
                page.locator("#region").select_option("")
                if page_path.parent == ROOT:
                    page.evaluate("window.scrollTo(0, 0)")
                    page.screenshot(path=str(output / f"平面看板-{width}.jpg"), type="jpeg", quality=80)
                check["pages"].append({"page": page_path.relative_to(ROOT).as_posix(),
                                       "viewport_width": width, "status": "PASS"})
                page.close()
        browser.close()
    check["status"] = "PASS"
    write_json(output / "前端核验结果.json", check)
    print(f"{len(rows)} CSV records match both offline entry points at desktop sizes")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    verify(args.batch.resolve(), args.output)
