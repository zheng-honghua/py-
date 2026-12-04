"""Render archived source fragments, then OCR the screenshots with Tesseract."""
from contextlib import closing
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import unicodedata

from bs4 import BeautifulSoup
import requests

from verify_sources import digest

MODEL_URL = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/eng.traineddata"
MODEL_SHA256 = "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"
HEADER_CHARS = 175
HEADER_SCORE = .88
BATCH_SIZE = 42
WIDTH = 1180
SCREENSHOT_FORMAT = "jpeg"
SCREENSHOT_QUALITY = 68
AMOUNT_TOKEN = re.compile(r"(?<!\d)(\d+(?:,\s*\d{3})*(?:\.\d+)?)(?:\s*(k)\b)?", re.I)


def normalize_ocr(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    return re.sub(r"[^a-z0-9]", "", folded)


def header_reference(text):
    return normalize_ocr(text[:HEADER_CHARS])


def header_score(expected, recognized):
    actual = normalize_ocr(recognized)
    if not expected or not actual:
        return 0.0
    return SequenceMatcher(None, expected, actual, autojunk=False).ratio()


def salary_match(evidence, recognized):
    def amounts(text):
        for value, unit in AMOUNT_TOKEN.findall(unicodedata.normalize("NFKC", text)):
            yield re.sub(r"[,\s]", "", value) + unit.casefold()

    expected = list(amounts(evidence))
    actual = list(amounts(recognized))
    return bool(expected and any(
        actual[start:start+len(expected)] == expected
        for start in range(len(actual)-len(expected)+1)
    ))


def tessdata():
    cache = Path.home() / ".cache" / "hn-capture-audit" / "tessdata"
    cache.mkdir(parents=True, exist_ok=True)
    model = cache / "eng.traineddata"
    if not model.is_file() or digest(model.read_bytes()) != MODEL_SHA256:
        response = requests.get(MODEL_URL, timeout=45)
        response.raise_for_status()
        if digest(response.content) != MODEL_SHA256:
            raise ValueError("The OCR model checksum does not match the pinned version")
        temp = model.with_suffix(".tmp")
        temp.write_bytes(response.content)
        temp.replace(model)
    return cache


def render_archived_source(page, html, image_path):
    # Stop all site scripts and network resources. The exact HTTP response
    # remains in sources/, while this inert copy is used only for screenshots.
    doc = BeautifulSoup(html, "html.parser")
    if doc.head is None:
        raise ValueError("Archived source has no HTML head")
    csp = doc.new_tag("meta", attrs={
        "http-equiv": "Content-Security-Policy",
        "content": "default-src 'none'; style-src 'unsafe-inline'",
    })
    doc.head.insert(0, csp)
    page.set_content(str(doc), wait_until="domcontentloaded", timeout=20_000)
    page.screenshot(path=str(image_path), type=SCREENSHOT_FORMAT, quality=SCREENSHOT_QUALITY,
                    animations="disabled", timeout=20_000)
    return page.evaluate("""() => Object.fromEntries(
      [...document.querySelectorAll('tr.athing.comtr[id]')].flatMap(row => {
        const region = row.querySelector('.commtext');
        if (!region || !row.querySelector('td.ind[indent="0"]')) return [];
        const walker = document.createTreeWalker(region, NodeFilter.SHOW_TEXT);
        const parts = [];
        while (walker.nextNode()) {
          const text = walker.currentNode.nodeValue.trim();
          if (text) parts.push(text);
        }
        return [[row.id, parts.join(' ').normalize('NFKC').replace(/\\s+/g, ' ').trim()]];
      })
    )""")


def salary_excerpt(text, evidence):
    start = text.find(evidence)
    if start < 0:
        return ""
    return text[max(0, start - 45):start + len(evidence) + 52]


def screenshot_regions(page, excerpts, filename):
    # The screenshot contains only selected text from the archived source.
    # Candidate values and OCR output are never rendered into the evidence.
    boxes = page.evaluate("""({excerpts, width}) => {
      document.getElementById('source-evidence')?.remove();
      const sheet = document.createElement('div');
      sheet.id = 'source-evidence';
      sheet.style.cssText = `position:absolute;left:0;top:0;z-index:99999;width:${width}px;background:#fff;color:#000;text-align:left;margin:0;padding:0`;
      for (const excerpt of excerpts) {
        const item = document.createElement('div');
        item.style.cssText = 'font:24px/1.32 Arial,sans-serif;white-space:pre-wrap;overflow-wrap:anywhere;padding:7px 14px;border-bottom:1px solid #eee';
        item.textContent = excerpt;
        sheet.append(item);
      }
      document.body.append(sheet);
      const base = sheet.getBoundingClientRect();
      return [...sheet.children].map(node => {
        const r = node.getBoundingClientRect();
        return [Math.floor(r.left-base.left), Math.floor(r.top-base.top),
                Math.ceil(r.right-base.left), Math.ceil(r.bottom-base.top)-1];
      });
    }""", {"excerpts": excerpts, "width": WIDTH})
    page.locator("#source-evidence").screenshot(
        path=str(filename), type=SCREENSHOT_FORMAT, quality=SCREENSHOT_QUALITY,
        animations="disabled", timeout=20_000,
    )
    return boxes


def recognize_batch(page, engine, entries, snapshot, output):
    from PIL import Image

    boxes = screenshot_regions(page, [entry["source_excerpt"] for entry in entries], snapshot)
    relative = snapshot.relative_to(output).as_posix()
    checksum = digest(snapshot.read_bytes())
    with Image.open(snapshot) as image:
        for entry, box in zip(entries, boxes, strict=True):
            engine.SetImage(image.crop(tuple(box)))
            recognized = engine.GetUTF8Text().strip()
            confidence = engine.MeanTextConf()
            entry.update({"screenshot": relative, "screenshot_sha256": checksum, "box": box,
                          "ocr_text": recognized, "confidence": confidence})


def recognize_sources(sources, rows, clean_by_id, output, report):
    from playwright.sync_api import Error, sync_playwright
    from tesserocr import PSM, PyTessBaseAPI, tesseract_version

    model_dir = tessdata()
    details = {"model_source": MODEL_URL, "model_sha256": MODEL_SHA256,
               "tesseract": tesseract_version(), "header_min_score": HEADER_SCORE,
               "header_source_character_limit": HEADER_CHARS,
               "screenshot_format": SCREENSHOT_FORMAT, "screenshot_quality": SCREENSHOT_QUALITY}
    records = {}
    with sync_playwright() as browser_tools, PyTessBaseAPI(
        path=str(model_dir), lang="eng", psm=PSM.SINGLE_BLOCK
    ) as engine:
        try:
            browser = browser_tools.chromium.launch(channel="msedge", headless=True)
            details["browser_channel"] = "msedge"
        except Error:
            browser = browser_tools.chromium.launch(headless=True)
            details["browser_channel"] = "playwright-chromium"
        with closing(browser):
            details["browser_version"] = browser.version
            context = browser.new_context(viewport={"width": WIDTH + 24, "height": 900},
                                          device_scale_factor=1, offline=True)
            page = context.new_page()
            for month, html in sources.items():
                month_dir = output / "screenshots" / month
                month_dir.mkdir(parents=True)
                try:
                    source_text = render_archived_source(page, html, month_dir / "source-page.jpg")
                    entries = []
                    for row in rows[month]:
                        post_id = row["post_id"]
                        actual = source_text.get(post_id, "")
                        if actual:
                            entries.append({"post_id": post_id, "kind": "header",
                                            "source_excerpt": actual[:HEADER_CHARS]})
                        salary = clean_by_id.get(post_id, {}).get("salary_evidence", "")
                        excerpt = salary_excerpt(actual, salary) if salary else ""
                        if excerpt:
                            entries.append({"post_id": post_id, "kind": "salary", "source_excerpt": excerpt})
                    for start in range(0, len(entries), BATCH_SIZE):
                        batch = entries[start:start + BATCH_SIZE]
                        filename = month_dir / f"regions-{start//BATCH_SIZE + 1:02d}.jpg"
                        recognize_batch(page, engine, batch, filename, output)
                        with (output / "ocr_progress.jsonl").open("a", encoding="utf-8") as progress:
                            for entry in batch:
                                progress.write(json.dumps(entry, ensure_ascii=False) + "\n")
                        for entry in batch:
                            records[entry["post_id"], entry["kind"]] = entry
                    report.info("OCR %s: %d source regions", month, len(entries))
                except (Error, ValueError, OSError) as exc:
                    report.error("OCR %s: %s", month, exc)
                    details.setdefault("errors", {})[month] = str(exc)
    return records, details
