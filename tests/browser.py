"""ブラウザでJavaScriptの振る舞いを確かめる試験の、共通の仕組み。

ヘッドレスのChrome（Chromium・Edge）でページを開き、scriptが動いた後のDOMを書き出して確かめる。
新しい依存（Node・Playwright等）は使わない。ブラウザは`LOJ_BROWSER`で選べる（`LOJ_THEME_BROWSER`も読む）。

ブラウザがないとき、DOMを書き出せないときは、手元では飛ばす。`LOJ_REQUIRE_BROWSER=1`のとき（CI）は、
飛ばさずに失敗させる。`LOJ_SKIP_BROWSER=1`のときは、ブラウザがあっても飛ばす（両方あれば、飛ばさない）。
"""
from __future__ import annotations

import functools
import html as htmllib
import http.server
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "loj_site" / "assets"
WINDOW = (800, 600)   # 帯の試験はスクロールの位置によるので、ウィンドウの大きさを決めておく


def find_browser():
    explicit = os.environ.get("LOJ_BROWSER") or os.environ.get("LOJ_THEME_BROWSER")
    if explicit:
        return explicit
    candidates = []
    if platform.system() == "Windows":
        candidates += [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                       r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                       r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    return next((c for c in candidates if Path(c).exists()), None)


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def dump(browser, files, path="index.html"):
    """Serve `files` ({relative path: html}) from a temporary directory and open `path` in a fresh profile.

    Return the DOM after the scripts ran, of the page the browser ended on (None if it failed).
    Pages are served over http://127.0.0.1, so a link to a directory opens its index.html.
    """
    if isinstance(files, str):
        files = {"index.html": files}
    with tempfile.TemporaryDirectory(prefix="loj-browser-") as d:
        site = Path(d) / "site"
        for rel, text in files.items():
            p = site / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(_Quiet, directory=str(site)))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}/{path}"
            args = [browser, "--headless", "--disable-gpu", "--dump-dom", "--hide-scrollbars",
                    f"--window-size={WINDOW[0]},{WINDOW[1]}", f"--user-data-dir={Path(d) / 'profile'}",
                    "--no-first-run", "--virtual-time-budget=3000", url]
            if os.name == "posix":
                args.append("--no-sandbox")
            try:
                proc = subprocess.run(args, capture_output=True, timeout=60)
            except subprocess.TimeoutExpired:
                return None
        finally:
            server.shutdown()
            server.server_close()
        out = proc.stdout.decode("utf-8", "replace")
        return out if proc.returncode == 0 and out.strip() else None


def attr(tag, name):
    m = re.search(r"\s" + re.escape(name) + r'(?:="([^"]*)")?(?=[\s>/])', tag)
    return None if m is None else htmllib.unescape(m.group(1) or "")


def tag(html, pattern):
    m = re.search(pattern, html)
    return m.group(0) if m else ""


def root(html):
    return tag(html, r"<html[^>]*>")


def result(html, name="data-probe-result"):
    """The JSON a probe wrote on <html> (None if it did not)."""
    value = attr(root(html), name)
    return None if value is None else json.loads(value)


def require(case):
    """Return the browser for the test class `case`, or skip it (fail under LOJ_REQUIRE_BROWSER=1)."""
    def unavailable(reason):
        if os.environ.get("LOJ_REQUIRE_BROWSER") == "1":
            raise AssertionError(f"{case.__name__}: {reason}（LOJ_REQUIRE_BROWSER=1）")
        raise unittest.SkipTest(reason)

    if os.environ.get("LOJ_SKIP_BROWSER") == "1" and os.environ.get("LOJ_REQUIRE_BROWSER") != "1":
        raise unittest.SkipTest("LOJ_SKIP_BROWSER=1")
    browser = find_browser()
    if not browser:
        unavailable("ブラウザがない")
    out = dump(browser, "<!DOCTYPE html><html><body><script>"
                        "document.documentElement.setAttribute('data-probe-marker','yes');</script></body></html>")
    if not out or attr(root(out), "data-probe-marker") != "yes":
        unavailable("ブラウザでDOMを書き出せない")
    return browser


# scripts a probe puts first: errors (also of async handlers) are written on <html>
ERRORS = ("window.addEventListener('error',e=>document.documentElement.setAttribute('data-probe-error',"
          "String(e.message).slice(0,120)));"
          "window.addEventListener('unhandledrejection',e=>document.documentElement.setAttribute('data-probe-error',"
          "String(e.reason).slice(0,120)));")
