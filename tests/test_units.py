"""構造単位と構造差分の試験。条の移動の疑いの検出（diff_document）を含む。"""

from __future__ import annotations

import unittest

from loj_site import units as v

BODY = {
    "一": "この法律は、鉱山における危害を防止することを目的とする。",
    "二": "この法律において「鉱山」とは、鉱業を行う事業場をいう。",
    "三": "鉱業権者は、鉱山における危害を防止するため必要な措置を講じなければならない。",
    "四": "鉱山労働者は、鉱山においては、保安のため必要な事項を守らなければならない。",
    "五": "鉱業権者は、鉱山労働者に保安に関する教育を施さなければならない。",
}


def doc(arts: list[tuple[str, str]], glyph: str = "条") -> str:
    out = []
    for num, body in arts:
        out += [f"## 第{num}{glyph}", "<!-- loj:paragraph number=1 -->", body, "<!-- loj:end-paragraph -->"]
    return "\n".join(out) + "\n"


ORIG = [(n, BODY[n]) for n in "一二三四五"]


class Units(unittest.TestCase):
    def test_table_rows_are_matched_by_key(self):
        def table(rows):
            out = ["## 第二条", "<!-- loj:paragraph number=1 -->", "次のとおりとする。", "<!-- loj:table number=1 -->"]
            for key, cells in rows:
                out.append(f"<!-- loj:row key={key} -->")
                for c in cells:
                    out += ["<!-- loj:cell -->", c, "<!-- loj:end-cell -->"]
                out.append("<!-- loj:end-row -->")
            return "\n".join(out + ["<!-- loj:end-table -->", "<!-- loj:end-paragraph -->"]) + "\n"

        old = table([("a", ["元日", "一月一日"]), ("b", ["成人の日", "一月十五日"])])
        new = table([("a", ["元日", "一月一日"]), ("b", ["成人の日", "一月の第二月曜日"])])
        units = v.parse_units(new)
        self.assertEqual([u.text for u in units if u.key[0] == "r"],
                         ["元日 ｜ 一月一日", "成人の日 ｜ 一月の第二月曜日"])
        self.assertEqual(v.diff_units(v.parse_units(old), units),
                         ["@@ 第二条 第1項 表1 @@", "- 成人の日 ｜ 一月十五日", "+ 成人の日 ｜ 一月の第二月曜日"])


class Moves(unittest.TestCase):
    def test_delete_and_shift_up(self):
        new = [("一", BODY["一"]), ("二", BODY["三"]), ("三", BODY["四"]), ("四", BODY["五"])]
        moves, d = v.diff_document(doc(ORIG), doc(new))
        self.assertEqual([(m.old.number, m.new.number) for m in moves],
                         [("第三条", "第二条"), ("第四条", "第三条"), ("第五条", "第四条")])
        # 位置による誤った対応（旧第二条と新第二条など）は出ず、削られた条だけが残る
        self.assertEqual(d, ["@@ 第二条 @@", "- 第二条", f"- {BODY['二']}"])

    def test_insert_and_shift_down(self):
        added = "鉱業権者は、鉱山ごとに、保安統括者を選任しなければならない。"
        new = [("一", BODY["一"]), ("二", added), ("三", BODY["二"]), ("四", BODY["三"]),
               ("五", BODY["四"]), ("六", BODY["五"])]
        moves, d = v.diff_document(doc(ORIG), doc(new))
        self.assertEqual(len(moves), 4)
        self.assertEqual(d, ["@@ 第二条 @@", "+ 第二条", f"+ {added}"])

    def test_no_shift_keeps_positional_diff(self):
        new = list(ORIG)
        new[3] = ("四", BODY["四"].replace("鉱山においては、", ""))
        moves, d = v.diff_document(doc(ORIG), doc(new))
        self.assertEqual(moves, [])
        self.assertEqual(d, v.diff_units(v.parse_units(doc(ORIG)), v.parse_units(doc(new))))

    def test_shifted_article_rewritten_is_not_paired(self):
        """繰り上げた条の本文も大きく変わった: 移動とはみなさず、別の条と対応させもしない。"""
        rewritten = "鉱業権者は、保安規程を変更したときは、遅滞なく届け出なければならない。"
        new = [("一", BODY["一"]), ("二", BODY["三"]), ("三", rewritten), ("四", BODY["五"])]
        moves, d = v.diff_document(doc(ORIG), doc(new))
        self.assertEqual({m.new.number for m in moves}, {"第二条", "第四条"})
        self.assertIn(f"- {BODY['四']}", d)
        self.assertIn(f"+ {rewritten}", d)

    def test_short_bodies_are_not_evidence(self):
        old = [("一", BODY["一"]), ("二", "削除"), ("三", "削除")]
        new = [("一", BODY["一"]), ("二", "削除")]
        moves, _ = v.diff_document(doc(old), doc(new))
        self.assertEqual(moves, [])

    def test_glyph_change_is_not_a_move(self):
        moves, d = v.diff_document(doc(ORIG, "條"), doc(ORIG, "条"))
        self.assertEqual(moves, [])
        self.assertTrue(d)            # 位置の鍵が変わるので差分は出る（移動の検出の範囲外）

    def test_render_moves(self):
        new = [("一", BODY["一"]), ("二", BODY["三"])]
        moves, _ = v.diff_document(doc(ORIG[:3]), doc(new))
        text = "\n".join(v.render_moves(moves))
        self.assertIn("条の移動の疑い", text)
        self.assertIn("| 第三条 | 第二条 | 100% |", text)


if __name__ == "__main__":
    unittest.main()
