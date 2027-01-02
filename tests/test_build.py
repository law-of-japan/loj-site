"""祝日法の正本からサイトを作って確かめる試験。

`LOJ_ROOT`（既定はこのリポジトリの親のフォルダ）に、`19480720-law-178`・`loj-registry`・
`loj-notes`のcheckoutがなければ飛ばす。
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import tempfile
import unittest

from unittest import mock

import packages as pk

from loj_site import build as b
from loj_site import dates, model, sources

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("LOJ_ROOT", os.path.join(HERE, "..", ".."))
LAW = "19480720-law-178"
HAVE = all(os.path.isdir(os.path.join(ROOT, n)) for n in (LAW, "loj-registry", "loj-notes"))


def copy_links(html: str) -> list[tuple[str, str]]:
    """リンクをコピーするボタンの(URL, 文言)。押した後の表示は除く。"""
    return [(url, re.sub(r"<[^>]+>", "", label)) for url, label in
            re.findall(r'data-copy="([^"]*)"><span class="copy-label">(.*?)</span><span class="copy-done"', html)]


@pk.needs_validator
@unittest.skipUnless(HAVE, "祝日法・登録台帳・loj-notesのcheckoutがない")
class HolidaySite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        cfg = b.Config("https://example.org", "/base", "テスト", [LAW])
        cls.laws, cls.site = b.build(ROOT, cls.out, cfg, dt.date(2026, 12, 6))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out, ignore_errors=True)

    def read(self, *parts: str) -> str:
        with open(os.path.join(self.out, *parts), encoding="utf-8") as f:
            return f.read()

    def pages(self):
        for d, _, files in os.walk(self.out):
            for f in files:
                if f.endswith(".html"):
                    yield os.path.join(d, f)

    def test_pages_exist(self):
        law = ["laws", LAW]
        for parts in (law, law + ["text", "main", "article", "2"], law + ["text", "supplement", "original", "paragraph", "1"],
                      law + ["amendments", "20140530-law-43"], law + ["v", "y910yene"],
                      law + ["v", "y910yene", "text", "main", "article", "2"], law + ["at"], ["laws", "20140530-law-43"]):
            with self.subTest(parts=parts):
                self.assertTrue(os.path.isfile(os.path.join(self.out, *parts, "index.html")))

    def test_internal_links_resolve(self):
        broken = []
        for page in self.pages():
            with open(page, encoding="utf-8") as f:
                html = f.read()
            for href in re.findall(r'(?:href|src)="(/base/[^"#?]*)', html):
                rel = href[len("/base/"):]
                target = os.path.join(self.out, *rel.split("/"))
                if not (os.path.isfile(target) or os.path.isfile(os.path.join(target, "index.html"))):
                    broken.append((os.path.relpath(page, self.out), href))
        self.assertEqual(broken, [])

    def test_ids_are_unique(self):
        for page in self.pages():
            with open(page, encoding="utf-8") as f:
                ids = re.findall(r'\sid="([^"]+)"', f.read())
            with self.subTest(page=os.path.relpath(page, self.out)):
                self.assertEqual(len(ids), len(set(ids)))

    def test_favicons(self):
        """全ページがファビコンとタッチアイコンを参照し、ファイルがサイトの直下に置かれる。"""
        for name in ("favicon.ico", "favicon.svg", "apple-touch-icon.png", "icon-512.png"):
            self.assertTrue(os.path.isfile(os.path.join(self.out, name)))
        links = (
            '<link rel="icon" href="/base/favicon.ico" sizes="32x32">',
            '<link rel="icon" href="/base/favicon.svg" type="image/svg+xml">',
            '<link rel="apple-touch-icon" href="/base/apple-touch-icon.png">',
        )
        for page in self.pages():
            with open(page, encoding="utf-8") as f:
                head = f.read().split("</head>")[0]
            with self.subTest(page=os.path.relpath(page, self.out)):
                for link in links:
                    self.assertIn(link, head)

    def test_theme_button_on_every_page(self):
        # 配色の切替は、loj-spec-siteと同じボタンと同じtheme.js（同じ保存の鍵）による
        button = ('<button id="theme-toggle" class="theme button" data-type="outline" data-size="sm" type="button"'
                  ' aria-label="テーマ：表示の配色を切り替える">')
        for page in self.pages():
            with open(page, encoding="utf-8") as f:
                html = f.read()
            with self.subTest(page=os.path.relpath(page, self.out)):
                head = html[:html.index("</head>")]
                self.assertEqual(head.count('const KEY = "loj-theme"'), 1)
                self.assertLess(head.index("loj-theme"), head.index("site.css"))
                self.assertEqual(html.count(button), 1)
                self.assertNotIn('theme-text', html)  # the button shows the icon only
                self.assertNotIn("aria-pressed=", html)  # the script sets it
                self.assertLess(html.index(button), html.index("window.lojTheme.connectAll();"))

    def test_versions_are_not_indexed(self):
        self.assertIn('name="robots" content="noindex"', self.read("laws", LAW, "v", "y910yene", "index.html"))
        self.assertNotIn('name="robots"', self.read("laws", LAW, "index.html"))
        sitemap = self.read("sitemap.xml")
        self.assertIn("https://example.org/base/laws/19480720-law-178/text/main/article/2/", sitemap)
        self.assertNotIn("/v/", sitemap)

    def test_current_text(self):
        html = self.read("laws", LAW, "text", "main", "article", "2", "index.html")
        self.assertIn("スポーツの日", html)
        self.assertIn("今の条文（2020年（令和2年）1月1日施行の版）", html)

    def test_fixed_version_band(self):
        old = self.read("laws", LAW, "v", "ry273we4", "text", "main", "article", "2", "index.html")
        self.assertIn("今の条文とは異なります", old)
        same = self.read("laws", LAW, "v", "ry273we4", "text", "main", "article", "1", "index.html")
        self.assertIn("今の条文と同じです", same)

    def test_unit_history_note(self):
        """条の変遷は番号による対応であり、条の移動を判断していないことを示す（docs/policy.md「版の突き合わせ」）。"""
        html = self.read("laws", LAW, "text", "main", "article", "2", "index.html")
        self.assertIn("番号で対応させて並べたもので、条の移動があったかどうかは判断していません。", html)

    def test_revision_names(self):
        """一つの改正法による版の名前は、改正法の法令番号（漢数字）から作る。制定の版は履歴のlabelのまま（#25）。"""
        html = self.read("laws", LAW, "at", "index.html")
        self.assertIn(">平成二十九年法律第六十三号による改正後</a>", html)
        self.assertIn(">昭和四十一年法律第八十六号による改正後</a>", html)
        self.assertIn(">制定（昭和23年9月28日官報正誤反映）</a>", html)
        self.assertNotIn("平成29年", html)
        self.assertNotIn("附則第十条による改正後", html)
        version = self.read("laws", LAW, "v", "9m198xvh", "index.html")
        self.assertIn("2019年（令和元年）5月1日施行の版（平成二十九年法律第六十三号による改正後）", version)

    def test_copy_links(self):
        """今の条文のリンクは今の条文の条ページにだけ出し、版のページではその版のリンクだけを出す（docs/policy.md「リンクのコピー」）。"""
        base = f"https://example.org/base/laws/{LAW}/"
        old, cur = "ry273we4", "1n7ncr7s"
        unit = ("text", "main", "article", "2")
        self.assertEqual(copy_links(self.read("laws", LAW, *unit, "index.html")), [
            (base + "text/main/article/2/", "今の条文のリンクをコピー"),
            (base + f"v/{cur}/text/main/article/2/", "2020年1月1日施行の版のリンクをコピー")])
        for rev, label in ((old, "1948年7月20日施行の版のリンクをコピー"), (cur, "2020年1月1日施行の版のリンクをコピー")):
            with self.subTest(rev=rev):
                # 全文の前と後
                self.assertEqual(copy_links(self.read("laws", LAW, "v", rev, "index.html")), [(base + f"v/{rev}/", label)] * 2)
                self.assertEqual(copy_links(self.read("laws", LAW, "v", rev, *unit, "index.html")),
                                 [(base + f"v/{rev}/text/main/article/2/", label)])

    def test_copy_link_of_the_law(self):
        html = self.read("laws", LAW, "index.html")
        self.assertEqual(copy_links(html), [(f"https://example.org/base/laws/{LAW}/", "この法令のリンクをコピー")])
        self.assertLess(html.index('class="law-text"'), html.index("data-share"))
        self.assertLess(html.index("data-share"), html.index("<h2>改正の年表</h2>"))

    def test_copy_links_of_an_amendment(self):
        """改正の全体と、新旧対照の条ごとのリンク。条のリンクは、対照に付けたノードIDを指す（docs/policy.md「リンクのコピー」）。"""
        html = self.read("laws", LAW, "amendments", "20050520-law-43", "index.html")
        url = f"https://example.org/base/laws/{LAW}/amendments/20050520-law-43/"
        self.assertEqual(copy_links(html), [
            (url, "この改正のリンクをコピー"),
            (url + "#main/article/2", "第二條の対照のリンクをコピー"),
            (url + "#main/article/3", "第三條の対照のリンクをコピー")])
        self.assertLess(html.index("data-share"), html.index("<h2>新旧対照</h2>"))
        for i in ("2", "3"):
            self.assertIn(f'<div class="cmp" id="main/article/{i}">', html)
        self.assertEqual(html.count("data-share"), html.count('class="copied"'))

    def test_site_js_marks_of_share_and_date(self):
        """site.jsの使う印（共有・日付で引く）。tests/test_site_js.pyの試験のページはこれと同じ印で作る。"""
        unit = self.read("laws", LAW, "text", "main", "article", "2", "index.html")
        share = unit[unit.index('<div class="share" data-share>'):]
        share = share[:share.index("</div>")]
        self.assertIn('<button type="button" class="btn copy" data-copy="https://example.org/base/laws/19480720-law-178/text/main/article/2/">',
                      share)
        self.assertIn('<span class="copied" role="status" aria-live="polite"></span>', share)
        at = self.read("laws", LAW, "at", "index.html")
        form = at[at.index("<form"):at.index("</form>")]
        self.assertIn('data-at data-base="/base/laws/19480720-law-178/v/" data-first="', form)
        self.assertIn('<input id="at-date" name="date" type="date"', form)
        self.assertIn('<p class="at-msg" role="status" aria-live="polite"></p>', form)
        table = re.search(r'<script type="application/json" id="at-table">(.*?)</script>', at, re.S)
        rows = json.loads(table.group(1))
        self.assertTrue(rows)
        for date, rid, label, gap in rows:      # 4つ目は本文のない版の施行日。祝日法の版はどれも本文がある
            self.assertRegex(date, r"^\d{4}-\d{2}-\d{2}$")
            self.assertIsNone(gap)
            self.assertTrue(os.path.isfile(os.path.join(self.out, "laws", LAW, "v", rid, "index.html")))
        self.assertEqual([r[0] for r in rows], sorted(r[0] for r in rows))

    def test_at_page_first_date(self):
        """日付で引くページは、最初の版の日付をほかのページと同じ形でJavaScriptに渡す（#24）。"""
        html = self.read("laws", LAW, "at", "index.html")
        self.assertIn('data-first="1948年（昭和23年）7月20日"', html)

    def test_footer(self):
        """全ページの下部に、正本でない旨と、今の条文を選んだ日を一文ずつ出す（docs/policy.md「サイトの文言」）。"""
        entry = os.path.join(self.out, "index.html")
        for page in self.pages():
            if page == entry:   # 入口のページはLoJ全体のページで、本サイトの下部を出さない（test_entry_and_list_pages）
                continue
            with open(page, encoding="utf-8") as f:
                foot = f.read().split('<footer class="site-foot">')[1]
            with self.subTest(page=page):
                self.assertIn("法令の本文の正は", foot)
                self.assertIn("今の条文は2026年（令和8年）12月6日時点で選んでいます。", foot)
                self.assertIn('<a href="/base/about/">このサイトについて</a>', foot)
                self.assertIn('<a href="/base/">LoJ（Law of Japan）</a>', foot)   # 入口のページへ（#81）

    def test_about_links_to_entry(self):
        """サイトの説明のページの本文の「LoJ」も、入口のページへ向ける（#81）。"""
        body = self.read("about", "index.html").split('<footer class="site-foot">')[0]
        self.assertIn('<a href="/base/">LoJ（Law of Japan）</a>', body)

    def test_no_pending_notice(self):
        """まだ施行されていない版がなければ、知らせを埋め込まない。"""
        for page in self.pages():
            with open(page, encoding="utf-8") as f, self.subTest(page=page):
                self.assertNotIn("data-pending", f.read())

    def test_report_link(self):
        """誤りを報告するリンクは、見ていたページのURLを入れてフォームを開く（docs/policy.md「誤りの知らせ先」）。"""
        html = self.read("laws", LAW, "index.html")
        self.assertIn('href="https://github.com/law-of-japan/loj-site/issues/new?template=report.yml'
                      '&amp;page=https%3A//example.org/base/laws/19480720-law-178/">誤りを報告する</a>', html)
        # URLのない404のページでは、ページを入れずに開く
        self.assertIn('href="https://github.com/law-of-japan/loj-site/issues/new?template=report.yml">誤りを報告する</a>',
                      self.read("404.html"))

    def test_entry_and_list_pages(self):
        """入口のページは/、法令の一覧は/laws/に置き、どちらも検索エンジンに載せる（docs/policy.md「公開するドメイン」）。"""
        sitemap = self.read("sitemap.xml")
        self.assertIn("<loc>https://example.org/base/</loc>", sitemap)
        self.assertIn("<loc>https://example.org/base/laws/</loc>", sitemap)
        entry = self.read("index.html")
        self.assertNotIn('name="robots"', entry)
        self.assertIn("<title>Law of Japan</title>", entry)
        self.assertIn("<h1>Law of Japan</h1>", entry)
        self.assertIn('href="/base/laws/">法令を読む</a>', entry)
        self.assertNotIn("data-pending", entry)
        foot = entry.split('<footer class="site-foot">')[1]
        self.assertIn("原典ではなく、公式なものでもありません。", foot)
        self.assertNotIn("今の条文は", foot)
        self.assertIn('<p class="sub">公式なものではありません。</p>', entry)
        # タグラインは入口のページだけに出し、説明（meta description）には使わない（docs/policy.md「入口のページ」）
        self.assertIn('<p class="tagline">その条文、いつから？ なぜ？</p>', entry)
        self.assertIn('<meta name="description" content="日本の法令が「いつ・どう・なぜ」変わったかを', entry)
        self.assertNotIn("その条文、いつから？", self.read("laws", LAW, "index.html"))
        listing = self.read("laws", "index.html")
        self.assertIn(f'href="/base/laws/{LAW}/"', listing)
        # 本サイトのページの名前（左上）は法令の一覧へ戻り、法令の一覧でだけ入口のページへ移る（#81）
        # 左上の「LoJ」はアイコンで示し、代替テキストで名前を残す
        icon = '<img src="/base/favicon.svg" alt="LoJ" width="32" height="32">'
        self.assertIn(f'<a class="brand" href="/base/">{icon}</a>', entry)
        self.assertIn(f'<a class="brand" href="/base/">{icon}<span>テスト</span></a>', listing)
        self.assertIn(f'<a class="brand" href="/base/laws/">{icon}<span>テスト</span></a>', self.read("laws", LAW, "index.html"))

    def test_entry_examples_resolve(self):
        """入口のページの実例（entry.yamlのpath）は、作ったページと、その中の見出し（fragment）を指す（#68）。"""
        entry = model.load_yaml(os.path.join(HERE, "..", "loj_site", "entry.yaml"))
        links = [entry["action"]] + entry["examples"]["items"]
        self.assertTrue(entry["examples"]["items"])
        html = self.read("index.html")
        for link in links:
            with self.subTest(path=link["path"]):
                target = os.path.join(self.out, *link["path"].split("/"), "index.html")
                self.assertTrue(os.path.isfile(target))
                href = f'/base/{link["path"]}/' + (f'#{link["fragment"]}' if link.get("fragment") else "")
                self.assertIn(f'href="{href}"', html)
                if link.get("fragment"):
                    with open(target, encoding="utf-8") as f:
                        self.assertIn(f'id="{link["fragment"]}"', f.read())

    def test_entry_sources_and_laws(self):
        """入口のページの見本の頁と、法令の一覧は正本から作る。今日の日付で変わることは載せない（#68）。"""
        html = self.read("index.html")
        sources = html[html.index('id="sources"'):html.index('id="egov"')]
        self.assertIn('href="https://www.kanpo.go.jp/old/20170616/20170616g00128/pdf/20170616g001280036.pdf"', sources)
        self.assertIn("官報 号外第128号 平成29年6月16日", sources)
        self.assertIn("たとえば、天皇誕生日を2月23日に変更した改正の出典は、次の頁です。", sources)
        laws = html[html.index('id="laws"'):html.index('id="help"')]
        self.assertIn("<h3>収録済法令</h3>", laws)
        self.assertIn("改正11件を記録", laws)
        self.assertIn(f'<a class="law-name" href="/base/laws/{LAW}/">国民の祝日に関する法律</a>', laws)
        self.assertNotIn("一部の版のみ収録した法令", laws)   # この試験の設定は祝日法だけ
        self.assertNotIn("今の条文:", laws)
        self.assertNotIn("data-pending", html)
        help_ = html[html.index('id="help"'):html.index('id="dev"')]
        self.assertIn('href="https://github.com/law-of-japan/loj-site/issues/new?template=report.yml">誤りを報告する</a>',
                      help_)

    def test_entry_sample_without_law(self):
        """見本の法令を載せない設定では、見本の頁を出さない。"""
        self.assertIsNone(b.sample_source(self.laws, {"law": "18960427-law-89", "amendment": "20170616-law-63"}))
        self.assertIsNone(b.sample_source(self.laws, {"law": LAW, "amendment": "19000101-law-1"}))
        self.assertIsNone(b.sample_source(self.laws, None))
        self.assertIsNone(b.sample_source(self.laws, {"law": LAW, "amendment": "20170616-law-63", "source": "src-none"}))
        picked = b.sample_source(self.laws, {"law": LAW, "amendment": "20170616-law-63", "source": "src-kanpo-20170616"})
        self.assertEqual(picked["locator"], "36頁 附則第十条")

    def test_about_page(self):
        """説明のページは検索エンジンに載せ、本文の字体を正本のまま示すことを書く（docs/policy.md「字体」）。"""
        html = self.read("about", "index.html")
        self.assertNotIn('name="robots"', html)
        self.assertIn("https://example.org/base/about/", self.read("sitemap.xml"))
        self.assertIn("本文の字体（「國」「條」等）は、正本の字のまま示します。", html)
        self.assertNotIn("原文のままです", html)

    def meta(self, html: str, key: str) -> str | None:
        m = re.search(rf'<meta (?:name|property)="{key}" content="([^"]*)">', html)
        return m.group(1) if m else None

    def test_description(self):
        """全ページ（404を除く）に説明とOGPを出す（docs/policy.md「検索やSNSで出る説明」）。"""
        for page in self.pages():
            if page.endswith("404.html"):
                continue
            with open(page, encoding="utf-8") as f:
                html = f.read()
            with self.subTest(page=page):
                desc = self.meta(html, "description")
                self.assertTrue(desc)
                self.assertEqual(self.meta(html, "og:description"), desc)
                self.assertTrue(self.meta(html, "og:title"))
                canonical = re.search(r'<link rel="canonical" href="([^"]*)">', html).group(1)
                self.assertEqual(self.meta(html, "og:url"), canonical)
                self.assertEqual(self.meta(html, "og:image"), "https://example.org/base/icon-512.png")
                self.assertEqual(self.meta(html, "og:image:width"), "512")
                self.assertEqual(self.meta(html, "og:image:height"), "512")
                self.assertTrue(self.meta(html, "og:image:alt"))
                self.assertEqual(self.meta(html, "twitter:card"), "summary")
        self.assertIsNone(self.meta(self.read("404.html"), "description"))
        self.assertIsNone(self.meta(self.read("404.html"), "og:image"))

    def test_description_of_unit_is_text(self):
        """条ページの説明は本文の書き出しで、続きがあれば「…」で終える。"""
        html = self.read("laws", LAW, "text", "main", "article", "3", "index.html")
        desc = self.meta(html, "description")
        self.assertTrue(desc.startswith("「國民の祝日」は、休日とする。 ２　"))
        self.assertTrue(desc.endswith("…"))
        self.assertEqual(self.meta(html, "og:title"), "第三條 国民の祝日に関する法律")
        # 項の外（表）があれば、項の文が短くても「…」を付ける
        table = self.meta(self.read("laws", LAW, "text", "main", "article", "2", "index.html"), "description")
        self.assertEqual(table, "「國民の祝日」を次のように定める。…")

    def test_description_has_no_notes(self):
        """改正ページの説明に、LoJによる要約や自動で作った一言を使わない。"""
        noted = self.meta(self.read("laws", LAW, "amendments", "19730412-act-10", "index.html"), "description")
        self.assertNotIn("振替休日", noted)
        self.assertTrue(noted.endswith("の改正（1973年（昭和48年）4月12日公布、1973年（昭和48年）4月12日施行）の新旧対照と記録です。"), noted)
        machine = self.meta(self.read("laws", LAW, "amendments", "20140530-law-43", "index.html"), "description")
        self.assertNotIn("山の日", machine)

    def test_description_of_fixed_unit(self):
        """版の中の条の説明は、施行日を書き出しの前に付ける。"""
        html = self.read("laws", LAW, "v", "y910yene", "text", "main", "article", "2", "index.html")
        rev = next(r for r in self.laws[0].revs if r.id == "y910yene")
        self.assertTrue(self.meta(html, "description").startswith(f"{dates.jp(rev.date)}施行の版。「"))

    def test_description_of_supplement_paragraph(self):
        """附則の項のページの説明は、項の文で始まる。"""
        html = self.read("laws", LAW, "text", "supplement", "original", "paragraph", "1", "index.html")
        self.assertEqual(self.meta(html, "description"), "この法律は、公布の日からこれを施行する。")

    def test_description_of_law(self):
        desc = self.meta(self.read("laws", LAW, "index.html"), "description")
        self.assertEqual(desc, "国民の祝日に関する法律（昭和二十三年法律第百七十八号）の今の条文と、改正履歴です。")

    def test_amendment_page(self):
        html = self.read("laws", LAW, "amendments", "20140530-law-43", "index.html")
        self.assertIn("第二條の表に「山の日」（八月十一日）を加える。", html)
        self.assertIn("本文の比較から自動で作成", html)
        noted = self.read("laws", LAW, "amendments", "19730412-act-10", "index.html")
        self.assertIn("LoJによる要約", noted)
        self.assertIn("いわゆる「振替休日」", noted)

    def test_law_page_short(self):
        """短い法令: 全文を目次より先に出し、目次は出さない。附則と古い改正は畳み、収録の情報は下部に置く。"""
        html = self.read("laws", LAW, "index.html")
        main = html[html.index("<h1>"):]
        order = ["今の条文</span> 2020年（令和2年）1月1日施行の版", "<h2>今の条文</h2>", "自由と平和を求めて",
                 '<details class="fold"><summary data-trail="">附則</summary>', "<h2>改正の年表</h2>",
                 '<details class="fold"><summary>それより前の9件</summary>', "<h2>この法令について</h2>",
                 "収録確認日"]
        pos = [main.index(t) for t in order]
        self.assertEqual(pos, sorted(pos))
        self.assertNotIn("unit-toc", html)
        self.assertNotIn("施行される改正があります", html)
        self.assertNotIn("まだ施行されていない改正はありません", html)

    def test_article_history(self):
        law = self.laws[0]
        from loj_site import model
        hist = model.unit_history(law, "main/article/3")
        self.assertEqual([h["rev"].id for h in hist][:3], ["ry273we4", "jq7hf9nx", "xfa0tvfn"])
        self.assertEqual(hist[0]["state"], "enacted")


