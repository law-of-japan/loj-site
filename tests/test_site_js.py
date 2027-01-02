"""全文の帯・知らせ・共有・日付で引く等（assets/site.js）の振る舞いを、ブラウザで確かめる試験。

site.jsの部分ごとに、テンプレートと同じ印を持つ小さなページを作って確かめる。テンプレートの印が変わったときに
ここが気づかずに通らないよう、生成したページに同じ印があることは`tests/test_build.py`が確かめる。
ブラウザで確かめる仕組みは`tests/browser.py`による（ブラウザがないときの扱いも同書）。
"""
import json
import unittest

from browser import ASSETS, ERRORS, attr, dump, require, result, root, tag

SITE = (ASSETS / "site.js").read_text(encoding="utf-8")

# the bar and the band are fixed at the top as in site.css; the line a heading must pass is scroll-padding-top + 2
STYLE = ("html{scroll-padding-top:40px}body{margin:0}"
         ".division-band{position:fixed;top:0;left:0;right:0;height:30px;background:#fff}"
         ".division-band[hidden]{display:none}")

# steps after site.js run in an async function; `r` is written on <html> as JSON at the end
AFTER = ("(async()=>{const r={};const wait=(ms)=>new Promise((f)=>setTimeout(f,ms));\n@STEPS@\n"
         "document.documentElement.setAttribute('data-probe-result',JSON.stringify(r));})();")


def page(body, setup="", after="", title="probe"):
    scripts = [ERRORS, setup]
    tail = [SITE, AFTER.replace("@STEPS@", after) if after else ""]
    head = "".join(f"<script>\n{s}\n</script>" for s in scripts if s)
    end = "\n".join(f"<script>\n{s}\n</script>" for s in tail if s)
    return (f"<!DOCTYPE html>\n<html lang='ja'>\n<head><meta charset='utf-8'><title>{title}</title>"
            f"<style>{STYLE}</style>{head}</head>\n<body>\n{body}\n{end}\n</body>\n</html>\n")


class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.browser = require(cls)

    def open(self, files, path="index.html"):
        out = dump(self.browser, files, path)
        self.assertIsNotNone(out, "ブラウザがページを開けなかった")
        self.assertIsNone(attr(root(out), "data-probe-error"), "site.jsが例外を出した")
        return out

    def run_probe(self, body, setup="", after="", path="index.html"):
        out = self.open({"index.html": page(body, setup, after)}, path)
        r = result(out)
        self.assertIsNotNone(r, "最後のscriptまで動かなかった")
        return r, out


class LineBreaks(Browser):
    """本文の改行が、site.cssで行を分けて表示されること（docs/policy.md「本文と、本文の外の文」）。"""

    def test_line_breaks_are_shown(self):
        css = (ASSETS / "site.css").read_text(encoding="utf-8")
        row = "<tr><td>六　い\n七　う</td><td>六　い\n七　う</td><td>六　い\n七　う</td></tr>"
        body = (f"<style>{css}</style><table class='law-table'>{row}</table><table class='law-table has-spans'>{row}</table>"
                f"<table class='cmp-table'>{row}</table><div class='para'><p>六　い\n七　う</p></div>"
                "<div class='item'><p>六　い\n七　う</p></div><blockquote class='condition'>六　い\n七　う</blockquote>"
                "<span class='condition-text'>六　い\n七　う</span>")
        r, _ = self.run_probe(body, after="r.t=[...document.querySelectorAll('td,.para>p,.item>p,.condition,.condition-text')]"
                                          ".map((e)=>e.innerText);")
        self.assertEqual(r["t"], ["六　い\n七　う"] * 13)


# 畳んだ中を指すリンク（reveal）
FOLDS = """
<details id="outer"><summary>外</summary>
  <details id="inner"><summary>内</summary><p id="target">畳んだ中</p><p id="第一条">第一条</p></details>
</details>
<details id="other"><summary>別</summary><p id="t2">別の中</p></details>
"""
OPEN = "r.open=[...document.querySelectorAll('details')].map((d)=>d.id+':'+d.open);"


