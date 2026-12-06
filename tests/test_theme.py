"""配色の切替（assets/theme.js）の振る舞いを、ブラウザで確かめる試験。

theme.jsはloj-spec-siteと同じもので、試験もloj-spec-siteの`tests/test_theme.py`に倣う。
ヘッドレスのChrome（Chromium・Edge）でページを開き、DOMを書き出して確かめる。
ブラウザがないとき、DOMを書き出せないときは飛ばす。ブラウザは`LOJ_THEME_BROWSER`で選べる。
"""
import os
import platform
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "loj_site" / "assets"
THEME = (ASSETS / "theme.js").read_text(encoding="utf-8")
BUTTON = ('<button id="theme-toggle" class="theme button" data-type="outline" data-size="sm" type="button"'
          ' aria-label="テーマ：表示の配色を切り替える"><span class="theme-text">テーマ</span></button>')


def find_browser():
    explicit = os.environ.get("LOJ_THEME_BROWSER")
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


def dump(browser, html):
    """Open the page in a fresh profile and return its DOM after the scripts ran (None if it failed)."""
    with tempfile.TemporaryDirectory(prefix="loj-theme-") as d:
        page = Path(d) / "probe.html"
        page.write_text(html, encoding="utf-8")
        args = [browser, "--headless", "--disable-gpu", "--dump-dom", f"--user-data-dir={Path(d) / 'profile'}",
                "--virtual-time-budget=3000", page.as_uri()]
        if os.name == "posix":
            args.append("--no-sandbox")
        try:
            proc = subprocess.run(args, capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            return None
        out = proc.stdout.decode("utf-8", "replace")
        return out if proc.returncode == 0 and out.strip() else None


def attr(tag, name):
    m = re.search(r"\s" + re.escape(name) + r'(?:="([^"]*)")?(?=[\s>])', tag)
    return None if m is None else (m.group(1) or "")


def tag(html, pattern):
    m = re.search(pattern, html)
    return m.group(0) if m else ""


# stand-ins for the system's preference and for the storage, set before theme.js runs
def media(dark, listen=False):
    if not listen:
        return ("Object.defineProperty(window,'matchMedia',{value:()=>({matches:" + dark + ","
                "addEventListener(){},removeEventListener(){}})});")
    # a click anywhere turns the system dark, as if the reader changed the OS setting
    return ("const mm={matches:" + dark + ",ls:[],addEventListener(t,l){this.ls.push(l);},removeEventListener(){}};"
            "Object.defineProperty(window,'matchMedia',{value:()=>mm});"
            "window.addEventListener('click',()=>{mm.matches=true;mm.ls.forEach(l=>l({type:'change'}));});")


def storage(initial):
    return ("window.__store=" + initial + ";"
            "Object.defineProperty(window,'localStorage',{value:{getItem:()=>window.__store,"
            "setItem:(k,v)=>{window.__store=String(v);},removeItem:()=>{window.__store=null;}}});")


def broken_storage():
    fail = "()=>{throw new Error('unavailable');}"
    return ("Object.defineProperty(window,'localStorage',{value:{getItem:" + fail + ",setItem:" + fail +
            ",removeItem:" + fail + "}});")


def clicks(n):
    return "{const b=document.getElementById('theme-toggle');" + "b.click();" * n + "}"


REPORT = ("document.documentElement.setAttribute('data-probe-stored',String(window.__store??''));"
          "document.documentElement.setAttribute('data-probe-done','');")
ERRORS = ("window.addEventListener('error',e=>document.documentElement.setAttribute('data-probe-error',"
          "String(e.message).slice(0,120)));")


def probe(setup, after=""):
    scripts = [ERRORS, setup, THEME, after, REPORT]  # theme.js connects the button, which comes before it
    body = "\n".join(f"<script>\n{s}\n</script>" for s in scripts if s)
    return f"<!DOCTYPE html>\n<html>\n<head><meta charset='utf-8'><title>probe</title></head>\n<body>\n{BUTTON}\n{body}\n</body>\n</html>\n"


class ThemeBehavior(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.browser = find_browser()
        if not cls.browser:
            raise unittest.SkipTest("ブラウザがない")
        out = dump(cls.browser, "<!DOCTYPE html><html><body><script>"
                                "document.documentElement.setAttribute('data-probe-marker','yes');</script></body></html>")
        if not out or attr(tag(out, r"<html[^>]*>"), "data-probe-marker") != "yes":
            raise unittest.SkipTest("ブラウザでDOMを書き出せない")

    def run_probe(self, setup, after=""):
        out = dump(self.browser, probe(setup, after))
        self.assertIsNotNone(out, "ブラウザがページを開けなかった")
        root = tag(out, r"<html[^>]*>")
        self.assertIsNotNone(attr(root, "data-probe-done"), "最後のscriptまで動かなかった")
        self.assertIsNone(attr(root, "data-probe-error"))
        self.assertEqual(attr(root, "data-js"), "")  # the button is shown only when this is set
        button = tag(out, r'<button[^>]*id="theme-toggle"[^>]*>')
        self.assertIsNotNone(attr(button, "data-theme-connected"))
        self.assertEqual(attr(button, "aria-label"), "テーマ：表示の配色を切り替える")
        return attr(root, "data-theme"), attr(button, "aria-pressed"), attr(root, "data-probe-stored")

    def test_follows_the_system_without_a_choice(self):
        for dark in ("true", "false"):
            with self.subTest(system_dark=dark):
                self.assertEqual(self.run_probe(media(dark) + storage("null")), (None, dark, ""))

    def test_ignores_an_unknown_stored_value(self):
        self.assertEqual(self.run_probe(media("true") + storage("'blue'")), (None, "true", "blue"))

    def test_stored_choice_wins_over_the_system(self):
        self.assertEqual(self.run_probe(media("true") + storage("'light'")), ("light", "false", "light"))
        self.assertEqual(self.run_probe(media("false") + storage("'dark'")), ("dark", "true", "dark"))

    def test_click_switches_and_stores(self):
        self.assertEqual(self.run_probe(media("false") + storage("null"), clicks(1)), ("dark", "true", "dark"))
        self.assertEqual(self.run_probe(media("true") + storage("'light'"), clicks(2)), ("light", "false", "light"))

    def test_one_click_switches_once_after_connecting_again(self):
        # connectAll runs again on a storage event and on a change of the system: a button must not get two listeners
        after = ("window.dispatchEvent(new StorageEvent('storage',{key:'other'}));window.lojTheme.connectAll();"
                 + clicks(1))
        self.assertEqual(self.run_probe(media("false") + storage("null"), after), ("dark", "true", "dark"))

    def test_without_storage_the_choice_lasts_for_the_page(self):
        theme, pressed, _ = self.run_probe(media("true") + broken_storage(), clicks(1))
        self.assertEqual((theme, pressed), ("light", "false"))

    def test_follows_a_change_of_the_system(self):
        after = "window.dispatchEvent(new Event('click'));"
        self.assertEqual(self.run_probe(media("false", listen=True) + storage("null"), after), (None, "true", ""))

    def test_follows_a_choice_made_in_another_tab(self):
        after = "window.__store='dark';window.dispatchEvent(new StorageEvent('storage',{key:'loj-theme'}));"
        self.assertEqual(self.run_probe(media("false") + storage("null"), after), ("dark", "true", "dark"))


if __name__ == "__main__":
    unittest.main()