@pk.needs_validator
@unittest.skipUnless(HAVE, "祝日法・登録台帳・loj-notesのcheckoutがない")
class HolidaySiteLong(unittest.TestCase):
    """全文を載せない長い法令として、施行前の改正がある日に作った法令ページ。"""

    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        cfg = b.Config("https://example.org", "/base", "テスト", [LAW])
        limit, recent = b.FULL_TEXT_LIMIT, b.RECENT_REVISIONS
        b.FULL_TEXT_LIMIT, b.RECENT_REVISIONS = 0, 1
        try:
            b.build(ROOT, cls.out, cfg, dt.date(2019, 6, 1))
        finally:
            b.FULL_TEXT_LIMIT, b.RECENT_REVISIONS = limit, recent
        with open(os.path.join(cls.out, "laws", LAW, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out, ignore_errors=True)

    def test_toc_instead_of_text(self):
        html = self.html[self.html.index("<h1>"):]   # 上の、施行前の版の知らせのリンクを除く
        self.assertNotIn("<h2>今の条文</h2>", html)
        order = ["<h2>目次</h2>", 'class="unit-toc"', '<details class="fold"><summary>附則</summary>',
                 'href="/base/laws/19480720-law-178/v/', "<h2>改正の年表</h2>"]
        pos = [html.index(t) for t in order]
        self.assertEqual(pos, sorted(pos))

    def test_future_amendment_first(self):
        html = self.html
        notice = html.index("2020年（令和2年）1月1日に施行される改正があります")
        self.assertLess(notice, html.index("<h2>目次</h2>"))
        self.assertIn('href="/base/laws/19480720-law-178/amendments/20180620-law-57/"', html[notice:notice + 400])
        self.assertIn('<span class="chip">施行前</span>', html)

    def read(self, *parts: str) -> str:
        with open(os.path.join(self.out, *parts), encoding="utf-8") as f:
            return f.read()

    def test_pending_notice(self):
        """今日で中身が変わるページに、まだ施行されていない版を、隠した知らせとして埋め込む（docs/policy.md「今の版」）。"""
        law = model.load_law(ROOT, LAW, b.load_registry(ROOT), None, dt.date(2019, 6, 1))
        rev = law.future(dt.date(2019, 6, 1))[0]
        pages = [("laws", LAW, "index.html"), ("laws", "index.html"),
                 ("laws", LAW, "text", law.current.units()[0].id, "index.html"),
                 ("laws", LAW, "v", law.current.id, "text", law.current.units()[0].id, "index.html")]
        for parts in pages:
            html = self.read(*parts)
            with self.subTest(page="/".join(parts)):
                block = html[html.index("data-pending hidden"):]
                block = block[:block.index("</div>")]
                self.assertIn("2019年（令和元年）6月1日時点で作成したページです。", block)
                self.assertIn(f'<li data-from="2020-01-01" hidden><a href="/base/laws/{LAW}/v/{rev.id}/">'
                              f"国民の祝日に関する法律の2020年（令和2年）1月1日施行の版</a></li>", block)
                # 本文より前に出す
                self.assertLess(html.index("data-pending"), html.index("<h1>"))
        # その版自身の版ページと、その版の中の条では、自分へのリンクにせず、施行日が来たのが自分だけのときの見出しも持つ
        for parts in [("laws", LAW, "v", rev.id, "index.html"),
                      ("laws", LAW, "v", rev.id, "text", rev.units()[0].id, "index.html")]:
            html = self.read(*parts)
            with self.subTest(page="/".join(parts)):
                self.assertIn('<li data-from="2020-01-01" data-self hidden>国民の祝日に関する法律の2020年（令和2年）1月1日施行の版'
                              "（このページの版）</li>", html)
                self.assertIn('data-pending-head="self" hidden>この版は、ページ更新後に施行されました</strong>', html)
        # ほかのページには持たない
        for parts in pages:
            with self.subTest(page="/".join(parts)):
                self.assertNotIn('data-pending-head="self"', self.read(*parts))
        # 今日で中身の変わらないページには出さない
        amendment = rev.relation["from"]["id"]
        for parts in [("laws", LAW, "amendments", amendment, "index.html"), ("laws", LAW, "at", "index.html"),
                      ("about", "index.html")]:
            with self.subTest(page="/".join(parts)):
                self.assertNotIn("data-pending", self.read(*parts))

    def test_current_revision_not_folded(self):
        """畳まずに見せる数（ここでは1）を施行前の版が埋めても、今の版は畳まない。"""
        html = self.html
        fold = html.index('<details class="fold"><summary>それより前の10件</summary>')
        current = html.index('<li class="is-current">')
        self.assertLess(current, fold)


@pk.needs_validator
@unittest.skipUnless(HAVE, "祝日法・登録台帳・loj-notesのcheckoutがない")
class LawDescriptionWithoutCurrent(unittest.TestCase):
    """今の条文を確かめていない法令・今の版がない法令の説明に、「今の条文」と言わない。"""

    def build(self, today: dt.date) -> str:
        out = tempfile.mkdtemp(prefix="loj-site-")
        self.addCleanup(shutil.rmtree, out, True)
        b.build(ROOT, out, b.Config("https://example.org", "/base", "テスト", [LAW]), today)
        with open(os.path.join(out, "laws", LAW, "index.html"), encoding="utf-8") as f:
            html = f.read()
        return re.search(r'<meta name="description" content="([^"]*)">', html).group(1)

    def test_not_confirmed(self):
        with mock.patch.object(model.Law, "confirmed", new_callable=mock.PropertyMock, return_value=False):
            desc = self.build(dt.date(2026, 12, 6))
        self.assertEqual(desc, "国民の祝日に関する法律（昭和二十三年法律第百七十八号）と、収録している改正履歴です。")

    def test_no_current_revision(self):
        self.assertNotIn("今の条文", self.build(dt.date(1948, 1, 1)))


def write_fixture(root: str, rid: str, history: str, rev_ids: list[str]):
    """手元のcheckoutによらない、民法の形の正本（履歴マニフェスト・版・登録台帳）を作る。"""
    os.makedirs(os.path.join(root, rid))
    with open(os.path.join(root, rid, "history.yaml"), "w", encoding="utf-8") as f:
        f.write(history)
    for rev_id in rev_ids:
        vdir = os.path.join(root, rid, "versions", rev_id)
        os.makedirs(vdir)
        with open(os.path.join(vdir, "law.yaml"), "w", encoding="utf-8") as f:
            f.write(pk.manifest([("main.md", "main")], rid=rid, title="民法"))
        with open(os.path.join(vdir, "main.md"), "w", encoding="utf-8") as f:
            f.write("""# 第一編　總則
## 第一章　人
#### 第一條
<!-- loj:paragraph number=1 -->
私權ノ享有ハ出生ニ始マル
<!-- loj:end-paragraph -->
#### 第二條
<!-- loj:paragraph number=1 -->
外國人ハ法令又ハ條約ニ禁止アル場合ヲ除ク外私權ヲ享有ス
<!-- loj:end-paragraph -->
""")
    os.makedirs(os.path.join(root, "loj-registry", "records"))
    with open(os.path.join(root, "loj-registry", "records", f"{rid}.yaml"), "w", encoding="utf-8") as f:
        f.write(f"schemaVersion: loj-registry/v1alpha1\nid: {rid}\nlabel: 民法（明治二十九年法律第八十九号）\n")


@pk.needs_validator
class UndatedLawSite(unittest.TestCase):
    """施行日の確定した版が一つもない法令。手元のcheckoutによらず、作った正本で確かめる。

    制定時の版（`7m3x9k2t`）は本文があり、版ページにだけ出す。`n0text00`は本文がなく、どこにも出さない。
    """

    RID = "18960427-law-89"

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="loj-root-")
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        write_fixture(cls.root, cls.RID, f"""schemaVersion: loj-history/v1alpha1
record:
  id: {cls.RID}
  label: 民法
sources: []
relations:
- id: rel-amend
  kind: amends
  from:
    id: 18980621-law-9
    label: 明治三十一年法律第九号
  to:
    id: {cls.RID}
revisions:
- id: 7m3x9k2t
  label: 制定時
  origin: enactment
  effective:
    state: unknown
    reason: 施行期日を定める勅令と未照合
  text:
    status: complete
  status: active
- id: a1mend00
  label: 改正後
  basedOn: 7m3x9k2t
  basis:
  - relation: rel-amend
  effective:
    state: unknown
  text:
    status: complete
  status: active
- id: n0text00
  label: 本文なし
  origin: enactment
  effective:
    state: unknown
  status: active
coverage:
  state: confirmed
""", ["7m3x9k2t", "a1mend00"])
        cfg = b.Config("https://example.org", "/base", "テスト", [cls.RID])
        b.build(cls.root, cls.out, cfg, dt.date(2026, 12, 6))
        with open(os.path.join(cls.out, "laws", cls.RID, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)
        shutil.rmtree(cls.out, ignore_errors=True)

    def test_title_and_number_from_registry(self):
        self.assertIn("<title>民法（明治二十九年法律第八十九号）", self.html)
        self.assertIn('<p class="sub">明治二十九年法律第八十九号</p>', self.html)

    def read(self, *parts: str) -> str:
        with open(os.path.join(self.out, "laws", self.RID, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_no_revision_notice(self):
        self.assertIn("今の条文はまだ掲載していない", self.html)
        self.assertIn('<meta name="description" content="民法（明治二十九年法律第八十九号）。今の条文はまだ掲載していません。">', self.html)
        self.assertNotIn("今の条文まで揃っていない", self.html)
        self.assertNotIn("<h2>改正の年表</h2>", self.html)
        self.assertNotIn("原文の題名", self.html)
        self.assertNotIn("すべて収録していることを確認した日", self.html)

    def test_not_indexed_without_revisions(self):
        """収録が揃っていると記録されていても、載せる版がなければ検索エンジンに載せない。"""
        self.assertIn("noindex", self.html)
        self.assertNotIn(f"/laws/{self.RID}/", self.read_sitemap())

    def read_sitemap(self):
        with open(os.path.join(self.out, "sitemap.xml"), encoding="utf-8") as f:
            return f.read()

    def test_no_date_page(self):
        self.assertFalse(os.path.exists(os.path.join(self.out, "laws", self.RID, "at")))
        self.assertNotIn(f'href="/base/laws/{self.RID}/at/"', self.html)

    def test_law_page_links_undated_revision(self):
        """法令ページには、施行日未確認の版へのリンクだけを置き、本文や目次は置かない。"""
        self.assertIn("<dt>施行日未確認の版</dt>", self.html)
        self.assertIn(f'<a href="/base/laws/{self.RID}/v/7m3x9k2t/">制定時の全文</a>', self.html)
        self.assertNotIn("私權ノ享有", self.html)
        self.assertNotIn("<h2>目次</h2>", self.html)
        self.assertNotIn("n0text00", self.html)
        self.assertFalse(os.path.exists(os.path.join(self.out, "laws", self.RID, "text")))
        self.assertFalse(os.path.exists(os.path.join(self.out, "laws", self.RID, "v", "n0text00")))

    def test_undated_version_page(self):
        html = self.read("v", "7m3x9k2t")
        self.assertIn("<title>民法（施行日未確認の版） | テスト</title>", html)
        self.assertIn("施行日未確認の版（制定時）", html)
        self.assertIn("<strong>施行日未確認の版です。</strong>今の条文としては扱っていません。", html)
        self.assertIn("<dd>確定していない（施行期日を定める勅令と未照合）</dd>", html)
        self.assertIn("私權ノ享有ハ出生ニ始マル", html)
        self.assertIn('<meta name="robots" content="noindex">', html)
        self.assertNotIn("今の条文のリンクをコピー", html)
        self.assertNotIn('aria-label="前後の版"', html)
        self.assertNotIn("今の条文を見る", html)

    def test_undated_unit_page(self):
        html = self.read("v", "7m3x9k2t", "text", "main", "article", "1")
        self.assertIn("<title>第一條 民法（施行日未確認の版） | テスト</title>", html)
        self.assertIn('<meta name="description" content="施行日未確認の版。私權ノ享有ハ出生ニ始マル">', html)
        self.assertIn("<strong>施行日未確認の版です。</strong>", html)
        self.assertIn('<meta name="robots" content="noindex">', html)
        self.assertNotIn("の変遷</h2>", html)
        self.assertNotIn("今の条文のリンクをコピー", html)
        self.assertEqual([label for _, label in copy_links(html)], ["施行日未確認の版のリンクをコピー"])
        self.assertNotIn(f"/laws/{self.RID}/text/", html)

    def test_undated_amended_revision_has_no_amendment_page(self):
        """改正法による版でも、施行日が確定しなければ改正ページを作らず、版ページからリンクしない。"""
        html = self.read("v", "a1mend00")
        self.assertIn("施行日未確認の版（明治三十一年法律第九号による改正後）", html)
        self.assertNotIn("この版を作った改正", html)
        self.assertNotIn("/amendments/", html)
        self.assertFalse(os.path.exists(os.path.join(self.out, "laws", self.RID, "amendments")))
        self.assertFalse(os.path.exists(os.path.join(self.out, "laws", "18980621-law-9")))

    def test_undated_pages_not_in_sitemap(self):
        self.assertNotIn("7m3x9k2t", self.read_sitemap())

    def test_internal_links_resolve(self):
        self.assertEqual(broken_links(self.out), [])


def broken_links(out: str) -> list[tuple[str, str]]:
    """`/base/`で始まるサイト内のリンクのうち、行き先のページがないもの。"""
    broken = []
    for d, _, files in os.walk(out):
        for name in (f for f in files if f.endswith(".html")):
            page = os.path.join(d, name)
            with open(page, encoding="utf-8") as f:
                html = f.read()
            for href in re.findall(r'(?:href|src)="(/base/[^"#?]*)', html):
                target = os.path.join(out, *href[len("/base/"):].split("/"))
                if not (os.path.isfile(target) or os.path.isfile(os.path.join(target, "index.html"))):
                    broken.append((os.path.relpath(page, out), href))
    return broken


@pk.needs_validator
class UnconfirmedLawSite(unittest.TestCase):
    """収録を確認していない法令。施行日の確定した版があっても、どれも今の条文としない（docs/policy.md「収録を確認していない法令」）。

    `7m3x9k2t`（制定）と`a1mend00`は施行済み、`f2ture00`はまだ施行されていない。
    """

    RID = "18960427-law-89"

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="loj-root-")
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        write_fixture(cls.root, cls.RID, f"""schemaVersion: loj-history/v1alpha1
record:
  id: {cls.RID}
  label: 民法
sources: []
relations:
- id: rel-amend
  kind: amends
  from:
    id: 18990101-law-1
    label: 明治三十二年法律第一号
  to:
    id: {cls.RID}
  items:
  - id: i1
    scope:
      text: 第一條を改める。
- id: rel-future
  kind: amends
  from:
    id: 20291201-law-1
    label: 令和十一年法律第一号
  to:
    id: {cls.RID}
  items:
  - id: i1
    scope:
      text: 第一條を改める。
revisions:
- id: 7m3x9k2t
  label: 制定時
  origin: enactment
  effective:
    state: date
    precision: day
    value: '1898-07-16'
  text:
    status: complete
  status: active
- id: a1mend00
  label: 改正後
  basedOn: 7m3x9k2t
  basis:
  - relation: rel-amend
  effective:
    state: date
    precision: day
    value: '1900-01-01'
  text:
    status: complete
  status: active
- id: f2ture00
  label: 施行前の改正後
  basedOn: a1mend00
  basis:
  - relation: rel-future
  effective:
    state: date
    precision: day
    value: '2030-01-01'
  text:
    status: complete
  status: active
coverage:
  state: unconfirmed
  knownGaps:
  - text: 明治三十三年以後の改正は未収録
""", ["7m3x9k2t", "a1mend00", "f2ture00"])
        cfg = b.Config("https://example.org", "/base", "テスト", [cls.RID])
        cls.laws, cls.site = b.build(cls.root, cls.out, cfg, dt.date(2026, 12, 6))
        cls.html = cls.read("")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)
        shutil.rmtree(cls.out, ignore_errors=True)

    def test_pending_notice(self):
        """収録を確認していない法令でも、版の帯は今日で変わるので、法令・版のページには知らせを埋め込む。
        トップページはその法令の今の条文を示さないので、埋め込まない（docs/policy.md「今の版」）。"""
        self.assertIn('<li data-from="2030-01-01" hidden>', self.html)
        self.assertIn('<li data-from="2030-01-01" hidden>', self.read("v", "a1mend00"))
        with open(os.path.join(self.out, "index.html"), encoding="utf-8") as f:
            self.assertNotIn("data-pending", f.read())

    @classmethod
    def read(cls, *parts: str) -> str:
        with open(os.path.join(cls.out, "laws", cls.RID, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_no_current_revision(self):
        law = self.laws[0]
        self.assertEqual(law.latest.id, "a1mend00")
        self.assertIsNone(law.current)
        self.assertEqual(law.original_title, "民法")

    def test_law_page_has_no_current_text(self):
        self.assertIn('<strong class="notice-head">今の条文は掲載していない</strong>', self.html)
        self.assertNotIn('class="current-line"', self.html)
        self.assertNotIn('<span class="chip">今の条文</span>', self.html)
        self.assertNotIn("<h2>今の条文</h2>", self.html)
        self.assertNotIn("<h2>目次</h2>", self.html)
        self.assertNotIn("私權ノ享有", self.html)
        self.assertNotIn("今の条文の全文", self.html)
        self.assertIn('<meta name="description" content="民法（明治二十九年法律第八十九号）と、収録している改正履歴です。">',
                      self.html)

    def test_law_page_links_every_revision(self):
        for rev_id in ("7m3x9k2t", "a1mend00", "f2ture00"):
            self.assertIn(f'href="/base/laws/{self.RID}/v/{rev_id}/"', self.html)
        self.assertIn(f'href="/base/laws/{self.RID}/at/"', self.html)
        self.assertIn("に施行される改正があります", self.html)

    def test_no_current_unit_pages(self):
        self.assertFalse(os.path.exists(os.path.join(self.out, "laws", self.RID, "text")))

    def test_version_bands(self):
        self.assertIn("<strong>今の条文か不明です。</strong>この法令は途中の改正までしか収録していません。",
                      self.read("v", "a1mend00"))
        old = self.read("v", "7m3x9k2t")
        self.assertIn("<strong>今の条文ではありません。</strong>", old)
        self.assertIn("に施行された版です。", old)
        self.assertNotIn("前日まで", old)
        self.assertNotIn("今の条文を見る", old)
        self.assertIn("<strong>まだ施行されていない版です。</strong>", self.read("v", "f2ture00"))
        for rev_id in ("7m3x9k2t", "a1mend00", "f2ture00"):
            self.assertNotIn("今の条文の版です", self.read("v", rev_id))

    def test_unit_band(self):
        for rev_id in ("7m3x9k2t", "a1mend00", "f2ture00"):
            html = self.read("v", rev_id, "text", "main", "article", "1")
            self.assertIn("<strong>今の条文と同じか不明です。</strong>", html)
            self.assertNotIn("今の条文と同じです", html)
            self.assertNotIn("今の条文のリンクをコピー", html)
            self.assertNotIn(f"/laws/{self.RID}/text/", html)

    def test_home_page(self):
        with open(os.path.join(self.out, "index.html"), encoding="utf-8") as f:
            self.assertNotIn("今の条文:", f.read())

    def test_not_in_sitemap(self):
        self.assertEqual([u for u in self.site.sitemap if f"/laws/{self.RID}/" in u], [])

    def test_internal_links_resolve(self):
        self.assertEqual(broken_links(self.out), [])


GAP_HISTORY = """schemaVersion: loj-history/v1alpha1
record:
  id: {rid}
  label: 民法
sources: []
relations:
- id: rel-a
  kind: amends
  from:
    id: 18990101-law-1
    label: 明治三十二年法律第一号
  to:
    id: {rid}
  items:
  - id: i1
    scope:
      text: 第一條を改める。
- id: rel-gap
  kind: amends
  from:
    id: 19090101-law-2
    label: 明治四十二年法律第二号
  to:
    id: {rid}
  items:
  - id: i1
    scope:
      text: 第二條を改める。
- id: rel-after
  kind: amends
  from:
    id: 19190101-law-3
    label: 大正八年法律第三号
  to:
    id: {rid}
  items:
  - id: i1
    scope:
      text: 第一條を改める。
- id: rel-future
  kind: amends
  from:
    id: 20291201-law-4
    label: 令和十一年法律第四号
  to:
    id: {rid}
  items:
  - id: i1
    scope:
      text: 第一條を改める。
revisions:
- id: 7m3x9k2t
  label: 制定時
  origin: enactment
  effective: {{state: date, precision: day, value: '1898-07-16'}}
  text: {{status: complete}}
  status: active
- id: a1mend00
  label: 改正後
  basedOn: 7m3x9k2t
  basis:
  - relation: rel-a
  effective: {{state: date, precision: day, value: '1900-01-01'}}
  text: {{status: complete}}
  status: active
- id: g4p00000
  label: 本文のない改正後
  basedOn: a1mend00
  basis:
  - relation: rel-gap
  effective: {{state: date, precision: day, value: '1910-01-01'}}
  text: {{status: absent}}
  status: active
- id: r3sume00
  label: その後の改正後
  basedOn: g4p00000
  basis:
  - relation: rel-after
  effective: {{state: date, precision: day, value: '1920-01-01'}}
  text: {{status: complete}}
  status: active
- id: f2ture00
  label: 施行前の改正後
  basedOn: r3sume00
  basis:
  - relation: rel-future
  effective: {{state: date, precision: day, value: '2030-01-01'}}
  text: {{status: absent}}
  status: active
coverage:
  state: confirmed
"""


@pk.needs_validator
class TextlessRevisionSite(unittest.TestCase):
    """施行日の確定した、本文のない版（docs/policy.md「本文のない版」）。手元のcheckoutによらず、作った正本で確かめる。

    `g4p00000`（1910年施行）と`f2ture00`（2030年施行）は本文がない。`r3sume00`（1920年施行）は`g4p00000`を基礎とする。
    本文のない版が施行されている日（1915年）と、その後の版が施行されている日（2026年）に作る。
    """

    RID = "18960427-law-89"

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="loj-root-")
        write_fixture(cls.root, cls.RID, GAP_HISTORY.format(rid=cls.RID), ["7m3x9k2t", "a1mend00", "r3sume00"])
        cls.outs, cls.laws, cls.sites = {}, {}, {}
        for year, today in (("gap", dt.date(1915, 1, 1)), ("now", dt.date(2026, 12, 6))):
            out = tempfile.mkdtemp(prefix="loj-site-")
            laws, site = b.build(cls.root, out, b.Config("https://example.org", "/base", "テスト", [cls.RID]), today)
            cls.outs[year], cls.laws[year], cls.sites[year] = out, laws[0], site

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)
        for out in cls.outs.values():
            shutil.rmtree(out, ignore_errors=True)

    def read(self, when: str, *parts: str) -> str:
        with open(os.path.join(self.outs[when], "laws", self.RID, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def exists(self, when: str, *parts: str) -> bool:
        return os.path.exists(os.path.join(self.outs[when], "laws", self.RID, *parts))

    # ---- どの日でも

    def test_listed_in_order(self):
        for when in ("gap", "now"):
            with self.subTest(when=when):
                self.assertEqual([r.id for r in self.laws[when].revs],
                                 ["7m3x9k2t", "a1mend00", "g4p00000", "r3sume00", "f2ture00"])

    def test_no_version_pages(self):
        for when in ("gap", "now"):
            for rev_id in ("g4p00000", "f2ture00"):
                with self.subTest(when=when, rev=rev_id):
                    self.assertFalse(self.exists(when, "v", rev_id))
                    self.assertNotIn(f"/v/{rev_id}/", self.read(when))

    def test_timeline(self):
        html = self.read("now")
        self.assertEqual(html.count('<span class="chip">本文未収録</span>'), 2)
        self.assertIn('href="/base/laws/18960427-law-89/amendments/19090101-law-2/"', html)

    def test_amendment_pages_without_comparison(self):
        for when in ("gap", "now"):
            with self.subTest(when=when):
                html = self.read(when, "amendments", "19090101-law-2")
                self.assertIn("<p>改正後の本文を収録していないため、新旧対照はありません。</p>", html)
                self.assertIn("改正後の本文は未収録", html)
                self.assertIn('href="/base/laws/18960427-law-89/v/a1mend00/">改正前の全文', html)
                after = self.read(when, "amendments", "19190101-law-3")
                self.assertIn("<p>改正前の本文を収録していないため、新旧対照はありません。</p>", after)
                self.assertIn("改正前の本文は未収録", after)
                for page in (html, after):
                    self.assertRegex(page, r'<meta name="description" content="[^"]*施行）の記録です。">')
                    self.assertNotIn('class="cmp-table"', page)
                    self.assertNotIn("本文の比較から自動で作成", page)
                    self.assertNotIn("変更箇所", page)

    def test_amendment_based_on_textless_compares_nothing(self):
        rev = self.laws["now"].rev("r3sume00")
        self.assertFalse(rev.comparable)
        self.assertEqual(rev.changes, [])
        self.assertEqual(rev.headline["by"], "title")

    def test_date_page(self):
        for when in ("gap", "now"):
            with self.subTest(when=when):
                html = self.read(when, "at")
                self.assertIn("（本文未収録）</td>", html)
                table = json.loads(re.search(r'<script type="application/json" id="at-table">(.*?)</script>', html).group(1))
                self.assertIn(["1910-01-01", "g4p00000", "明治四十二年法律第二号による改正後", "1910年（明治43年）1月1日"],
                              table)
                self.assertIn(["1900-01-01", "a1mend00", "明治三十二年法律第一号による改正後", None], table)

    def test_internal_links_resolve(self):
        for when in ("gap", "now"):
            with self.subTest(when=when):
                self.assertEqual(broken_links(self.outs[when]), [])

    # ---- 本文のない版が施行されている日

    def test_no_current_revision_during_gap(self):
        law = self.laws["gap"]
        self.assertEqual(law.gap.id, "g4p00000")
        self.assertIsNone(law.current)
        self.assertEqual(law.original_title, "民法")
        self.assertFalse(self.exists("gap", "text"))

    def test_law_page_during_gap(self):
        html = self.read("gap")
        self.assertIn('<strong class="notice-head">今の条文は掲載していない</strong>'
                      "1910年（明治43年）1月1日施行の改正の本文を収録していないため、今の条文を示せません。", html)
        self.assertNotIn('class="current-line"', html)
        self.assertNotIn("<h2>今の条文</h2>", html)
        self.assertNotIn("私權ノ享有", html)
        self.assertIn('<meta name="robots" content="noindex">', html)
        self.assertNotIn("の今の条文と", html)
        self.assertEqual([u for u in self.sites["gap"].sitemap if u.endswith(f"/laws/{self.RID}/")], [])

    def test_amendment_pages_indexed_during_gap(self):
        """法令ページを検索エンジンに載せないときも、改正ページは記録を出すので載せる。"""
        for amending in ("18990101-law-1", "19090101-law-2", "19190101-law-3"):
            with self.subTest(amending=amending):
                self.assertIn(f"https://example.org/base/laws/{self.RID}/amendments/{amending}/", self.sites["gap"].sitemap)
                self.assertNotIn('<meta name="robots" content="noindex">', self.read("gap", "amendments", amending))

    def test_version_band_before_gap(self):
        html = self.read("gap", "v", "a1mend00")
        self.assertIn("<strong>今の条文ではありません。</strong>1900年（明治33年）1月1日から"
                      "1910年（明治43年）1月1日の前日までの条文です。</div>", html)
        self.assertNotIn("今の条文を見る", html)
        self.assertIn("<span>次の版（1910年（明治43年）1月1日。本文未収録）→</span>", html)

    def test_unit_band_during_gap(self):
        html = self.read("gap", "v", "a1mend00", "text", "main", "article", "1")
        self.assertIn("<strong>今の条文と同じか不明です。</strong>1910年（明治43年）1月1日施行の改正の本文を収録していません。",
                      html)
        self.assertNotIn(f"/laws/{self.RID}/text/", html)

    def test_future_version_during_gap(self):
        self.assertIn("<strong>まだ施行されていない版です。</strong>", self.read("gap", "v", "r3sume00"))
        self.assertIn("<span>← 前の版（1910年（明治43年）1月1日。本文未収録）</span>",
                      self.read("gap", "v", "r3sume00"))

    # ---- その後の版が施行されている日

    def test_current_after_gap(self):
        law = self.laws["now"]
        self.assertIsNone(law.gap)
        self.assertEqual(law.current.id, "r3sume00")
        self.assertIn('class="current-line"', self.read("now"))
        self.assertIn(f"https://example.org/base/laws/{self.RID}/", self.sites["now"].sitemap)
        self.assertIn("<strong>今の条文の版です。</strong>", self.read("now", "v", "r3sume00"))

    def test_unit_history_across_gap(self):
        html = self.read("now", "text", "main", "article", "1")
        hist = html[html.index("の変遷</h2>"):]
        order = ["明治四十二年法律第二号</a>による改正", "本文を収録していないため、変更の有無は不明です。",
                 "大正八年法律第三号</a>による改正の後", "前の版の本文を収録していないため、比較できません。"]
        self.assertIn(order[0], hist)
        # 新しい順に並べるので、本文のない版は、その後の版より下にある
        self.assertLess(hist.index(order[2]), hist.index(order[0]))
        self.assertIn(order[1], hist)
        self.assertIn(order[3], hist)
        self.assertNotIn(f"/v/g4p00000/", hist)

    def test_pending_textless_links_amendment(self):
        html = self.read("now")
        self.assertIn('<li data-from="2030-01-01" hidden><a href="/base/laws/18960427-law-89/amendments/20291201-law-4/">',
                      html)


CIVIL = "18960427-law-89"
HAVE_CIVIL = all(os.path.isdir(os.path.join(ROOT, n)) for n in (CIVIL, "loj-registry"))


class AmendmentDescription(unittest.TestCase):
    """改正ページの説明の公布日（docs/policy.md「検索やSNSで出る説明」）。"""

    def test_promulgation_date(self):
        site = b.Site(b.Config("https://example.org", "/base", "テスト", []), tempfile.gettempdir(), dt.date(2026, 12, 6))
        template = site.env.get_template("amendment.html")
        for promulgated, expected in (
                ({"value": "2018-06-20"}, "2018年（平成30年）6月20日公布、2020年（令和2年）1月1日施行"),
                ({"value": "2018-06-20", "verification": {"state": "confirmed"}}, "2018年（平成30年）6月20日公布、2020年（令和2年）1月1日施行"),
                ({"value": "2018-06-20", "verification": {"state": "unverified"}}, "2020年（令和2年）1月1日施行"),
                ({}, "2020年（令和2年）1月1日施行")):
            with self.subTest(promulgated=promulgated):
                context = template.new_context(dict(law={"title": "甲法"}, rev={"date": "2020-01-01"}, rel={}, compare=[],
                                                    amending_label=lambda _: "乙法", promulgated=promulgated))
                self.assertEqual("".join(template.blocks["description"](context)),
                                 f"乙法による甲法の改正（{expected}）の新旧対照と記録です。")


class ChangeSummaryMacro(unittest.TestCase):
    """改正ページの概要（macros.htmlの`change_summary`）。項目が多ければ畳む（#71）。"""

    def render(self, parts: list[str], fold: int = 3) -> str:
        site = b.Site(b.Config("https://example.org", "/base", "テスト", []), tempfile.gettempdir(), dt.date(2026, 12, 6))
        return site.env.from_string('{% import "macros.html" as m %}{{ m.change_summary(parts, fold) }}').render(
            parts=parts, fold=fold)

    def test_few_parts_inline(self):
        html = self.render(["第一条（追加1）", "第三条（変更1）"])
        self.assertIn('<p class="summary">変更箇所: 第一条（追加1）、第三条（変更1）</p>', html)
        self.assertNotIn("<details", html)

    def test_many_parts_folded(self):
        parts = [f"第{n}条（変更1）" for n in "一三五七"]
        html = self.render(parts)
        self.assertIn('<details class="fold summary"><summary>変更箇所（4項目）</summary>', html)
        self.assertIn("第一条（変更1）、第三条（変更1）、第五条（変更1）、第七条（変更1）", html)

    def test_no_parts(self):
        self.assertEqual(self.render([]).strip(), "")


@pk.needs_validator
@unittest.skipIf(os.name == "nt", "Windowsでは範囲の削除条のページを作れない")
@unittest.skipUnless(HAVE_CIVIL, "民法・登録台帳のcheckoutがない")
class CivilCodeSite(unittest.TestCase):
    """民法の正本で、収録を確認していない法令として、版を版ページにだけ出すことを確かめる。

    民法は、制定時の版（7m3x9k2t）・明治31年法律第9号による改正後の版（6pjxqbkh）から
    途中の版までを収録しており、収録を確認していない。範囲の削除条（article/14:18）を含むため、
    Windowsでは飛ばす。
    """

    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        cls.addClassCleanup(shutil.rmtree, cls.out, ignore_errors=True)
        cfg = b.Config("https://example.org", "/base", "テスト", [CIVIL])
        cls.laws, cls.site = b.build(ROOT, cls.out, cfg, dt.date(2026, 12, 6))

    def read(self, *parts):
        with open(os.path.join(self.out, "laws", CIVIL, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_no_current_text(self):
        law = self.laws[0]
        self.assertEqual([r.id for r in law.revs[:2]], ["7m3x9k2t", "6pjxqbkh"])     # 同日は basedOn の順
        self.assertGreater(len(law.revs), 2)
        self.assertTrue(any(u.id == "main/article/14:18" for r in law.revs for u in r.units()))
        self.assertEqual(law.undated, [])
        self.assertIsNone(law.current)
        self.assertFalse(os.path.exists(os.path.join(self.out, "laws", CIVIL, "text")))

    def test_revision_bands(self):
        last = self.laws[0].latest
        self.assertIsNotNone(last)
        self.assertTrue(last.has_text)
        self.assertIn("<strong>今の条文ではありません。</strong>", self.read("v", "7m3x9k2t"))
        self.assertIn("<strong>今の条文か不明です。</strong>", self.read("v", last.id))
        self.assertIn("<strong>今の条文と同じか不明です。</strong>",
                      self.read("v", last.id, "text", "main", "article", "725"))

    def test_not_in_sitemap(self):
        self.assertEqual([u for u in self.site.sitemap if f"/laws/{CIVIL}/" in u], [])
        with open(os.path.join(self.out, "laws", CIVIL, "index.html"), encoding="utf-8") as f:
            self.assertIn('<meta name="robots" content="noindex">', f.read())

    def test_entry_lists_as_partial(self):
        """入口のページでは、収録した法令でなく、一部の版のみ収録した法令に並べ、記録した最後の版の施行日を示す（#68）。"""
        with open(os.path.join(self.out, "index.html"), encoding="utf-8") as f:
            html = f.read()
        laws = html[html.index('id="laws"'):html.index('id="help"')]
        self.assertNotIn("<h3>収録済法令</h3>", laws)
        self.assertIn("<h3>一部の版のみ収録した法令</h3>", laws)
        self.assertIn(f'<a class="law-name" href="/base/laws/{CIVIL}/">民法</a>', laws)
        last = self.laws[0].latest
        self.assertIsNotNone(last)
        self.assertTrue(last.has_text)
        self.assertIn(f"{dates.jp(last.date)}施行の版まで", laws)
        # 見本の法令（祝日法）を載せない設定なので、見本の頁は出さない
        sources = html[html.index('id="sources"'):html.index('id="egov"')]
        self.assertNotIn('class="sources"', sources)
        self.assertNotIn("たとえば", sources)        # 見本を導く文も出さない
        self.assertIn("各ページの「出典」に示しています。", sources)

    def test_site_js_marks_of_division_band(self):
        """site.jsの使う帯の印。tests/test_site_js.pyの試験のページはこれと同じ印で作る。"""
        with open(os.path.join(self.out, "laws", CIVIL, "v", "7m3x9k2t", "index.html"), encoding="utf-8") as f:
            page = f.read()
        band = page[page.index('<div class="division-band" data-division-band hidden>'):]
        band = band[:band.index("</nav>")]
        self.assertIn('<p class="division-band-trail" aria-hidden="true"></p>', band)
        self.assertIn('<button type="button" class="division-band-open" popovertarget="division-pop">', band)
        self.assertIn('<nav class="division-pop division-nav" id="division-pop" popover', band)
        links = re.findall(r'<a href="#([^"]+)"', band)
        self.assertTrue(links)
        text = page[page.index('<div class="law-text">'):]
        ids = set(re.findall(r'\sid="([^"]+)"', text))
        self.assertEqual([i for i in links if i not in ids], [])
        trails = re.findall(r'data-trail="([^"]*)"', text)
        self.assertIn("", trails)                   # 分類を閉じる印
        named = [t for t in trails if t]
        self.assertTrue(named)
        self.assertEqual([i for t in named for i in t.split(" ") if i not in ids], [])

    def test_large_amendment_summary_is_short(self):
        """条を422加えた改正の一言と概要が、条を一つずつ並べず短いことを確かめる（#71）。"""
        lead = self.read("amendments", "rbxfmts7nw")
        lead = lead[lead.index('<section class="block lead">'):]
        lead = lead[:lead.index("</section>")]
        self.assertIn("民法第四編第五編（明治三十一年法律第九号）による改正（422か所）", lead)
        self.assertIn("変更箇所: 第七百二十五條〜第千百四十六條（422か条、", lead)
        self.assertLess(len(lead), 600)
        self.assertEqual(lead.count("第七百二十六條"), 0)


@pk.needs_validator
class MergedCellsSite(unittest.TestCase):
    """結合したセルのある表と、e-Gov法令検索へのリンク（docs/policy.md「表」「e-Gov法令検索へのリンク」）。

    改正で、上欄が二行に掛かる組に一行を加え、もう一行の下欄を改める。
    """

    RID = "18960427-law-89"
    ROWS = {"7m3x9k2t": [("aaaa", [("第一項", "rowspan=2"), "皇太子", "皇嗣"]), ("bbbb", ["皇孫", "皇嗣の子"]),
                         ("cccc", [("備考", "colspan=2"), "なし"])],
            "a1mend00": [("aaaa", [("第一項", "rowspan=3"), "皇太子", "皇嗣"]), ("bbbb", ["皇孫", "皇嗣の孫"]),
                         ("dddd", ["東宮", "皇嗣の宮"]), ("cccc", [("備考", "colspan=2"), "なし"])]}

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="loj-root-")
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        write_fixture(cls.root, cls.RID, f"""schemaVersion: loj-history/v1alpha1
record:
  id: {cls.RID}
  label: 民法
sources: []
relations:
- id: rel-amend
  kind: amends
  from:
    id: 18980621-law-9
    label: 明治三十一年法律第九号
  to:
    id: {cls.RID}
  items: []
revisions:
- id: 7m3x9k2t
  label: 制定時
  origin: enactment
  effective:
    state: date
    precision: day
    value: '1898-07-16'
  text:
    status: complete
  status: active
- id: a1mend00
  label: 改正後
  basedOn: 7m3x9k2t
  basis:
  - relation: rel-amend
  effective:
    state: date
    precision: day
    value: '1900-01-01'
  text:
    status: complete
  status: active
coverage:
  state: confirmed
""", list(cls.ROWS))
        for rev, rows in cls.ROWS.items():
            with open(os.path.join(cls.root, cls.RID, "versions", rev, "main.md"), "a", encoding="utf-8", newline="\n") as f:
                f.write("#### 第三條\n" + pk.PARA.format(1, "次の表のとおり読み替える。\n" + pk.table(rows)))
        cls.build()

    @classmethod
    def build(cls):
        b.build(cls.root, cls.out, b.Config("https://example.org", "", "テスト", [cls.RID]), dt.date(2026, 12, 6))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)
        shutil.rmtree(cls.out, ignore_errors=True)

    def read(self, *parts: str) -> str:
        with open(os.path.join(self.out, "laws", self.RID, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_table_on_text_pages(self):
        """法令ページ・版ページ・条ページ・版の中の条で、セルを結合したまま出し、続く欄の字を繰り返さない。"""
        for parts, span in (((), 3), (("v", "a1mend00"), 3), (("text", "main", "article", "3"), 3),
                            (("v", "7m3x9k2t"), 2), (("v", "7m3x9k2t", "text", "main", "article", "3"), 2)):
            with self.subTest(parts):
                html = self.read(*parts)
                table = html[html.index('<table class="law-table has-spans"'):html.index("</table>")]
                self.assertIn(f'<td rowspan="{span}">第一項</td><td>皇太子</td><td>皇嗣</td>', table)
                self.assertIn('<td colspan="2">備考</td><td>なし</td>', table)
                self.assertEqual(table.count("第一項"), 1)

    def test_comparison(self):
        """新旧対照の行に、続く欄の字を、本文と区別して補う。結合の範囲だけが変わった行は畳む。"""
        html = self.read("amendments", "18980621-law-9")
        carried = '<span class="carried">（第一項）</span>'
        self.assertIn(f'<td class="old">{carried} ｜ 皇孫 ｜ 皇嗣の<mark class="chg">子</mark></td>', html)
        self.assertIn(f'<td class="new">{carried} ｜ 皇孫 ｜ 皇嗣の<mark class="chg">孫</mark></td>', html)
        self.assertRegex(html, r'<td class="new"><span class="carried">（</span><span class="carried"><mark class="chg">第一項</mark></span>'
                               r'<span class="carried">）</span><mark class="chg"> ｜ 東宮 ｜ 皇嗣の宮</mark></td>')
        self.assertNotIn("皇太子", html)
        self.assertEqual(html.count("（変更のない表の行 1）"), 2)

    def test_only_merging_differs(self):
        """字が同じで結合だけが違う版を、同じ条文としない（帯・変遷・新旧対照）。"""
        path = os.path.join(self.root, self.RID, "versions", "a1mend00", "main.md")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        old, new = pk.table(self.ROWS["a1mend00"]), pk.table([
            ("aaaa", ["第一項", "皇太子", "皇嗣"]), ("bbbb", ["第一項", "皇孫", "皇嗣の子"]), self.ROWS["7m3x9k2t"][2]])
        self.assertIn(old, text)
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace(old, new))
            self.build()
            unit = self.read("v", "7m3x9k2t", "text", "main", "article", "3")
            self.assertNotIn("今の条文と同じです", unit)
            self.assertIn("今の条文と同じです", self.read("v", "7m3x9k2t", "text", "main", "article", "1"))
            self.assertIn("1900年（明治33年）1月1日", unit[unit.index("この条の変遷"):])
            html = self.read("amendments", "18980621-law-9")
            self.assertIn("（変更のない表の行 3）", html)
            self.assertIn("（文字は同じで、表の欄の結合のみ異なる）", html)
            self.assertNotIn("変更箇所", html)
        finally:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            self.build()

    def test_egov_link(self):
        """法令IDは、登録台帳の確かめた外部識別子からだけ読む。"""
        path = os.path.join(self.root, "loj-registry", "records", f"{self.RID}.yaml")
        with open(path, encoding="utf-8") as f:
            record = f.read()
        self.assertNotIn("外部サイト", self.read())
        item = "- {{issuer: {}, kind: {}, value: {}, evidence: [], verification: {{state: {}}}}}\n"
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write("externalIds:\n" + item.format("egov", "law", "129AC0000000089", "confirmed")
                        + item.format("egov", "law", "000AC0000000001", "unverified")
                        + item.format("other", "law", "000AC0000000002", "confirmed"))
            self.build()
            html = self.read()
            self.assertIn('<dt>外部サイト</dt><dd><a class="ext" href="https://laws.e-gov.go.jp/law/129AC0000000089" '
                          'rel="noopener">e-Gov法令検索の同じ法令</a>（LoJの本文の出典ではない）</dd>', html)
            self.assertNotIn("000AC", html)
            self.assertNotIn("e-gov.go.jp", self.read("v", "a1mend00"))
        finally:
            with open(path, "w", encoding="utf-8") as f:
                f.write(record)
            self.build()


IMPERIAL = "qzsqt2agfh"
HAVE_IMPERIAL = all(os.path.isdir(os.path.join(ROOT, n)) for n in (IMPERIAL, "loj-registry"))


@pk.needs_validator
@unittest.skipIf(os.name == "nt", "Windowsでは範囲の削除条のページを作れない")
@unittest.skipUnless(HAVE_IMPERIAL, "皇室典範・登録台帳のcheckoutがない")
class ImperialHouseLawSite(unittest.TestCase):
    """皇室典範の正本で、適用の条件がある版、範囲の削除条、結合したセルのある表を確かめる。"""

    LAST = "m6c3atnf"  # 令和8年法律第66号による改正後

    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        cls.addClassCleanup(shutil.rmtree, cls.out, ignore_errors=True)
        cfg = b.Config("https://example.org", "/base", "テスト", [IMPERIAL])
        cls.laws, cls.site = b.build(ROOT, cls.out, cfg, dt.date(2026, 12, 26))

    def read(self, *parts):
        with open(os.path.join(self.out, "laws", IMPERIAL, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_revisions(self):
        ids = [r.id for r in self.laws[0].revs]
        self.assertEqual(ids[:4], ["gcczzq4m", "se0vma4c", "gwr9arfj", self.LAST])
        self.assertEqual(self.laws[0].unlisted, [])

    def test_conditions(self):
        """適用の条件がある版には知らせを出し、原文を版ページと改正ページに出す（docs/policy.md「適用の条件がある版」）。"""
        text = "この法律の施行の際における内親王又は女王（以下「施行時内親王等」という。）が"
        page = self.read("v", self.LAST)
        self.assertIn('<a href="#conditions">定めの原文を見る</a>', page)
        self.assertIn('id="conditions"', page)
        self.assertIn(f'<blockquote class="condition">{text}', page)
        self.assertIn(text, self.read("amendments", "65rk8fk2p8"))
        self.assertIn(f'<a href="/base/laws/{IMPERIAL}/v/{self.LAST}/#conditions">',
                      self.read("v", self.LAST, "text", "main", "article", "10"))
        self.assertEqual(self.read().count('<span class="chip">適用に特別の定め</span>'), 1)
        self.assertNotIn("特別の定め", self.read("v", "gwr9arfj"))

    def test_conditions_do_not_cover_the_whole_revision(self):
        """版の全体の適用に条件が付いているように読める文を出さない（docs/policy.md「適用の条件がある版」）。"""
        for parts in ((), ("v", self.LAST), ("v", self.LAST, "text", "main", "article", "10"), ("amendments", "65rk8fk2p8")):
            page = self.read(*parts)
            self.assertIn("特別の定め", page)
            self.assertNotIn("適用の条件", page)

    def test_deleted_range(self):
        page = self.read("v", self.LAST, "text", "main", "article", "12:13")
        self.assertIn("第十二条及び第十三条", page)
        self.assertIn("<p>削除</p>", page)
        self.assertIn("で削除された", page)
        html = self.read("amendments", "65rk8fk2p8")
        cmp = html[html.index("<h3>第十二条及び第十三条"):]
        cmp = cmp[:cmp.index("</div>")]
        self.assertNotIn("新設", cmp)
        self.assertIn('<mark class="chg">削除</mark>', cmp)

    def test_table_spans(self):
        page = self.read("v", self.LAST, "text", "main", "article", "38")
        self.assertRegex(page, r'<td rowspan="2">\s*(<[^>]+>)?第一項')
        self.assertIn("<td>六　内親王及び女王\n七　養子皇族男子</td>", page)


CONSTITUTION = "19461103-constitution"
HAVE_CONSTITUTION = all(os.path.isdir(os.path.join(ROOT, n)) for n in (CONSTITUTION, "loj-registry"))


@pk.needs_validator
@unittest.skipUnless(HAVE_CONSTITUTION, "日本国憲法・登録台帳のcheckoutがない")
class ConstitutionSite(unittest.TestCase):
    """日本国憲法の正本で、前文、法令番号のない法令、改正のない法令を確かめる。"""

    REV = "gcbptr34"  # 制定時

    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        cls.addClassCleanup(shutil.rmtree, cls.out, ignore_errors=True)
        cfg = b.Config("https://example.org", "/base", "テスト", [CONSTITUTION])
        cls.laws, cls.site = b.build(ROOT, cls.out, cfg, dt.date(2026, 12, 27))

    def read(self, *parts):
        with open(os.path.join(self.out, "laws", CONSTITUTION, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_previous_law(self):
        """全部改正した前の憲法は載せていないので、リンクせずに名前を示す。"""
        self.assertIn("<div>大日本帝国憲法（明治二十二年二月十一日公布）の全部を改正</div>", self.read())

    def test_files_of_fixed(self):
        """`loj-history/v1alpha1`の`fixed`に並ぶ実体を、版の出典に示す。"""
        page = self.read("v", self.REV)
        self.assertRegex(page, re.escape(sources.REPLICA) + r'[0-9a-f]{64}\.bin" rel="noopener nofollow">1コマ</a> '
                         r'<span class="loc">（JPEG）</span>')
        self.assertIn("原典資料の共通アーカイブ", page)

    def test_current_revision(self):
        self.assertEqual([r.id for r in self.laws[0].revs], [self.REV])
        page = self.read()
        self.assertIn("今の条文", page)
        self.assertNotIn("今の条文は掲載していない", page)

    def test_without_law_number(self):
        """法令番号がないので、公布の日を添える。"""
        page = self.read()
        self.assertIn('<p class="sub">昭和二十一年十一月三日公布</p>', page)
        self.assertIn("制定（昭和二十一年十一月三日公布）", page)

    def test_preamble(self):
        """前文は、第一章の前に、版の全文だけに出す。目次の先頭の「前文」から、そこへ飛べる。"""
        page = self.read("v", self.REV)
        text = page[page.index('class="law-title"'):]
        self.assertLess(text.index('<p id="preamble">日本國民は、正當に選擧された國會における代表'), text.index("第一章"))
        self.assertEqual(page.count('id="preamble"'), 1)
        toc = self.read()
        toc = toc[toc.index('class="unit-toc"'):]
        self.assertRegex(toc, rf'^class="unit-toc">\s*<li><a href="/base/laws/{CONSTITUTION}/v/{self.REV}/#preamble">'
                              '<span class="ulabel">前文</span><span class="upre">日本國民は、正當に')
        self.assertEqual(toc.count(">前文</span>"), 1)


ERA_NAME = "d29fegjvfh"
HAVE_ERA_NAME = all(os.path.isdir(os.path.join(ROOT, n)) for n in (ERA_NAME, "loj-registry"))


@pk.needs_validator
@unittest.skipUnless(HAVE_ERA_NAME, "元号法・登録台帳のcheckoutがない")
class EraNameActSite(unittest.TestCase):
    """元号法の正本で、本則に条がなく項だけの法令を確かめる。"""

    REV = "gs8jnwgz"  # 制定時

    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        cls.addClassCleanup(shutil.rmtree, cls.out, ignore_errors=True)
        cfg = b.Config("https://example.org", "/base", "テスト", [ERA_NAME])
        cls.laws, cls.site = b.build(ROOT, cls.out, cfg, dt.date(2026, 12, 28))

    def read(self, *parts):
        with open(os.path.join(self.out, "laws", ERA_NAME, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_current_revision(self):
        self.assertEqual([r.id for r in self.laws[0].revs], [self.REV])
        page = self.read()
        self.assertIn("今の条文", page)
        self.assertNotIn("今の条文は掲載していない", page)

    def test_paragraphs_of_main_provision(self):
        """本則の項を法令ページに出し、項ごとのページへつなぐ。"""
        page = self.read()
        for n, text in ((1, "１　元号は、政令で定める。"), (2, "２　元号は、皇位の継承があつた場合に限り改める。")):
            self.assertIn(f'id="main/paragraph/{n}"', page)
            self.assertIn(f'href="/base/laws/{ERA_NAME}/text/main/paragraph/{n}/"', page)
            self.assertIn(f"<p>{text}</p>", page)
            self.assertIn(f"<p>{text}</p>", self.read("text", "main", "paragraph", str(n)))


FLAG_AND_ANTHEM = "9j331epxx7"
HAVE_FLAG_AND_ANTHEM = all(os.path.isdir(os.path.join(ROOT, n)) for n in (FLAG_AND_ANTHEM, "loj-registry"))


@pk.needs_validator
@unittest.skipUnless(HAVE_FLAG_AND_ANTHEM, "国旗及び国歌に関する法律・登録台帳のcheckoutがない")
class FlagAndAnthemActSite(unittest.TestCase):
    """国旗及び国歌に関する法律の正本で、ルビ・図・項の見出しのある法令を確かめる。"""

    REV = "q99t5nvf"  # 制定時

    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        cls.addClassCleanup(shutil.rmtree, cls.out, ignore_errors=True)
        cfg = b.Config("https://example.org", "/base", "テスト", [FLAG_AND_ANTHEM])
        cls.laws, cls.site = b.build(ROOT, cls.out, cfg, dt.date(2026, 12, 30))

    def read(self, *parts):
        with open(os.path.join(self.out, "laws", FLAG_AND_ANTHEM, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_current_revision(self):
        self.assertEqual([r.id for r in self.laws[0].revs], [self.REV])
        self.assertEqual(self.laws[0].current.id, self.REV)
        page = self.read()
        self.assertIn("今の条文", page)
        self.assertNotIn("今の条文は掲載していない", page)

    def test_ruby_and_captions(self):
        page = self.read()
        self.assertIn("旗<ruby>竿<rp>（</rp><rt>ざお</rt><rp>）</rp></ruby>側に", page)
        self.assertEqual(re.findall(r'<p class="para-caption">([^<]+)</p>', page),
                         ["（施行期日）", "（商船規則の廃止）", "（日章旗の制式の特例）"])

    def test_figures(self):
        """日章旗の図と楽譜の位置に案内を出し、版の出典で官報の頁の実体へつなぐ。"""
        page = self.read("v", self.REV)
        self.assertEqual(re.findall(r'<p class="figure-note" id="([^"]+)">', page),
                         ["appendix/annex-1/figure/1", "appendix/annex-2/figure/1"])
        self.assertRegex(page, re.escape(sources.REPLICA) + r"[0-9a-f]{64}\.bin")
        self.assertEqual(broken_links(self.out), [])


ACCESSION_HOLIDAY = "5gy7yv1btg"
HAVE_ACCESSION_HOLIDAY = all(os.path.isdir(os.path.join(ROOT, n)) for n in (ACCESSION_HOLIDAY, "loj-registry"))


@pk.needs_validator
@unittest.skipUnless(HAVE_ACCESSION_HOLIDAY, "即位の日等を休日とする法律・登録台帳のcheckoutがない")
class AccessionHolidayActSite(unittest.TestCase):
    """即位の日等を休日とする法律の正本で、本則が番号のない一項だけで、制定時の版に適用の条件がある法令を確かめる。"""

    REV = "k29sp5s6"  # 制定時

    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        cls.addClassCleanup(shutil.rmtree, cls.out, ignore_errors=True)
        cfg = b.Config("https://example.org", "/base", "テスト", [ACCESSION_HOLIDAY])
        cls.laws, cls.site = b.build(ROOT, cls.out, cfg, dt.date(2026, 12, 30))

    def read(self, *parts):
        with open(os.path.join(self.out, "laws", ACCESSION_HOLIDAY, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_current_revision(self):
        self.assertEqual([r.id for r in self.laws[0].revs], [self.REV])
        self.assertEqual(self.laws[0].current.id, self.REV)
        page = self.read()
        self.assertIn("今の条文", page)
        self.assertNotIn("今の条文は掲載していない", page)
        self.assertIn("天皇の即位の日及び即位礼正殿の儀の行われる日は、休日とする。", page)

    def test_conditions(self):
        """附則第一条の適用の条件を、法令ページから版ページの原文へつなぐ。"""
        self.assertIn(f'href="/base/laws/{ACCESSION_HOLIDAY}/v/{self.REV}/#conditions"', self.read())
        page = self.read("v", self.REV)
        section = page[page.index('id="conditions"'):]
        self.assertNotIn("対象:", section)  # 対象の字句は条件の原文に含まれるので、二度言わない
        self.assertIn("第二条の規定による天皇の即位に関して適用する。</blockquote>", section)
        self.assertEqual(broken_links(self.out), [])


OLD_EDUCATION = "kfyevv8xbz"
NEW_EDUCATION = "dce95bjpjm"
HAVE_OLD_EDUCATION = all(os.path.isdir(os.path.join(ROOT, n)) for n in (OLD_EDUCATION, "loj-registry"))


@pk.needs_validator
@unittest.skipUnless(HAVE_OLD_EDUCATION, "昭和22年制定の教育基本法・登録台帳のcheckoutがない")
class OldBasicActOnEducationSite(unittest.TestCase):
    """昭和22年制定の教育基本法の正本で、全部改正で効力のない法令を確かめる（docs/policy.md「効力のない法令」）。"""

    REV = "nh7mm099"  # 制定時
    ENDED = "2006年（平成18年）12月22日"

    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        cls.addClassCleanup(shutil.rmtree, cls.out, ignore_errors=True)
        cfg = b.Config("https://example.org", "/base", "テスト", [OLD_EDUCATION])
        cls.laws, cls.site = b.build(ROOT, cls.out, cfg, dt.date(2026, 12, 30))

    def read(self, *parts):
        with open(os.path.join(self.out, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def law(self, *parts):
        return self.read("laws", OLD_EDUCATION, *parts)

    def test_no_current_revision(self):
        law = self.laws[0]
        self.assertIsNone(law.current)
        self.assertEqual(law.shown.id, self.REV)
        self.assertEqual((law.end.date, law.end.verb), ("2006-12-22", "全部改正"))

    def test_never_called_current(self):
        """どのページでも、この法令の条文を今の条文と言わない。下部の、選んだ日の一文だけは残る。"""
        for d, _, files in os.walk(os.path.join(self.out, "laws", OLD_EDUCATION)):
            for f in files:
                with self.subTest(page=os.path.relpath(d, self.out)), open(os.path.join(d, f), encoding="utf-8") as h:
                    self.assertNotIn("今の条文", h.read().split('<footer class="site-foot">')[0])

    def test_law_page(self):
        page = self.law()
        notice = page.index("今は効力のない法令です")
        self.assertLess(notice, page.index("最後の条文</h2>"))
        self.assertIn(f'{self.ENDED}施行の<a href="/base/laws/{NEW_EDUCATION}/">教育基本法（平成十八年法律第百二十号）</a>で、全部が改正されました。', page)
        self.assertIn("われらは、さきに、日本國憲法を確定し", page)     # 前文も出す
        self.assertIn(f'<meta name="description" content="教育基本法（昭和二十二年法律第二十五号）は、{self.ENDED}に全部改正され、今は効力がありません。', page)

    def test_bands(self):
        self.assertIn("今は効力のない法令の、最後の条文の版です。", self.law("v", self.REV))
        for parts in (("text", "main", "article", "1"), ("v", self.REV, "text", "main", "article", "1")):
            with self.subTest(parts=parts):
                page = self.law(*parts)
                self.assertIn("今は効力のない法令の条文です。", page)
                self.assertIn('<meta name="description" content="今は効力のない法令の条文。', page)
        self.assertIn("教育基本法（昭和二十二年法律第二十五号）", re.search("<title>(.*?)</title>", self.law("text", "main", "article", "1"))[1])

    def test_copy_link_of_the_last_text(self):
        """最後の条文のページでは、変わることのない版のリンクだけを出す（docs/policy.md「リンクのコピー」）。"""
        for page in (("text", "main", "article", "1"), ("v", self.REV, "text", "main", "article", "1")):
            with self.subTest(page=page):
                links = copy_links(self.law(*page))
                self.assertEqual(len(links), 1)
                self.assertTrue(links[0][0].endswith(f"/v/{self.REV}/text/main/article/1/"), links)
                self.assertRegex(links[0][1], r"^\d+年\d+月\d+日施行の版のリンクをコピー$")

    def test_date_page(self):
        page = self.law("at")
        self.assertIn(f'data-end="2006-12-22" data-end-text="{self.ENDED}全部改正"', page)
        self.assertIn(f"<td>{self.ENDED}</td><td>全部改正（", page)

    def test_lists(self):
        self.assertIn(f"今は効力のない法令: {self.ENDED}全部改正", self.read("laws"))
        self.assertIn(f"改正0件を記録 · {self.ENDED}全部改正（今は効力なし）", self.read())

    def test_amending_law_page(self):
        self.assertIn(f'<a href="/base/laws/{OLD_EDUCATION}/">教育基本法（昭和二十二年法律第二十五号）</a>の全部改正 — {self.ENDED}施行',
                      self.read("laws", NEW_EDUCATION))

    def test_indexed_pages(self):
        base = f"https://example.org/base/laws/{OLD_EDUCATION}/"
        self.assertEqual([u for u in self.site.sitemap if u.startswith(base)], [base])
        self.assertNotIn('content="noindex"', self.law())
        self.assertIn('content="noindex"', self.law("text", "main", "article", "1"))

    def test_internal_links_resolve(self):
        self.assertEqual(broken_links(self.out), [])


@pk.needs_validator
@unittest.skipUnless(HAVE_OLD_EDUCATION and os.path.isdir(os.path.join(ROOT, NEW_EDUCATION)),
                     "昭和22年制定・平成18年制定の教育基本法・登録台帳のcheckoutがない")
class NewBasicActOnEducationSite(unittest.TestCase):
    """平成18年制定の教育基本法の正本で、制定文・目次・前文のルビと、全部改正した前の法令へのつながりを確かめる。"""

    REV = "a7nf0xt8"  # 制定時
    LINK = f'<a href="/base/laws/{OLD_EDUCATION}/">教育基本法（昭和二十二年法律第二十五号）</a>の全部を改正'

    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        cls.addClassCleanup(shutil.rmtree, cls.out, ignore_errors=True)
        cfg = b.Config("https://example.org", "/base", "テスト", [OLD_EDUCATION, NEW_EDUCATION])
        cls.laws, cls.site = b.build(ROOT, cls.out, cfg, dt.date(2026, 12, 31))

    def read(self, *parts):
        with open(os.path.join(self.out, "laws", NEW_EDUCATION, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_current_revision(self):
        self.assertEqual([r.id for r in self.laws[1].revs], [self.REV])
        self.assertEqual(self.laws[1].current.id, self.REV)
        page = self.read()
        self.assertIn("の今の条文と、改正履歴です。", page)
        self.assertNotIn("この法律の本文は収録していません", page)

    def test_front_matter(self):
        page = self.read("v", self.REV)
        for text in ("の全部を改正する。", "第二章　教育の実施に関する基本（第五条―第十五条）", "我々日本国民は、",
                     "切り<ruby>拓<rp>（</rp><rt>ひら</rt><rp>）</rp></ruby>く"):
            with self.subTest(text=text):
                self.assertIn(text, page)

    def test_link_to_previous_law(self):
        """前の法令と現行の法令を、互いにたどれる。"""
        self.assertIn(self.LINK, self.read())
        with open(os.path.join(self.out, "laws", OLD_EDUCATION, "index.html"), encoding="utf-8") as f:
            self.assertIn(f'<a href="/base/laws/{NEW_EDUCATION}/">', f.read())
        self.assertEqual(broken_links(self.out), [])

    def test_previous_law_not_listed(self):
        """前の法令を載せない設定では、壊れたリンクを出さず、名前だけを示す。"""
        with tempfile.TemporaryDirectory(prefix="loj-site-") as out:
            b.build(ROOT, out, b.Config("https://example.org", "/base", "テスト", [NEW_EDUCATION]), dt.date(2026, 12, 31))
            with open(os.path.join(out, "laws", NEW_EDUCATION, "index.html"), encoding="utf-8") as f:
                self.assertIn("<div>教育基本法（昭和二十二年法律第二十五号）の全部を改正</div>", f.read())
            self.assertEqual(broken_links(out), [])


class PreviousLaw(unittest.TestCase):
    """全部改正した前の法令の読み取り。記録が食い違うときと、名前がないときは止める（docs/policy.md「効力のない法令」）。"""

    OLD = {"record": {"id": "old", "label": "履歴の名前"}, "relation": "rel"}

    def test_label(self):
        data = {"id": "r1", "origin": "totalRevision", "totallyRevises": self.OLD}
        self.assertEqual(model.load_previous(data, {}), {"id": "old", "label": "履歴の名前"})
        self.assertEqual(model.load_previous(data, {"old": {"label": "台帳の名前"}}), {"id": "old", "label": "台帳の名前"})

    def test_not_total_revision(self):
        self.assertIsNone(model.load_previous({"id": "r1", "origin": "enactment"}, {}))
        self.assertIsNone(model.load_previous({"id": "r1"}, {}))

    def test_unsupported(self):
        for name, data in (("前の法令がない", {"origin": "totalRevision"}),
                           ("originが違う", {"origin": "enactment", "totallyRevises": self.OLD}),
                           ("名前がない", {"origin": "totalRevision", "totallyRevises": {"record": {"id": "old"}}})):
            with self.subTest(name), self.assertRaises(model.Unsupported):
                model.load_previous({"id": "r1", **data}, {})


OLD_PENAL = "yv56z0jf36"
HAVE_OLD_PENAL = all(os.path.isdir(os.path.join(ROOT, n)) for n in (OLD_PENAL, "loj-registry"))


@pk.needs_validator
@unittest.skipUnless(HAVE_OLD_PENAL, "明治13年布告の刑法・登録台帳のcheckoutがない")
class OldPenalCodeSite(unittest.TestCase):
    """明治13年布告の刑法の正本で、廃止の後の適用に特別の定めがある法令を確かめる（docs/policy.md「効力のない法令」）。

    収録を確認したかは正本の側で変わるので、確かめた前と後の両方の表示を、`coverage`を書き換えて確かめる。
    """

    FIRST, LAST = "bn6djts3", "7xqakwaq"    # 制定時、民法施行法による改正後
    REPEALED = "1908年（明治41年）10月1日"
    REMAINS = f'廃止の後も効力のある規定が残っている場合があります（<a href="/base/laws/{OLD_PENAL}/v/{LAST}/#conditions">定めの原文</a>）。'

    @classmethod
    def build(cls, state):
        out = tempfile.mkdtemp(prefix="loj-site-")
        cls.addClassCleanup(shutil.rmtree, out, ignore_errors=True)
        load = model.load_yaml

        def patched(path):
            data = load(path)
            if os.path.basename(path) == "history.yaml":
                data["coverage"]["state"] = state
            return data
        with mock.patch.object(model, "load_yaml", patched):
            laws, site = b.build(ROOT, out, b.Config("https://example.org", "/base", "テスト", [OLD_PENAL], surviving={OLD_PENAL: True}),
                                  dt.date(2027, 1, 2))
        return out, laws[0], site

    @classmethod
    def setUpClass(cls):
        cls.sites = {state: cls.build(state) for state in ("unconfirmed", "confirmed")}

    def read(self, state, *parts):
        with open(os.path.join(self.sites[state][0], *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def law(self, state, *parts):
        return self.read(state, "laws", OLD_PENAL, *parts)

    def test_never_said_to_have_no_effect(self):
        """一部の規定は廃止の後も効力を持つので、どのページでも、効力がないとも、今の条文とも言わない。"""
        for state, (out, _, _) in self.sites.items():
            for d, _, files in os.walk(os.path.join(out, "laws")):
                for f in files:
                    with open(os.path.join(d, f), encoding="utf-8") as h:
                        text = h.read().split('<footer class="site-foot">')[0]
                    for phrase in ("効力のない", "効力がありません", "効力なし", "今の条文"):
                        if phrase in text:
                            self.fail(f"{state}: {os.path.relpath(d, out)}: {phrase}")

    def test_law_page(self):
        for state in self.sites:
            with self.subTest(state=state):
                page = self.law(state)
                self.assertIn("廃止された法令です</strong>", page)
                self.assertIn(self.REMAINS, page)
                self.assertNotIn("場合によって、適用に特別の定めがあります", page)
                self.assertIn(f'content="刑法（明治十三年太政官布告第三十六号）は、{self.REPEALED}に廃止されました。', page)

    def test_last_text_only_when_confirmed(self):
        notice = "最後の条文は掲載していない"
        self.assertIsNone(self.sites["unconfirmed"][1].shown)
        self.assertIn(notice, self.law("unconfirmed"))
        self.assertFalse(os.path.exists(os.path.join(self.sites["unconfirmed"][0], "laws", OLD_PENAL, "text")))
        self.assertEqual(self.sites["confirmed"][1].shown.id, self.LAST)
        self.assertNotIn(notice, self.law("confirmed"))
        self.assertIn("廃止された法令の条文です。", self.law("confirmed", "text", "main", "article", "1"))

    def test_bands(self):
        for state in self.sites:
            for rev in (self.FIRST, self.LAST):
                for parts in (("v", rev), ("v", rev, "text", "main", "article", "1")):
                    with self.subTest(state=state, parts=parts):
                        self.assertIn(self.REMAINS, self.law(state, *parts))
        self.assertIn("1882年（明治15年）1月1日に施行された版です。", self.law("unconfirmed", "v", self.FIRST))
        self.assertIn("から1898年（明治31年）7月16日の前日までの条文です。", self.law("confirmed", "v", self.FIRST))
        self.assertIn("最後の条文と同じか不明です。", self.law("unconfirmed", "v", self.LAST, "text", "main", "article", "1"))

    def test_conditions(self):
        page = self.law("unconfirmed", "v", self.LAST)
        self.assertEqual(page.count('<blockquote class="condition">'), 4)
        self.assertIn("左ニ記載シタル舊刑法ノ規定ハ當分ノ內刑法施行前ト同一ノ效力ヲ有ス", page)

    def test_lists_and_date_page(self):
        self.assertIn(f"施行の版まで · {self.REPEALED}廃止</span>", self.read("unconfirmed"))
        self.assertIn(f"改正1件を記録 · {self.REPEALED}廃止</span>", self.read("confirmed"))
        self.assertIn(f'<span class="sub">{self.REPEALED}廃止</span>', self.read("unconfirmed", "laws"))
        self.assertIn(f'data-end="1908-10-01" data-end-text="{self.REPEALED}廃止" data-end-state="すでに廃止されています"', self.law("unconfirmed", "at"))

    def test_deleted_articles(self):
        self.assertIn("で削除された", self.law("unconfirmed", "v", self.LAST, "text", "main", "article", "35"))

    def test_indexed_pages(self):
        base = f"https://example.org/base/laws/{OLD_PENAL}/"
        self.assertEqual([u for u in self.sites["unconfirmed"][2].sitemap if u.startswith(base)], [])
        self.assertIn(base, self.sites["confirmed"][2].sitemap)

    def test_internal_links_resolve(self):
        for state, (out, _, _) in self.sites.items():
            with self.subTest(state=state):
                self.assertEqual(broken_links(out), [])


@pk.needs_validator
@unittest.skipUnless(HAVE_OLD_PENAL, "明治13年布告の刑法・登録台帳のcheckoutがない")
class OldPenalCodeWithoutSurvival(unittest.TestCase):
    """最後の版の適用の条件が、終了の前の改正の経過措置だけの法令（設定が`false`）の表示。正本は明治13年布告の刑法を借りる。"""

    def test_said_to_have_no_effect(self):
        out = tempfile.mkdtemp(prefix="loj-site-")
        self.addCleanup(shutil.rmtree, out, ignore_errors=True)
        b.build(ROOT, out, b.Config("https://example.org", "/base", "テスト", [OLD_PENAL], surviving={OLD_PENAL: False}), dt.date(2027, 1, 2))
        with open(os.path.join(out, "laws", OLD_PENAL, "index.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn("今は効力のない法令です</strong>", page)
        self.assertNotIn("効力のある規定が残っている", page)
        with open(os.path.join(out, "laws", OLD_PENAL, "v", OldPenalCodeSite.LAST, "index.html"), encoding="utf-8") as f:
            self.assertIn("適用に特別の定めがあります", f.read())

    def test_undeclared_stops(self):
        out = tempfile.mkdtemp(prefix="loj-site-")
        self.addCleanup(shutil.rmtree, out, ignore_errors=True)
        with self.assertRaisesRegex(model.Unsupported, "survivingProvisions"):
            b.build(ROOT, out, b.Config("https://example.org", "/base", "テスト", [OLD_PENAL]), dt.date(2027, 1, 2))


class EndOfLaw(unittest.TestCase):
    """効力の終了の読み取り。表示を決めていない形では止める（docs/policy.md「効力のない法令」）。"""

    TODAY = dt.date(2026, 12, 30)

    def history(self, kind="repealed", date="2006-12-22", **over):
        def day(v):
            return {"state": "date", "precision": "day", "value": v}
        item = {"id": "i1", "effective": day(date), "verification": {"state": "confirmed"}}
        return {"record": {"id": "x"}, "termination": [{"type": kind, "relation": "rel"}],
                "relations": [{"id": "rel", "from": {"id": "y"}, "items": [item]}],
                "revisions": [{"id": "r1", "status": "active", "effective": day("1947-03-31")}], **over}

    def test_not_ended(self):
        self.assertIsNone(model.load_end({"revisions": []}, self.TODAY))

    def test_ended(self):
        for kind, verb in (("repealed", "廃止"), ("totallyRevised", "全部改正")):
            with self.subTest(kind=kind):
                end = model.load_end(self.history(kind), self.TODAY)
                self.assertEqual((end.date, end.verb), ("2006-12-22", verb))

    def test_retracted_item_is_ignored(self):
        h = self.history()
        h["relations"][0]["items"].insert(0, {"id": "i0", "effective": {"state": "date", "precision": "day", "value": "1999-01-01"},
                                              "verification": {"state": "retracted"}})
        self.assertEqual(model.load_end(h, self.TODAY).date, "2006-12-22")

    def test_unsupported(self):
        h = self.history()
        later = {"id": "r2", "status": "active", "effective": {"state": "date", "precision": "day", "value": "2010-01-01"}}
        undated = self.history()
        undated["relations"][0]["items"][0]["effective"] = {"state": "unknown", "reason": "不明"}
        for name, history in (("失効", self.history(termination=[{"type": "expired"}])),
                              ("二つ", self.history(termination=h["termination"] * 2)),
                              ("まだ来ていない", self.history(date="2026-12-31")),
                              ("日が確定しない", undated),
                              ("後の版", self.history(revisions=h["revisions"] + [later]))):
            with self.subTest(name), self.assertRaises(model.Unsupported):
                model.load_end(history, self.TODAY)

    def test_survival_is_declared(self):
        """終了の後も効力が残りうるかは、設定で決める。要るのにない設定、要らない設定では止める。"""
        end = model.End("1908-10-01", "廃止", {})
        plain, limited = mock.Mock(conditions=[]), mock.Mock(conditions=[{"text": "条件"}])
        for declared in (True, False):
            self.assertIs(model.check_survival("x", end, limited, declared), declared)
        for e, rev in ((None, None), (None, limited), (end, None), (end, plain)):
            self.assertIs(model.check_survival("x", e, rev, None), False)
            for declared in (True, False):
                with self.assertRaises(model.Unsupported):
                    model.check_survival("x", e, rev, declared)
        with self.assertRaisesRegex(model.Unsupported, "survivingProvisions"):
            model.check_survival("x", end, limited, None)


@pk.needs_validator
class RubyAndFigureSite(unittest.TestCase):
    """ルビ・図・項の見出しと、`loj-history/v1alpha2`の資料の実体（docs/policy.md「ルビと図」）。

    作った正本で確かめる。版は一つで、別記の図の内容は、出典の`artifacts`にだけある。
    """

    RID = "18960427-law-89"
    REV = "7m3x9k2t"
    SHA = "ab" * 32

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="loj-root-")
        cls.out = tempfile.mkdtemp(prefix="loj-site-")
        write_fixture(cls.root, cls.RID, f"""schemaVersion: loj-history/v1alpha2
record:
  id: {cls.RID}
  label: 見本法
sources:
- id: kanpo
  kind: promulgation
  title: 官報 見本
  fixed:
    space: loj
  artifacts:
  - digest: sha256:{cls.SHA}
    mediaType: application/pdf
    size: 16666520
    part: 25頁
  - digest: sha256:{"cd" * 32}
    mediaType: image/jpeg
    part: 指していない頁
relations: []
revisions:
- id: {cls.REV}
  label: 制定時
  origin: enactment
  effective:
    state: date
    precision: day
    value: '1999-08-13'
  text:
    status: complete
    sources:
    - source: kanpo
      locator: 25頁
      artifacts:
      - sha256:{cls.SHA}
  status: active
coverage:
  state: confirmed
""", [cls.REV])
        vdir = os.path.join(cls.root, cls.RID, "versions", cls.REV)
        files = {
            "law.yaml": pk.manifest([("main.md", "main"), ("s.md", "supplement/original"), ("a.md", "appendix/a1")],
                                    {"original": "附則"}, {"a1": "別記"}, rid=cls.RID, title="見本法"),
            "main.md": "## 第一条\n" + pk.PARA.format(1, "次の図による。\n<!-- loj:figure number=1 -->"),
            "s.md": "# 附　則\n<!-- loj:paragraph number=1 caption=present -->\n（特例）\n"
                    "１　旗<ruby>竿<rt>ざお</rt></ruby>側。\n<!-- loj:end-paragraph -->\n",
            "a.md": "# 別記\n前の行\n<!-- loj:figure number=1 -->\n後の行\n"}
        for name, text in files.items():
            with open(os.path.join(vdir, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        b.build(cls.root, cls.out, b.Config("https://example.org", "/base", "テスト", [cls.RID]), dt.date(2026, 12, 6))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)
        shutil.rmtree(cls.out, ignore_errors=True)

    def read(self, *parts: str) -> str:
        with open(os.path.join(self.out, "laws", self.RID, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_ruby_and_caption(self):
        supp = ("text", "supplement", "original", "paragraph", "1")
        for parts in ((), supp, ("v", self.REV), ("v", self.REV, *supp)):
            with self.subTest(parts):
                html = self.read(*parts)
                self.assertIn('<p class="para-caption">（特例）</p>', html)
                self.assertIn("<p>１　旗<ruby>竿<rp>（</rp><rt>ざお</rt><rp>）</rp></ruby>側。</p>", html)
        self.assertIn('<meta name="description" content="（特例）旗竿側。">', self.read(*supp))

    def test_figure(self):
        """図の位置に、図があることと、その版の出典へのリンクを示す。"""
        sources = f"/base/laws/{self.RID}/v/{self.REV}/#sources"
        article = ("text", "main", "article", "1")
        for parts, href, count in (((), sources, 2), (article, sources, 1), (("v", self.REV), "#sources", 2),
                                   (("v", self.REV, *article), sources, 1)):
            with self.subTest(parts):
                html = self.read(*parts)
                notes = re.findall(r'<p class="figure-note" id="([^"]+)">.*?<a href="([^"]+)">', html)
                self.assertEqual([h for _, h in notes], [href] * count)
                self.assertIn("main/article/1/paragraph/1/figure/1", [i for i, _ in notes])
        html = self.read("v", self.REV)
        self.assertLess(html.index("前の行"), html.index('id="appendix/a1/figure/1"'))
        self.assertLess(html.index('id="appendix/a1/figure/1"'), html.index("後の行"))
        self.assertIn('id="sources"', html)

    def test_artifacts(self):
        """本文の出典が指す実体だけを、共通アーカイブの複製へのリンクとともに示す。"""
        html = self.read("v", self.REV)
        self.assertIn(f'<a class="ext" href="{sources.REPLICA}{self.SHA}.bin" rel="noopener nofollow">25頁</a> '
                      '<span class="loc">（PDF、16.7 MB）</span>', html)
        self.assertIn("にあります。リンク先は、ブラウザで開けるように、その複製（さくらのオブジェクトストレージ）にしています。SHA-256で", html)
        self.assertIn("原典資料の共通アーカイブ", html)
        self.assertNotIn("指していない頁", html)
        self.assertNotIn("一部の画像", html)
        self.assertNotIn("に固定しています", html)

    def test_both_places_of_sources(self):
        """共通アーカイブと法令リポジトリの両方にファイルがあれば、両方を案内する。"""
        old = model.Law.fixed_files
        with tempfile.TemporaryDirectory() as out, mock.patch.object(
                model.Law, "fixed_files", lambda law, src: old(law, src) + [{"path": "a.jpg", "url": "https://example.org/a", "sha256": "0"}]):
            b.build(self.root, out, b.Config("https://example.org", "", "テスト", [self.RID]), dt.date(2026, 12, 6))
            with open(os.path.join(out, "laws", self.RID, "v", self.REV, "index.html"), encoding="utf-8") as f:
                html = f.read()
        self.assertIn("一部の画像・PDFは", html)
        self.assertIn("そのほかの画像・PDFは", html)
        self.assertIn("に固定しています", html)

    def test_no_broken_links(self):
        self.assertEqual(broken_links(self.out), [])


@pk.needs_validator
class StopBuild(unittest.TestCase):
    """検査に合格しない版・表示できない構造があれば、生成を止め、前に作った`--out`を残す（docs/policy.md）。"""

    RID = "18960427-law-89"

    def stop(self, append: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            root, out, config = (os.path.join(tmp, n) for n in ("root", "out", "config.json"))
            write_fixture(root, self.RID, GAP_HISTORY.format(rid=self.RID), ["7m3x9k2t", "a1mend00", "r3sume00"])
            with open(os.path.join(root, self.RID, "versions", "a1mend00", "main.md"), "a", encoding="utf-8", newline="\n") as f:
                f.write(append)
            with open(config, "w", encoding="utf-8") as f:
                f.write('{"origin": "https://example.org", "siteName": "テスト", "laws": ["%s"]}' % self.RID)
            os.makedirs(out)
            with open(os.path.join(out, "kept"), "w"):
                pass
            with self.assertRaises(SystemExit) as e:
                b.main(["--root", root, "--out", out, "--config", config])
            self.assertEqual(os.listdir(out), ["kept"])
            return str(e.exception.code)

    def test_not_conforming(self):
        message = self.stop("<!-- loj:bogus -->\n")
        self.assertIn("検査に合格しない（違反）", message)
        self.assertIn("a1mend00", message)

    def test_unsupported(self):
        message = self.stop("""#### 第三條
<!-- loj:paragraph number=1 -->
次ノ如シ
<!-- loj:list number=1 -->
列記
<!-- loj:end-list -->
<!-- loj:end-paragraph -->
""")
        self.assertIn("表示に対応していない構造（List）", message)
        self.assertIn("a1mend00", message)

    def test_ruby_or_figure_in_comparison(self):
        """新旧対照に出る条にルビ・図があれば、黙って落とさずに止める。"""
        for name, text in (("ルビ", "旗<ruby>竿<rt>ざお</rt></ruby>側"), ("図", "次ノ圖ノ如シ\n<!-- loj:figure number=1 -->")):
            with self.subTest(name):
                message = self.stop("#### 第三條\n" + pk.PARA.format(1, text))
                self.assertIn("ルビ・図のある条の新旧対照の表示に対応していない: ", message)
                self.assertIn("main/article/3", message)


if __name__ == "__main__":
    unittest.main()