class Reveal(Browser):
    def test_opens_every_enclosing_fold(self):
        r, _ = self.run_probe(FOLDS, after=OPEN, path="index.html#target")
        self.assertEqual(r["open"], ["outer:true", "inner:true", "other:false"])

    def test_decodes_the_id(self):
        r, _ = self.run_probe(FOLDS, after=OPEN, path="index.html#%E7%AC%AC%E4%B8%80%E6%9D%A1")
        self.assertEqual(r["open"], ["outer:true", "inner:true", "other:false"])

    def test_unknown_or_broken_ids_are_ignored(self):
        for path in ("index.html#nope", "index.html#%E0", "index.html#"):
            with self.subTest(path=path):
                r, _ = self.run_probe(FOLDS, after=OPEN, path=path)
                self.assertEqual(r["open"], ["outer:false", "inner:false", "other:false"])

    def test_opens_on_hashchange(self):
        r, _ = self.run_probe(FOLDS, after="location.hash='t2';await wait(100);" + OPEN)
        self.assertEqual(r["open"], ["outer:false", "inner:false", "other:true"])


# 今読んでいる分類の帯（data-division-band）
BAND = """
<div class="division-band" data-division-band hidden>
  <p class="division-band-trail" aria-hidden="true"></p>
  <button type="button" class="division-band-open" popovertarget="division-pop">見出しへジャンプ</button>
  <nav class="division-pop division-nav" id="division-pop" popover aria-label="編・章・節の一覧">
    <a href="#p1">第一編</a><a href="#p1c1">第一章</a><a href="#p1c2">第二章</a><a href="#p2">第二編</a>
  </nav>
</div>
<div style="height:300px">前書き</div>
<div class="law-text">
  <h2 id="p1" data-trail="p1">第一編　総則</h2><div style="height:600px"></div>
  <h3 id="p1c1" data-trail="p1 p1c1">第一章　通則</h3><div style="height:600px"></div>
  <details id="fold"><summary>畳んだ所</summary>
    <h3 id="p1c2" data-trail="p1 p1c2">第二章　人</h3><div style="height:600px"></div>
  </details>
  <div style="height:600px"></div>
  <h2 data-trail="">附則</h2><div style="height:600px"></div>
  <h2 id="p2" data-trail="p2">第二編　物権</h2><div style="height:600px"></div>
</div>
<div style="height:3000px">出典</div>
"""
# scroll so that the line (scroll-padding-top + 2) is `delta` px past the element, and note what the band shows
# site.js coalesces updates behind one requestAnimationFrame (`queued`). Made synchronous only after site.js, a real
# one booked by the first ResizeObserver call could still be pending (with --dump-dom it never runs), and every
# scroll sent by at() was dropped (#56). So it is made synchronous before site.js runs
BAND_SETUP = "requestAnimationFrame = (f) => { f(performance.now()); return 0; };"
BAND_STEPS = """
const band = document.querySelector('[data-division-band]');
const top = (el) => el.getBoundingClientRect().top + scrollY;
const at = (el, delta) => {
  scrollTo(0, Math.max(0, top(el) - 42 + delta));
  dispatchEvent(new Event('scroll'));
  return {hidden: band.hidden,
          trail: [...band.querySelectorAll('.division-band-trail > span')].map((s) => s.textContent),
          current: [...band.querySelectorAll('a[aria-current]')].map((a) => a.getAttribute('href') + '=' + a.getAttribute('aria-current'))};
};
const $ = (s) => document.querySelector(s);
"""


