"""Build and serve the Flutter Web recruitment dashboard on localhost."""
from argparse import ArgumentParser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from shutil import copy2, copytree, which
import subprocess
from urllib.parse import quote, urlsplit

PROJECT = Path(__file__).resolve().parent
FRONT = PROJECT.parent
ROOT = FRONT.parent
BUILD = PROJECT / "build" / "web"
WEB_PATH = "/" + quote(BUILD.relative_to(ROOT).as_posix()) + "/"


def prepare():
    web = PROJECT / "web"
    markup = (FRONT / "index.html").read_text(encoding="utf-8")
    body = markup.split("<body", 1)[1].split(">", 1)[1].split("</body>", 1)[0]
    (web / "dashboard.html").write_text(body, encoding="utf-8")
    for name in ("style.css", "experience.css", "chart_view.js", "experience.js", "data.js"):
        copy2(FRONT / name, web / name)
    copytree(FRONT / "vendor", web / "vendor", dirs_exist_ok=True)


def build(flutter):
    prepare()
    subprocess.run([
        flutter, "build", "web", "--no-web-resources-cdn", "--base-href", WEB_PATH,
    ], cwd=PROJECT, check=True)


class DashboardHandler(SimpleHTTPRequestHandler):
    def send_head(self):
        if urlsplit(self.path).path == "/":
            self.send_response(302)
            self.send_header("Location", WEB_PATH)
            self.end_headers()
            return
        return super().send_head()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="refresh assets and compile Flutter Web")
    parser.add_argument("--build-only", action="store_true", help="compile Flutter Web without serving")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.build or args.build_only:
        flutter = os.environ.get("FLUTTER_BIN") or which("flutter")
        local_sdk = Path.home() / ".local" / "share" / "flutter-dashboard-sdk" / "bin" / "flutter"
        if not flutter and local_sdk.is_file() and os.access(local_sdk, os.X_OK):
            flutter = str(local_sdk)
        if not flutter:
            parser.error("Flutter is required to build. Set FLUTTER_BIN or add flutter to PATH.")
        build(flutter)
    if args.build_only:
        return
    if not (BUILD / "main.dart.js").is_file():
        parser.error("The Flutter build is missing. Run again with --build.")
    copy2(FRONT / "data.js", BUILD / "data.js")
    handler = partial(DashboardHandler, directory=str(ROOT))
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Flutter dashboard: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
