"""編・章・節（分類）を目次・見出し・条ページに使うことを確かめる試験（docs/policy.mdの「編・章・節」）。

祝日法の正本を一時フォルダに写し、今の版の本文に分類の見出しを差し込んでサイトを作る。目次（法令ページ）、
見出しの階層（版ページ・法令ページの全文）、条ページのパンくずを確かめる。
`LOJ_ROOT`に祝日法・登録台帳・loj-notesのcheckoutがなければ飛ばす。
"""

from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import tempfile
import unittest
from unittest import mock

import packages as pk
import yaml

from loj_site import build as b
from loj_site import history as hi

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("LOJ_ROOT", os.path.join(HERE, "..", ".."))
LAW = "19480720-law-178"
HAVE = all(os.path.isdir(os.path.join(ROOT, n)) for n in (LAW, "loj-registry", "loj-notes"))
TODAY = dt.date(2026, 12, 6)

# 差し込む分類の見出し。所属は`#`の数でなくrankで決まる（`###`の節も、`#`の章の中に入る）
INSERT = {
    "## 第一條\n": "# 第一章　総則\n### 第一節　目的\n",
    "## 第二條\n": "## 第二章　祝日\n",
}


@pk.needs_validator
@unittest.skipUnless(HAVE, "祝日法・登録台帳・loj-notesのcheckoutがない")
class Divisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="loj-site-div-")
        root = os.path.join(cls.tmp, "root")
        for name in (LAW, "loj-registry", "loj-notes"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(root, name),
                            ignore=shutil.ignore_patterns(".git"))
        with open(os.path.join(root, LAW, "history.yaml"), encoding="utf-8") as f:
            cls.current = hi.current(hi.select(yaml.safe_load(f)), TODAY)["id"]
        path = os.path.join(root, LAW, "versions", cls.current, "main.md")
        with open(path, encoding="utf-8") as f:
            md = f.read()
        for at, heads in INSERT.items():
            if md.count(at) != 1:
                raise RuntimeError(f"今の版（{cls.current}）の本文に「{at.strip()}」が一つだけない")
            md = md.replace(at, heads + at)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(md)
        cfg = b.Config("https://example.org", "/base", "テスト", [LAW])
        cls.full = os.path.join(cls.tmp, "full")       # 短い法令: 法令ページに全文を載せる
        b.build(root, cls.full, cfg, TODAY)
        cls.toc = os.path.join(cls.tmp, "toc")         # 長い法令: 法令ページに目次を出す
        with mock.patch.object(b, "FULL_TEXT_LIMIT", 0):
            b.build(root, cls.toc, cfg, TODAY)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def read(self, out: str, *parts: str) -> str:
        with open(os.path.join(out, *parts, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_toc_is_folded_by_division(self):
        html = self.read(self.toc, "laws", LAW)
        self.assertIn('<details class="fold" id="main/chapter/1"><summary>第一章　総則 '
                      '<span class="toc-range">第一條</span></summary>', html)
        self.assertIn('<details class="fold" id="main/chapter/1/section/1"><summary>第一節　目的 ', html)
        self.assertIn('<details class="fold" id="main/chapter/2"><summary>第二章　祝日 '
                      '<span class="toc-range">第二條〜第三條</span></summary>', html)
        # 節は章の中に畳む
        chapter = html.index('id="main/chapter/1"')
        self.assertLess(chapter, html.index('id="main/chapter/1/section/1"'))
        self.assertLess(html.index('id="main/chapter/1/section/1"'), html.index('id="main/chapter/2"'))
        # 条の書き出しは、分類の中にも出す
        self.assertIn('<span class="upre">自由と平和を求めて', html)

    def test_heading_levels_in_version(self):
        html = self.read(self.full, "laws", LAW, "v", self.current)
        heads = re.findall(r'<(h[2-6]) class="([^"]+)"[^>]*>(?:<a [^>]*>)?([^<]+)', html)
        self.assertEqual(heads[:7], [
            ("h2", "law-title", "國民の祝日に関する法律"),
            ("h3", "division rank-2", "第一章　総則"),
            ("h4", "division rank-3", "第一節　目的"),
            ("h5", "article-head", "第一條"),
            ("h3", "division rank-2", "第二章　祝日"),
            ("h4", "article-head", "第二條"),
            ("h4", "article-head", "第三條"),
        ])
        # 附則の見出しは分類を閉じ、附則の条・項はその中に入る
        self.assertIn('<h3 class="doc-head" data-trail="">附　則</h3>', html)
        self.assertIn('<a href="#main/chapter/2">第二章　祝日</a>', html)

    def test_heading_levels_in_law_page(self):
        html = self.read(self.full, "laws", LAW)
        self.assertIn('<h3 class="division rank-2" id="main/chapter/1" data-trail="main/chapter/1">第一章　総則</h3>', html)
        self.assertIn('<h4 class="division rank-3" id="main/chapter/1/section/1" '
                      'data-trail="main/chapter/1 main/chapter/1/section/1">第一節　目的</h4>', html)
        self.assertIn('<h5 class="article-head"><a href="/base/laws/19480720-law-178/text/main/article/1/">', html)

    def test_division_band(self):
        """今読んでいる分類の帯: 見出しのdata-trailに、その所から今いる分類のidを外側から書く。帯はhiddenで出す。"""
        for html in (self.read(self.full, "laws", LAW, "v", self.current), self.read(self.full, "laws", LAW)):
            trails = re.findall(r'<h[2-6] class="[^"]+"(?: id="[^"]+")? data-trail="([^"]*)">([^<]+)', html)
            self.assertEqual(trails, [
                ("main/chapter/1", "第一章　総則"),
                ("main/chapter/1 main/chapter/1/section/1", "第一節　目的"),
                ("main/chapter/2", "第二章　祝日"),
                ("", "附　則"),                    # 附則の見出しは分類を閉じる
            ])
            self.assertIn('<div class="division-band" data-division-band hidden>', html)
            self.assertIn('<p class="division-band-trail" aria-hidden="true"></p>', html)
            self.assertIn('<button type="button" class="division-band-open" popovertarget="division-pop">'
                          '見出しへジャンプ</button>', html)
            pop = html[html.index('<nav class="division-pop division-nav" id="division-pop" popover '
                                  'aria-label="編・章・節の一覧">'):]
            # 本則・附則の変わり目は分類を閉じる
            self.assertIn('<div class="law-doc" data-scope="main" data-trail="">', html)
            self.assertRegex(html, r'(<details class="fold"><summary data-trail="">附則</summary>\s*)?'
                                   r'<div class="law-doc" data-scope="supplement/[^"]+" data-trail="">')
            self.assertIn('<a href="#main/chapter/1/section/1">第一節　目的</a>', pop[:pop.index("</nav>")])
        # 分類のない版には帯を出さない
        old = self.read(self.full, "laws", LAW, "v", "ry273we4")
        self.assertNotIn("data-division-band", old)
        # 法令ページに目次を出すとき（全文がないとき）は帯を出さない
        self.assertNotIn("data-division-band", self.read(self.toc, "laws", LAW))

    def test_breadcrumbs(self):
        law = "/base/laws/19480720-law-178/"
        html = self.read(self.full, "laws", LAW, "text", "main", "article", "1")
        self.assertIn(f'<a href="{law}">国民の祝日に関する法律</a> › <a href="{law}#main/chapter/1">第一章　総則</a>'
                      f' › <a href="{law}#main/chapter/1/section/1">第一節　目的</a> › 第一條</nav>', html)
        # 条ページの見出しは、分類の深さによらずh2
        self.assertIn('<h2 class="article-head">第一條</h2>', html)
        v = f"{law}v/{self.current}/"
        html = self.read(self.full, "laws", LAW, "v", self.current, "text", "main", "article", "3")
        self.assertIn(f' › <a href="{v}#main/chapter/2">第二章　祝日</a> › 第三條</nav>', html)
        # 分類のない版の条には、分類を出さない
        old = self.read(self.full, "laws", LAW, "v", "ry273we4", "text", "main", "article", "3")
        self.assertIn('施行の版</a> › 第三條</nav>', old)

    def test_fragments_resolve(self):
        """ページ内・ページ間のリンクの`#…`が、行き先のページにある`id`を指す。"""
        for out in (self.full, self.toc):
            for d, _, files in os.walk(out):
                for f in files:
                    if not f.endswith(".html"):
                        continue
                    with open(os.path.join(d, f), encoding="utf-8") as fh:
                        html = fh.read()
                    for path, frag in re.findall(r'href="(/base/[^"#]*)?#([^"]+)"', html):
                        target = os.path.join(out, *path[len("/base/"):].split("/"), "index.html") if path \
                            else os.path.join(d, f)
                        with open(target, encoding="utf-8") as fh:
                            ids = set(re.findall(r'\sid="([^"]+)"', fh.read()))
                        with self.subTest(page=os.path.relpath(os.path.join(d, f), out), href=f"{path}#{frag}"):
                            self.assertIn(frag, ids)

    def test_ids_are_unique(self):
        for out in (self.full, self.toc):
            for d, _, files in os.walk(out):
                for f in files:
                    if f.endswith(".html"):
                        with open(os.path.join(d, f), encoding="utf-8") as fh:
                            ids = re.findall(r'\sid="([^"]+)"', fh.read())
                        with self.subTest(page=os.path.relpath(os.path.join(d, f), out)):
                            self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main()