class DivisionBand(Browser):
    def band(self, after, setup=""):
        return self.run_probe(BAND, setup=BAND_SETUP + "\n" + setup, after=BAND_STEPS + after)

    def test_trail_follows_the_headings_passed(self):
        r, out = self.band("""
r.before = at($('#p1'), -20);
r.p1 = at($('#p1'), 10);
r.p1c1 = at($('#p1c1'), 10);
r.closed = at($('#fold'), 50);   // the heading in the closed fold is not counted
r.supplement = at($('h2[data-trail=""]'), 10);
r.p2 = at($('#p2'), 10);
r.end = at($('.law-text'), $('.law-text').offsetHeight + 10);
""")
        self.assertEqual(attr(root(out), "class"), "has-division-band")
        self.assertEqual(r["before"], {"hidden": True, "trail": [], "current": []})
        self.assertEqual(r["p1"], {"hidden": False, "trail": ["第一編　総則"], "current": ["#p1=location"]})
        self.assertEqual(r["p1c1"], {"hidden": False, "trail": ["第一編　総則", "第一章　通則"],
                                     "current": ["#p1c1=location"]})
        self.assertEqual(r["closed"], r["p1c1"])
        self.assertEqual(r["supplement"], {"hidden": True, "trail": [], "current": []})
        self.assertEqual(r["p2"], {"hidden": False, "trail": ["第二編　物権"], "current": ["#p2=location"]})
        self.assertEqual(r["end"], {"hidden": True, "trail": [], "current": []})

    def test_opened_fold_is_counted(self):
        r, _ = self.band("""
$('#fold').open = true;
await wait(100);
r.p1c2 = at($('#p1c2'), 10);
r.after = at($('#fold'), $('#fold').offsetHeight + 10);
$('#fold').open = false;
await wait(100);
r.closed = at($('#fold'), 50);
""")
        self.assertEqual(r["p1c2"], {"hidden": False, "trail": ["第一編　総則", "第二章　人"],
                                     "current": ["#p1c2=location"]})
        self.assertEqual(r["after"], r["p1c2"])
        self.assertEqual(r["closed"]["trail"], ["第一編　総則", "第一章　通則"])

    def test_without_popover_the_list_is_removed(self):
        r, out = self.band("""
r.p1 = at($('#p1'), 10);
r.button = !!band.querySelector('[popovertarget]');
r.list = !!band.querySelector('nav');
""", setup="delete HTMLElement.prototype.popover;")
        self.assertEqual(attr(root(out), "class"), "has-division-band")
        self.assertFalse(r["button"])
        self.assertFalse(r["list"])
        self.assertEqual(r["p1"], {"hidden": False, "trail": ["第一編　総則"], "current": []})

    def test_with_popover_the_list_stays(self):
        r, _ = self.band("r.button = !!band.querySelector('[popovertarget]'); r.list = !!band.querySelector('nav');")
        self.assertEqual((r["button"], r["list"]), (True, True))


# 作り直しが止まった・遅れたときの知らせ（data-pending）
def pending_page(self_from, other_from):
    return f"""
<div class="notice warn" role="note" data-pending hidden><strong class="notice-head" data-pending-head>その後に施行された改正</strong><strong class="notice-head" data-pending-head="self" hidden>この版は、ページ更新後に施行されました</strong>
  <ul>
    <li data-from="{self_from}" data-self hidden>この版</li>
    <li data-from="{other_from}" hidden><a href="#">次の版</a></li>
  </ul>
</div>
"""


def fixed_now(iso):
    """Make `new Date()` (without arguments) and `Date.now()` return `iso`."""
    return ("{const R=Date,T=new R(" + json.dumps(iso) + ").getTime();"
            "window.Date=class extends R{constructor(...a){super(...(a.length?a:[T]));}static now(){return T;}};}")


PENDING = """
const p = document.querySelector('[data-pending]');
r.hidden = p.hidden;
r.items = [...p.querySelectorAll('li')].map((li) => !li.hidden);
r.heads = [...p.querySelectorAll('[data-pending-head]')].map((h) => !h.hidden);
"""


class PendingNotice(Browser):
    def notice(self, now, self_from="2026-12-01", other_from="2027-01-01"):
        r, _ = self.run_probe(pending_page(self_from, other_from), setup=fixed_now(now), after=PENDING)
        return r

    def test_hidden_while_nothing_is_due(self):
        self.assertEqual(self.notice("2026-11-30T14:59:00Z"),
                         {"hidden": True, "items": [False, False], "heads": [True, False]})

    def test_only_this_version_due(self):
        # 日本時間で2026-12-01になったら（UTCでは前日の15時）
        self.assertEqual(self.notice("2026-11-30T15:00:00Z"),
                         {"hidden": False, "items": [True, False], "heads": [False, True]})

    def test_today_is_in_japan_time(self):
        # UTCでは2026-12-31でも、日本時間では2027-01-01
        self.assertEqual(self.notice("2026-12-31T14:59:00Z")["items"], [True, False])
        self.assertEqual(self.notice("2026-12-31T15:30:00Z"),
                         {"hidden": False, "items": [True, True], "heads": [True, False]})

    def test_another_version_due(self):
        self.assertEqual(self.notice("2026-12-15T00:00:00Z", self_from="2027-06-01", other_from="2026-12-01"),
                         {"hidden": False, "items": [False, True], "heads": [True, False]})


# リンクをコピー（data-copy）
def copy_button(url, label):
    return (f'<button type="button" class="btn copy" data-copy="{url}"><span class="copy-label">'
            f'<span class="ticon ticon-link" aria-hidden="true"></span>{label}</span><span class="copy-done" aria-hidden="true">'
            '<span class="ticon ticon-check"></span>コピーしました</span></button>')


