"""祝日法の正本からサイトを作って確かめる試験。

`LOJ_ROOT`（既定はこのリポジトリの親のフォルダ）に、`19480720-law-178`・`loj-registry`・
`loj-notes`のcheckoutがなければ飛ばす。
"""

from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import tempfile
import unittest

from loj_site import build as b

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("LOJ_ROOT", os.path.join(HERE, "..", ".."))
LAW = "19480720-law-178"
HAVE = all(os.path.isdir(os.path.join(ROOT, n)) for n in (LAW, "loj-registry", "loj-notes"))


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
        self.assertIn("今の条文とは違います", old)
        same = self.read("laws", LAW, "v", "ry273we4", "text", "main", "article", "1", "index.html")
        self.assertIn("今の条文と同じです", same)

    def test_amendment_page(self):
        html = self.read("laws", LAW, "amendments", "20140530-law-43", "index.html")
        self.assertIn("第二條の表に「山の日」（八月十一日）を加える。", html)
        self.assertIn("本文の比較から自動で作成", html)
        noted = self.read("laws", LAW, "amendments", "19730412-act-10", "index.html")
        self.assertIn("LoJによる要約", noted)
        self.assertIn("いわゆる「振替休日」", noted)

    def test_article_history(self):
        law = self.laws[0]
        from loj_site import model
        hist = model.unit_history(law, "main/article/3")
        self.assertEqual([h["rev"].id for h in hist][:3], ["ry273we4", "jq7hf9nx", "xfa0tvfn"])
        self.assertEqual(hist[0]["state"], "enacted")


if __name__ == "__main__":
    unittest.main()
