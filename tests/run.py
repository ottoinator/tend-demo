"""Test runner: discovers tests/test_*.py, each defining run(browser, base_url, check)."""
import functools
import http.server
import importlib.util
import json
import os
import pathlib
import sys
import threading
import time
import traceback

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PREFIX = "/tend-demo/"


class Handler(http.server.SimpleHTTPRequestHandler):
    """Serves the repository under /tend-demo/, like the published site."""
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".webmanifest": "application/manifest+json", ".woff2": "font/woff2",
                      ".js": "text/javascript"}

    def send_head(self):
        if not self.path.startswith(PREFIX):
            self.send_error(404)
            return None
        original = self.path
        self.path = "/" + self.path[len(PREFIX):]
        try:
            return super().send_head()
        finally:
            self.path = original

    def log_message(self, *args):
        pass


def main():
    passed, failed = 0, 0

    def check(name, condition, detail=""):
        nonlocal passed, failed
        if condition:
            passed += 1
            print(f"ok    {name}")
        else:
            failed += 1
            print(f"FAIL  {name}  {detail}")

    base_url = os.environ.get("TEND_URL", "").strip()
    server = None
    if base_url:
        base_url = base_url.split("?")[0].rstrip("/") + "/"
    else:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(ROOT)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base_url = f"http://localhost:{server.server_address[1]}{PREFIX}"
    # Test modules append this to page addresses so that no cached copy is tested.
    os.environ["TEND_CB"] = str(int(time.time()))
    print(f"Testing {base_url}")

    # Lets tests route (and cut off) requests made by service workers.
    os.environ["PW_EXPERIMENTAL_SERVICE_WORKER_NETWORK_EVENTS"] = "1"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for path in sorted((ROOT / "tests").glob("test_*.py")):
            print(f"--- {path.name}")
            try:
                spec = importlib.util.spec_from_file_location(path.stem, path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                module.run(browser, base_url, check)
            except Exception:
                traceback.print_exc()
                check(f"{path.name} ran to the end", False, "module crashed")
        browser.close()
    if server:
        server.shutdown()

    total = passed + failed + 1
    try:
        expected = json.loads((ROOT / "facts.json").read_text(encoding="utf-8"))["checks"]
        ok = type(expected) is int and expected == total
        detail = f"facts.json says {expected}, this run has {total}"
    except Exception as error:
        ok, detail = False, f"facts.json unreadable ({type(error).__name__}), this run has {total}"
    check("facts.json states the number of checks", ok, detail)
    print(f"\n{passed} checks passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