SHARE = f"""
<style>{(ASSETS / "site.css").read_text(encoding="utf-8")}</style>
<div class="share" data-share>
  {copy_button("https://example.org/laws/x/text/main/article/1/", "今の条文のリンクをコピー")}
  {copy_button("https://example.org/laws/x/v/abc/text/main/article/1/", "2020年1月1日施行の版のリンクをコピー")}
  <span class="copied" role="status" aria-live="polite"></span>
</div>
"""
JS_ON = "document.documentElement.setAttribute('data-js','');"   # theme.jsが付ける印
COPY = """
const share = document.querySelector('.share');
const bs = document.querySelectorAll('[data-copy]');
const out = document.querySelector('.copied');
const state = () => ({done: [...bs].map((b) => getComputedStyle(b.querySelector('.copy-done')).visibility === 'visible'),
                      label: [...bs].map((b) => getComputedStyle(b.querySelector('.copy-label')).opacity === '1'),
                      text: out.textContent, size: [share.offsetHeight, ...[...bs].map((b) => b.offsetWidth)]});
r.before = state();
bs[1].click();
await wait(100);
r.copied = window.__copied ?? null;
r.after = state();
"""


def clipboard(write):
    return "Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:" + write + "}});"


class CopyLink(Browser):
    URL = "https://example.org/laws/x/v/abc/text/main/article/1/"
    WRITE = JS_ON + clipboard("async (t)=>{window.__copied=t;}")

    def test_copies_the_url(self):
        """押したボタンだけが「コピーしました」に替わり、大きさは変わらず、しばらくすると戻る。"""
        r, _ = self.run_probe(SHARE, setup=self.WRITE, after=COPY + "await wait(2200); r.later = state();")
        size = r["before"]["size"]
        self.assertTrue(all(size))
        self.assertEqual(r["copied"], self.URL)
        self.assertEqual(r["after"], {"done": [False, True], "label": [True, False], "text": "コピーしました", "size": size})
        self.assertEqual(r["before"], {"done": [False, False], "label": [True, True], "text": "", "size": size})
        self.assertEqual(r["later"], r["before"])

    def test_only_the_last_button_is_marked(self):
        r, _ = self.run_probe(SHARE, setup=self.WRITE, after=COPY + "bs[0].click(); await wait(100); r.next = state();")
        self.assertEqual(r["next"]["done"], [True, False])

    def test_shows_the_url_when_it_cannot_copy(self):
        for write in ("()=>{throw new Error('denied');}", "async ()=>{throw new Error('denied');}"):
            with self.subTest(write=write):
                r, _ = self.run_probe(SHARE, setup=JS_ON + clipboard(write), after=COPY + """
r.shown = out.offsetWidth > 1;
r.select = getComputedStyle(out.querySelector('.copy-url')).userSelect;
r.url = out.querySelector('.copy-url').textContent;
""")
                self.assertIsNone(r["copied"])
                self.assertEqual(r["after"]["done"], [False, False])
                self.assertEqual(r["after"]["text"], "コピーできませんでした: " + self.URL)
                self.assertEqual((r["shown"], r["select"], r["url"]), (True, "all", self.URL))

    def test_hidden_without_javascript(self):
        """JavaScriptが動かない（theme.jsの印がない）ときは、動かないボタンを出さない。"""
        r, _ = self.run_probe(SHARE, after="r.display = getComputedStyle(document.querySelector('.share')).display;")
        self.assertEqual(r["display"], "none")


# 日付で引く（data-at）
FIRST = "1948年（昭和23年）7月20日"
TABLE = [["1948-07-20", "aaaa", "制定", None], ["2000-01-01", "bbbb", "改正1", None], ["2020-01-01", "cccc", "改正2", None]]
# 本文のない版（4つ目が施行日）を挟む表
GAP = "2010年（平成22年）1月1日"
GAP_TABLE = TABLE[:2] + [["2010-01-01", "gggg", "本文のない改正", GAP]] + TABLE[2:]


def at_files(after="", table=TABLE, end=""):
    body = f"""
<form class="at-form" data-at data-base="/v/" data-first="{FIRST}"{end}>
  <label for="at-date">日付</label>
  <input id="at-date" name="date" type="date" required min="1948-07-20">
  <button class="btn primary" type="submit">この日の条文を見る</button>
  <p class="at-msg" role="status" aria-live="polite"></p>
</form>
<script type="application/json" id="at-table">{json.dumps(table)}</script>
"""
    files = {"at/index.html": page(body, after=after + "r.msg=document.querySelector('.at-msg').textContent;"
                                                      "r.input=document.querySelector('input').value;")}
    for _, rid, _, _ in table:
        files[f"v/{rid}/index.html"] = f"<!DOCTYPE html><html data-landed='{rid}'><body>{rid}</body></html>"
    return files


