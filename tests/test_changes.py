"""変更の一覧と一言の試験。"""

from __future__ import annotations

import unittest

from loj_site import changes as c


def law(rows: list[tuple[str, str, str]], para2: str = "") -> str:
    out = ["## 第二条", "<!-- loj:paragraph number=1 -->", "国民の祝日を次のように定める。",
           "<!-- loj:table number=1 -->"]
    for key, name, day in rows:
        out += [f"<!-- loj:row key={key} -->",
                "<!-- loj:cell -->", name, "<!-- loj:end-cell -->",
                "<!-- loj:cell -->", day, "<!-- loj:end-cell -->",
                "<!-- loj:end-row -->"]
    out += ["<!-- loj:end-table -->", "<!-- loj:end-paragraph -->"]
    if para2:
        out += ["<!-- loj:paragraph number=2 -->", para2, "<!-- loj:end-paragraph -->"]
    return "\n".join(out) + "\n"


BASE = [("a", "元日", "一月一日"), ("b", "成人の日", "一月十五日")]


class Changes(unittest.TestCase):
    def test_add_rows_makes_one_sentence(self):
        new = BASE + [("c", "海の日", "七月二十日"), ("d", "山の日", "八月十一日")]
        cs = c.changes(law(BASE), law(new))
        self.assertEqual([(x["op"], x["unit"], x["key"]) for x in cs], [("add", "row", "c"), ("add", "row", "d")])
        self.assertEqual(c.headline(cs), "第二条の表に「海の日」（七月二十日）「山の日」（八月十一日）を加える。")
        self.assertEqual(c.summary(cs), "第二条（追加2）")

    def test_replace_row_date(self):
        new = [BASE[0], ("b", "成人の日", "一月の第二月曜日")]
        cs = c.changes(law(BASE), law(new))
        self.assertEqual(c.headline(cs), "第二条の表の「成人の日」を「一月十五日」から「一月の第二月曜日」に改める。")

    def test_paragraph_add(self):
        cs = c.changes(law(BASE), law(BASE, "前項の規定にかかわらず、…"))
        self.assertEqual(c.headline(cs), "第二条第二項を加える。")

    def test_large_change_has_no_headline(self):
        new = [(k, n + "（改）", d) for k, n, d in BASE] + [("c", "x", "y"), ("d", "z", "w")]
        cs = c.changes(law(BASE), law(new))
        self.assertGreater(len(cs), c.SMALL)
        self.assertIsNone(c.headline(cs))


if __name__ == "__main__":
    unittest.main()
