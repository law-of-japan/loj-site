"""本文の字を変えずにページへ出すことを確かめる試験（docs/policy.mdの「字体」）。

祝日法の正本を一時フォルダに写し、今の版の本文に、互換漢字・異体字セレクタ（IVS）・〓を差し込んで
サイトを作る。生成したHTMLに、差し込んだコードポイント列がそのまま出ることを確かめる。
`LOJ_ROOT`に祝日法・登録台帳・loj-notesのcheckoutがなければ飛ばす。
"""

from __future__ import annotations

import datetime as dt
import os
import shutil
import tempfile
import unicodedata
import unittest

from loj_site import build as b

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("LOJ_ROOT", os.path.join(HERE, "..", ".."))
LAW = "19480720-law-178"
HAVE = all(os.path.isdir(os.path.join(ROOT, n)) for n in (LAW, "loj-registry", "loj-notes"))

# 神（U+FA19、互換漢字）・葛󠄀（U+845B U+E0100、IVS）・〓（U+3013）。NFCは互換漢字を統合漢字（U+795E）に変える。
SAMPLE = "\uFA19\u845B\U000E0100\u3013"
CURRENT = "1n7ncr7s"
ANCHOR = "美しい風習"


@unittest.skipUnless(HAVE, "祝日法・登録台帳・loj-notesのcheckoutがない")
class CharactersKept(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="loj-site-chars-")
        root = os.path.join(cls.tmp, "root")
        for name in (LAW, "loj-registry", "loj-notes"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(root, name),
                            ignore=shutil.ignore_patterns(".git"))
        path = os.path.join(root, LAW, "versions", CURRENT, "main.md")
        with open(path, encoding="utf-8") as f:
            md = f.read()
        if md.count(ANCHOR) != 1:
            raise RuntimeError("差し込む位置が見つからない")
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(md.replace(ANCHOR, ANCHOR + SAMPLE))
        cls.out = os.path.join(cls.tmp, "out")
        cfg = b.Config("https://example.org", "/base", "テスト", [LAW])
        cls.laws, _ = b.build(root, cls.out, cfg, dt.date(2026, 12, 6))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def read(self, *parts: str) -> str:
        with open(os.path.join(self.out, *parts), encoding="utf-8") as f:
            return f.read()

    def test_sample_changes_under_nfc(self):
        self.assertNotEqual(unicodedata.normalize("NFC", SAMPLE), SAMPLE)

    def test_current_version_is_the_changed_one(self):
        self.assertEqual(self.laws[0].current.id, CURRENT)

    def test_pages_keep_code_points(self):
        pages = {
            "法令ページ": ("laws", LAW, "index.html"),
            "条ページ": ("laws", LAW, "text", "main", "article", "1", "index.html"),
            "版ページ": ("laws", LAW, "v", CURRENT, "index.html"),
            "版の中の条": ("laws", LAW, "v", CURRENT, "text", "main", "article", "1", "index.html"),
        }
        for name, parts in pages.items():
            with self.subTest(name):
                html = self.read(*parts)
                self.assertIn(ANCHOR + SAMPLE, html)
                self.assertNotIn(ANCHOR + unicodedata.normalize("NFC", SAMPLE), html)
