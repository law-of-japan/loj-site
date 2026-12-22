"""検査器（loj-validator）の取得と実行の試験。

検査器がなければ、実行の試験は飛ばす。`LOJ_REQUIRE_VALIDATOR=1`のとき（CI）は、飛ばさずに失敗させる。
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import tempfile
import unittest
from unittest import mock

from loj_site import validator as v

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("LOJ_ROOT", os.path.join(HERE, "..", ".."))
LAWS = ("19480720-law-178", "18960427-law-89")

LAW_YAML = """schemaVersion: {schema}
law:
  id: 20990101-act-1
  title: 見本法
  type: act
  number: 法律第一号
  promulgatedAt: '2099-01-01'
  language: ja
documents:
- path: main.md
  parent: main
"""
MAIN = """## 第一条
<!-- loj:paragraph number=1 -->
本文。
<!-- loj:end-paragraph -->
"""


class PinsTest(unittest.TestCase):
    def test_every_target_is_pinned(self):
        pins = v.load_pins()
        self.assertRegex(pins["version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(set(pins["sha256"]), set(v.TARGETS.values()))
        for sha in pins["sha256"].values():
            self.assertTrue(re.fullmatch("[0-9a-f]{64}", sha), sha)

    def test_unknown_platform(self):
        with mock.patch.object(v.platform, "system", return_value="Plan9"), self.assertRaises(v.ValidatorError):
            v.target()


class FetchTest(unittest.TestCase):
    DATA = b"binary"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.urls: list[str] = []
        patch = mock.patch.object(v, "target", return_value="x86_64-unknown-linux-musl")
        patch.start()
        self.addCleanup(patch.stop)

    def pins(self, data: bytes) -> dict:
        return {"version": "9.8.7", "sha256": {"x86_64-unknown-linux-musl": hashlib.sha256(data).hexdigest()}}

    def opener(self, url, timeout):
        self.urls.append(url)
        return io.BytesIO(self.DATA)

    def test_fetch_and_reuse(self):
        path = v.fetch(self.pins(self.DATA), self.dir, self.opener)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), self.DATA)
        self.assertEqual(self.urls, [f"{v.RELEASES}/v9.8.7/loj-validator-9.8.7-x86_64-unknown-linux-musl"])
        v.fetch(self.pins(self.DATA), self.dir, self.opener)
        self.assertEqual(len(self.urls), 1)             # 正しいものがあれば取得しない

    def test_broken_file_is_replaced(self):
        path = v.fetch(self.pins(self.DATA), self.dir, self.opener)
        with open(path, "wb") as f:
            f.write(b"broken")
        v.fetch(self.pins(self.DATA), self.dir, self.opener)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), self.DATA)

    def test_wrong_hash_is_not_installed(self):
        with self.assertRaisesRegex(v.ValidatorError, "SHA-256"):
            v.fetch(self.pins(b"other"), self.dir, self.opener)
        self.assertEqual(os.listdir(self.dir), [])

    def test_retry(self):
        def flaky(url, timeout):
            self.urls.append(url)
            if len(self.urls) < v.ATTEMPTS:
                raise OSError("reset")
            return io.BytesIO(self.DATA)
        v.fetch(self.pins(self.DATA), self.dir, flaky, wait=0)
        self.assertEqual(len(self.urls), v.ATTEMPTS)

    def test_network_failure(self):
        def down(url, timeout):
            self.urls.append(url)
            raise OSError("down")
        with self.assertRaisesRegex(v.ValidatorError, "取得できない"):
            v.fetch(self.pins(self.DATA), self.dir, down, wait=0)
        self.assertEqual(len(self.urls), v.ATTEMPTS)


class FindTest(unittest.TestCase):
    def test_missing(self):
        with mock.patch.dict(os.environ, {"LOJ_VALIDATOR": os.path.join(HERE, "no-such-file")}):
            with self.assertRaisesRegex(v.ValidatorError, "検査器がない"):
                v.find()


class ReadAstTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            v.find()
        except v.ValidatorError as e:
            if os.environ.get("LOJ_REQUIRE_VALIDATOR") == "1":
                raise
            raise unittest.SkipTest(str(e))

    def package(self, main: str = MAIN, schema: str = "loj/v1alpha3") -> str:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, text in (("law.yaml", LAW_YAML.format(schema=schema)), ("main.md", main)):
            with open(os.path.join(tmp.name, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        return tmp.name

    def test_ast(self):
        ast = v.read_ast(self.package())
        self.assertEqual(ast["law"]["title"], "見本法")
        article = ast["root"]["content"][0]["content"][0]
        self.assertEqual((article["kind"], article["id"], article["display"]),
                         ("Article", "20990101-act-1/main/article/1", "第一条"))

    def test_violation(self):
        with self.assertRaisesRegex(v.NotConforming, r"（違反）[\s\S]*DIR-01 main\.md"):
            v.read_ast(self.package(MAIN + "<!-- loj:bogus -->\n"))

    def test_unknown_version_is_incomplete(self):
        with self.assertRaisesRegex(v.NotConforming, "（未完了）"):
            v.read_ast(self.package(schema="loj/v9"))

    def test_wrong_version_of_validator(self):
        exe, pins = v.find(), {**v.load_pins(), "version": "0.0.0"}
        with mock.patch.object(v, "load_pins", return_value=pins), \
                mock.patch.dict(os.environ, {"LOJ_VALIDATOR": exe}), \
                self.assertRaisesRegex(v.ValidatorError, "版が"):
            v.find()

    def test_published_laws(self):
        """サイトに載せる正本の、すべての版パッケージが検査に合格し、意味ASTが読める。"""
        seen = 0
        for rid in LAWS:
            versions = os.path.join(ROOT, rid, "versions")
            for rev in sorted(os.listdir(versions)) if os.path.isdir(versions) else []:
                with self.subTest(law=rid, rev=rev):
                    self.assertEqual(v.read_ast(os.path.join(versions, rev))["law"]["id"], rid)
                    seen += 1
        if not seen:
            self.skipTest("正本のcheckoutがない")


if __name__ == "__main__":
    unittest.main()
