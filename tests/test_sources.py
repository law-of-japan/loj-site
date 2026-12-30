"""出典の資料の写しの取得の試験。ネットワークは使わない。"""

from __future__ import annotations

import contextlib
import hashlib
import io
import os
import tempfile
import unittest
import urllib.error
from unittest import mock

from loj_site import sources as s


class Fetch(unittest.TestCase):
    DATA = b"%PDF-1.4 sample"
    SHA = hashlib.sha256(DATA).hexdigest()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.urls = []

    def opener(self, url, timeout):
        self.urls.append(url)
        return io.BytesIO(self.DATA)

    def failing(self, error):
        def opener(url, timeout):
            self.urls.append(url)
            raise error
        return opener

    def test_fetch_and_reuse(self):
        path = s.fetch([self.SHA], self.dir, self.opener)[self.SHA]
        with open(path, "rb") as f:
            self.assertEqual(f.read(), self.DATA)
        s.fetch([self.SHA], self.dir, self.opener)
        self.assertEqual(self.urls, [f"{s.ARCHIVE}{self.SHA}.bin"])     # 正しいものがあれば取得しない
        with open(path, "wb") as f:
            f.write(b"broken")
        s.fetch([self.SHA], self.dir, self.opener)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), self.DATA)

    def test_wrong_hash_stops(self):
        with self.assertRaisesRegex(s.SourceError, "SHA-256"):
            s.fetch(["ab" * 32], self.dir, self.opener)
        self.assertEqual(os.listdir(self.dir), [])

    def test_unavailable_is_left_out(self):
        for error, tries in ((OSError("down"), s.ATTEMPTS), (urllib.error.HTTPError("u", 404, "x", {}, None), 1)):
            with self.subTest(error), contextlib.redirect_stderr(io.StringIO()) as err:
                self.urls.clear()
                self.assertEqual(s.fetch([self.SHA], self.dir, self.failing(error), wait=0), {})
                self.assertEqual(len(self.urls), tries)
                self.assertIn(self.SHA, err.getvalue())

    def test_limits(self):
        with mock.patch.object(s, "MAX_FILE", len(self.DATA) - 1), self.assertRaises(s.SourceError):
            s.fetch([self.SHA], self.dir, self.opener)

    def test_fit(self):
        """上限に収まらない法令だけを、法令ごとに除く。ほかの法令と同じ資料は一度だけ数える。"""
        files = {}
        for sha, size in (("a", 3), ("b", 4), ("c", 5)):
            files[sha] = os.path.join(self.dir, sha)
            with open(files[sha], "wb") as f:
                f.write(b"x" * size)
        laws = {"big": {"a": "", "b": "", "c": ""}, "small": {"a": ""}, "mid": {"a": "", "b": "", "gone": ""}}
        for limit, kept in ((12, "abc"), (11, "ab"), (6, "a")):
            with self.subTest(limit), mock.patch.object(s, "MAX_TOTAL", limit), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(sorted(s.fit(laws, files)), list(kept))
                self.assertEqual("big" in err.getvalue(), limit < 12)


class Referenced(unittest.TestCase):
    def test_only_referenced_and_readable(self):
        """根拠が指すPDF・画像だけ。指していないものと、HTML等は除く。"""
        pdf, jpg, html, unused = ("a" * 64, "b" * 64, "c" * 64, "d" * 64)
        history = {
            "sources": [{"id": "k", "artifacts": [
                {"digest": f"sha256:{pdf}", "mediaType": "application/pdf"},
                {"digest": f"sha256:{jpg}", "mediaType": "image/jpeg"},
                {"digest": f"sha256:{html}", "mediaType": "text/html"},
                {"digest": f"sha256:{unused}", "mediaType": "image/png"}]}],
            "relations": [{"evidence": [{"source": "k", "artifacts": [f"sha256:{jpg}"]}]}],
            "revisions": [{"text": {"sources": [{"source": "k", "artifacts": [f"sha256:{pdf}", f"sha256:{html}"]}]}}]}
        self.assertEqual(s.referenced(history), {pdf: f"{pdf}.pdf", jpg: f"{jpg}.jpg"})

    def test_fixed_of_v1alpha1(self):
        """`fixed`の文字列に並ぶ実体。根拠は出典だけを指すので、その全部。パスを挙げる古い書き方は対象にしない。"""
        a, b, c, d = ("a" * 64, "b" * 64, "c" * 64, "d" * 64)
        history = {
            "sources": [{"id": "k", "fixed": f"sha256:{a} image/jpeg 1コマ; sha256:{b} application/pdf 36頁（右 上）"},
                        {"id": "old", "fixed": f"docs/sources/1.jpg SHA-256 {c}"},
                        {"id": "unused", "fixed": f"sha256:{d} image/jpeg"}],
            "revisions": [{"text": {"sources": [{"source": "k"}, {"source": "old"}]}}]}
        self.assertEqual(s.referenced(history), {a: f"{a}.jpg", b: f"{b}.pdf"})
        self.assertEqual([x["part"] for x in s.artifacts(history["sources"][0], None)], ["1コマ", "36頁（右 上）"])


if __name__ == "__main__":
    unittest.main()
