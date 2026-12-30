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
        for name in ("MAX_FILE", "MAX_TOTAL"):
            with self.subTest(name), mock.patch.object(s, name, len(self.DATA) - 1), self.assertRaises(s.SourceError):
                s.fetch([self.SHA], self.dir, self.opener)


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


if __name__ == "__main__":
    unittest.main()
