"""出典の資料の実体の読み取りと、リンク先の試験。"""

from __future__ import annotations

import unittest

from loj_site import sources as s

A, B, C = ("a" * 64, "b" * 64, "c" * 64)


class Artifacts(unittest.TestCase):
    def test_only_referenced(self):
        """`loj-history/v1alpha2`では、根拠が指す実体だけ。"""
        src = {"artifacts": [{"digest": f"sha256:{x}", "mediaType": "image/jpeg"} for x in (A, B)]}
        self.assertEqual([x["digest"] for x in s.artifacts(src, [f"sha256:{B}"])], [f"sha256:{B}"])
        self.assertEqual(s.artifacts(src, None), [])

    def test_fixed_of_v1alpha1(self):
        """`fixed`の文字列に並ぶ実体の全部。パスを挙げる古い書き方は対象にしない。"""
        src = {"fixed": f"sha256:{A} image/jpeg 1コマ; sha256:{B} application/pdf 36頁（右 上）"}
        self.assertEqual(s.artifacts(src, None), [
            {"digest": f"sha256:{A}", "mediaType": "image/jpeg", "part": "1コマ"},
            {"digest": f"sha256:{B}", "mediaType": "application/pdf", "part": "36頁（右 上）"}])
        self.assertEqual(s.artifacts({"fixed": f"docs/sources/1.jpg SHA-256 {C}"}, None), [])

    def test_link(self):
        """PDF・画像は、ブラウザで開ける複製へ。ほかは、アーカイブへ。"""
        for media, base, viewable in (("application/pdf", s.REPLICA, True), ("image/jpeg", s.REPLICA, True),
                                      ("image/png", s.REPLICA, True), ("text/html", s.ARCHIVE, False)):
            with self.subTest(media):
                self.assertEqual(s.link({"digest": f"sha256:{A}", "mediaType": media}), (f"{base}{A}.bin", viewable))


if __name__ == "__main__":
    unittest.main()
