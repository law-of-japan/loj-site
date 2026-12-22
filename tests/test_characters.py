"""本文の字を変えずにページへ出すことを確かめる試験（docs/policy.mdの「字体」）。

祝日法の正本を一時フォルダに写し、今の版の本文に、互換漢字・異体字セレクタ（IVS）・〓を差し込んで
サイトを作る。生成したHTMLに、差し込んだコードポイント列がそのまま出ることを確かめる。
`LOJ_ROOT`に祝日法・登録台帳・loj-notesのcheckoutがなければ飛ばす。
目次の書き出しが異体字セレクタを切り離さないことは、正本なしで確かめる。
"""

from __future__ import annotations

import datetime as dt
import os
import shutil
import tempfile
import unicodedata
import unittest

import packages as pk
import yaml

from loj_site import build as b
from loj_site import history as hi
from loj_site import model
from loj_site.document import Node

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("LOJ_ROOT", os.path.join(HERE, "..", ".."))
LAW = "19480720-law-178"
HAVE = all(os.path.isdir(os.path.join(ROOT, n)) for n in (LAW, "loj-registry", "loj-notes"))

# 神（U+FA19、互換漢字）・葛󠄀（U+845B U+E0100、IVS）・〓（U+3013）。NFCは互換漢字を統合漢字（U+795E）に変える。
SAMPLE = "\uFA19\u845B\U000E0100\u3013"
TODAY = dt.date(2026, 12, 6)
ANCHOR = "美しい風習"                # 第一条の文。制定から今まで変わっていない
NOTE = "字体（「國」「條」等）は原文のままです。"   # 出さなくなった一行（#21）
IVS = "\u845B\U000E0100"


class ExcerptKeepsSelectors(unittest.TestCase):
    def article(self, *texts: str, table: bool = False) -> Node:
        children = [Node("paragraph", f"main/article/1/paragraph/{i + 1}", text=t) for i, t in enumerate(texts)]
        if table:
            children[-1].children.append(Node("table", "main/article/1/paragraph/1/table",
                                              children=[Node("row", "r", children=[Node("cell", "c", text="い")])]))
        return Node("article", "main/article/1", children=children)

    def test_cut_after_selector(self):
        self.assertEqual(model.excerpt(self.article("あ" * 9 + IVS + "いう"), limit=10), "あ" * 9 + IVS + "…")

    def test_paragraphs_joined(self):
        self.assertEqual(model.excerpt(self.article("あ。", "２　い。")), "あ。 ２　い。")

    def test_more_after_table(self):
        self.assertEqual(model.excerpt(self.article("あ。", table=True)), "あ。…")

    def test_paragraph_as_unit(self):
        """条の外の項（附則の項等）がページの単位のときも、項自身の文から始める。"""
        para = Node("paragraph", "supplement/original/paragraph/1", text="あ。")
        self.assertEqual(model.excerpt(para), "あ。")
        para.children.append(Node("item", "supplement/original/paragraph/1/item/1", text="一　い"))
        self.assertEqual(model.excerpt(para), "あ。 一　い")

    def test_stop_at_table_between_paragraphs(self):
        """項と項の間に表があれば、表の前で切る（後の項を続けない）。"""
        node = self.article("あ。", "２　う。")
        node.children[0].children.append(Node("table", "t", children=[Node("row", "r", children=[Node("cell", "c", text="い")])]))
        self.assertEqual(model.excerpt(node), "あ。…")


class PreviewKeepsSelectors(unittest.TestCase):
    def preview(self, text: str) -> str:
        return model.preview(Node("paragraph", "main/article/1/paragraph/1", text=text), limit=48)

    def test_cut_after_selector(self):
        self.assertEqual(self.preview("あ" * 47 + IVS + "いう"), "あ" * 47 + IVS + "…")

    def test_selector_at_the_end(self):
        self.assertEqual(self.preview("あ" * 47 + IVS), "あ" * 47 + IVS)

    def test_plain_cut(self):
        self.assertEqual(self.preview("あ" * 50), "あ" * 48 + "…")