class DateLookup(Browser):
    def landed(self, out):
        return attr(root(out), "data-landed")

    def test_date_in_the_query_moves_to_the_version(self):
        for date, rid in (("1948-07-20", "aaaa"), ("1999-12-31", "aaaa"), ("2000-01-01", "bbbb"),
                          ("2019-12-31", "bbbb"), ("2020-01-01", "cccc"), ("2026-12-08", "cccc")):
            with self.subTest(date=date):
                self.assertEqual(self.landed(self.open(at_files(), f"at/?date={date}")), rid)

    def test_before_the_first_version(self):
        out = self.open(at_files(), "at/?date=1900-01-01")
        self.assertIsNone(self.landed(out))
        self.assertEqual(result(out), {"msg": f"この日には、まだ法令が施行されていません（最初の版は{FIRST}施行）。",
                                       "input": "1900-01-01"})

    def test_malformed_date_is_ignored(self):
        for q in ("2020-1-1", "20200101", "2020-01-01x", ""):
            with self.subTest(date=q):
                out = self.open(at_files(), f"at/?date={q}")
                self.assertIsNone(self.landed(out))
                self.assertEqual(result(out), {"msg": "", "input": ""})

    def test_after_the_end_of_the_law(self):
        """効力が終わった日以後は、最後の版へ移らず、そう示す（docs/policy.md「効力のない法令」）。"""
        files = at_files(end=' data-end="2024-04-01" data-end-text="2024年（令和6年）4月1日廃止"')
        self.assertEqual(self.landed(self.open(files, "at/?date=2024-03-31")), "cccc")
        for date in ("2024-04-01", "2026-12-08"):
            with self.subTest(date=date):
                out = self.open(files, f"at/?date={date}")
                self.assertIsNone(self.landed(out))
                self.assertEqual(result(out), {"msg": "この日には、この法令の効力はありません（2024年（令和6年）4月1日廃止）。",
                                               "input": date})

    def test_after_the_end_of_a_law_with_conditions(self):
        """適用に特別の定めがある法令では、効力がないと言わず、終わり方を示す（docs/policy.md「効力のない法令」）。"""
        files = at_files(end=' data-end="2024-04-01" data-end-text="2024年（令和6年）4月1日廃止" data-end-state="すでに廃止されています"')
        out = self.open(files, "at/?date=2024-04-01")
        self.assertIsNone(self.landed(out))
        self.assertEqual(result(out), {"msg": "この日には、この法令はすでに廃止されています（2024年（令和6年）4月1日廃止）。",
                                       "input": "2024-04-01"})

    def test_textless_version_is_not_replaced_by_the_one_before(self):
        """本文のない版の施行の期間の日は、手前の版へ移らず、そう示す（docs/policy.md「本文のない版」）。"""
        for date in ("2010-01-01", "2019-12-31"):
            with self.subTest(date=date):
                out = self.open(at_files(table=GAP_TABLE), f"at/?date={date}")
                self.assertIsNone(self.landed(out))
                self.assertEqual(result(out), {"msg": f"この日の条文は掲載していません（{GAP}施行の改正の本文を収録していません）。",
                                               "input": date})
        for date, rid in (("2009-12-31", "bbbb"), ("2020-01-01", "cccc")):
            with self.subTest(date=date):
                self.assertEqual(self.landed(self.open(at_files(table=GAP_TABLE), f"at/?date={date}")), rid)

    def test_submit_moves_to_the_version(self):
        out = self.open(at_files("document.querySelector('input').value='2005-05-05';"
                                 "document.querySelector('form').requestSubmit();"), "at/")
        self.assertEqual(self.landed(out), "bbbb")



class WithoutMarks(Browser):
    def test_no_errors_on_a_plain_page(self):
        r, out = self.run_probe("<main><p>本文</p></main>", after="r.ok=true;", path="index.html#x")
        self.assertEqual(r, {"ok": True})
        self.assertIsNone(attr(root(out), "class"))

    def test_law_text_without_band(self):
        r, out = self.run_probe('<div class="law-text"><h2 id="a" data-trail="a">第一章</h2></div>',
                                after="scrollTo(0,10);dispatchEvent(new Event('scroll'));await wait(100);r.ok=true;")
        self.assertEqual(r, {"ok": True})
        self.assertIsNone(attr(root(out), "class"))


if __name__ == "__main__":
    unittest.main()