@pk.needs_validator
@unittest.skipUnless(HAVE, "祝日法・登録台帳・loj-notesのcheckoutがない")
class CharactersKept(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="loj-site-chars-")
        root = os.path.join(cls.tmp, "root")
        for name in (LAW, "loj-registry", "loj-notes"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(root, name),
                            ignore=shutil.ignore_patterns(".git"))
        with open(os.path.join(root, LAW, "history.yaml"), encoding="utf-8") as f:
            cls.current = hi.current(hi.select(yaml.safe_load(f)), TODAY)["id"]
        path = os.path.join(root, LAW, "versions", cls.current, "main.md")
        with open(path, encoding="utf-8") as f:
            md = f.read()
        if md.count(ANCHOR) != 1:
            raise RuntimeError(f"今の版（{cls.current}）の本文に「{ANCHOR}」が一つだけない")
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(md.replace(ANCHOR, ANCHOR + SAMPLE))
        cls.out = os.path.join(cls.tmp, "out")
        cfg = b.Config("https://example.org", "/base", "テスト", [LAW])
        cls.laws, _ = b.build(root, cls.out, cfg, TODAY)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def read(self, *parts: str) -> str:
        with open(os.path.join(self.out, *parts), encoding="utf-8") as f:
            return f.read()

    def test_sample_changes_under_nfc(self):
        self.assertNotEqual(unicodedata.normalize("NFC", SAMPLE), SAMPLE)

    def test_current_version_is_the_changed_one(self):
        self.assertEqual(self.laws[0].current.id, self.current)

    def test_pages_keep_code_points(self):
        cur = self.current
        pages = {
            "法令ページ": ("laws", LAW, "index.html"),
            "条ページ": ("laws", LAW, "text", "main", "article", "1", "index.html"),
            "版ページ": ("laws", LAW, "v", cur, "index.html"),
            "版の中の条": ("laws", LAW, "v", cur, "text", "main", "article", "1", "index.html"),
        }
        for name, parts in pages.items():
            with self.subTest(name):
                html = self.read(*parts)
                self.assertIn(ANCHOR + SAMPLE, html)
                self.assertNotIn(ANCHOR + unicodedata.normalize("NFC", SAMPLE), html)

    def test_description_keeps_code_points(self):
        """条ページの説明（meta description・OGP）も、本文の字を変えない。"""
        html = self.read("laws", LAW, "text", "main", "article", "1", "index.html")
        for key in ('name="description"', 'property="og:description"'):
            with self.subTest(key):
                content = html.split(f'<meta {key} content="')[1].split('"')[0]
                self.assertIn(ANCHOR + SAMPLE, content)

    def test_no_note_on_full_text(self):
        """本文の前に字体の一行を出さない。字体の照合が未確認の版の「出典」と食い違うため（#21）。"""
        for parts in (("laws", LAW, "index.html"), ("laws", LAW, "v", self.current, "index.html")):
            with self.subTest("/".join(parts)):
                html = self.read(*parts)
                self.assertNotIn(NOTE, html)
                self.assertNotIn("原文のまま", html)

    def test_titles_use_registry_label(self):
        law = self.laws[0]
        self.assertNotEqual(law.title, law.original_title)    # 「国民」と「國民」
        html = self.read("laws", LAW, "v", self.current, "index.html")
        self.assertIn(f"<title>{law.title}（", html)
        self.assertIn(f"<h1>{law.title}</h1>", html)
        self.assertIn(f'<h2 class="law-title">{law.original_title}</h2>', html)
        law_page = self.read("laws", LAW, "index.html")
        self.assertIn(f"<h1>{law.title}</h1>", law_page)
        self.assertIn(f"<dd>{law.original_title}</dd>", law_page)
