"""変更の一覧と一言の試験。"""

from __future__ import annotations

import unittest

import packages as pk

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


def arts(items: list[tuple[str, str]], para2: str = "") -> str:
    """一項の条を並べた本文。`para2`があれば、最後の条に第二項を足す。"""
    out = []
    for n, text in items:
        out += [f"## 第{n}条", "<!-- loj:paragraph number=1 -->", text, "<!-- loj:end-paragraph -->"]
    if para2:
        out += ["<!-- loj:paragraph number=2 -->", para2, "<!-- loj:end-paragraph -->"]
    return "\n".join(out) + "\n"


BASE = [("aaaa", "元日", "一月一日"), ("bbbb", "成人の日", "一月十五日")]


def main_changes(old: str, new: str) -> list[dict]:
    return c.changes(pk.main(old), pk.main(new))


def spans(rows: list[tuple[str, list]]) -> str:
    return "## 第三条\n" + pk.PARA.format(1, "次の表のとおり読み替える。\n" + pk.table(rows))


A, B = ("aaaa", [("第一項", "rowspan=2"), "皇太子", "皇嗣"]), ("bbbb", ["皇孫", "皇嗣の子"])


@pk.needs_validator
class MergedCells(unittest.TestCase):
    """上の行から欄が続く表（読替えの表等）の変更。"""

    def one(self, old: list, new: list) -> tuple[list, str | None]:
        cs = main_changes(spans(old), spans(new))
        return [(x["op"], x["key"]) for x in cs], c.headline(cs)

    def test_add_and_delete_in_group(self):
        """またがる欄は行の名前にしない。またがる行の数だけが変わった行は、変わったと数えない。"""
        three = [("aaaa", [("第一項", "rowspan=3"), "皇太子", "皇嗣"]), B, ("cccc", ["東宮", "皇嗣の宮"])]
        self.assertEqual(self.one([A, B], three), ([("add", "cccc")], "第三条の表の「第一項」に「東宮」（皇嗣の宮）を加える。"))
        self.assertEqual(self.one(three, [A, B]), ([("delete", "cccc")], "第三条の表の「第一項」から「東宮」（皇嗣の宮）を削る。"))

    def test_first_row_deleted(self):
        """組の一行目が削られ、続いていた欄のセルが次の行に移っても、次の行は変わったと数えない。"""
        self.assertEqual(self.one([A, B], [("bbbb", ["第一項", *B[1]])]),
                         ([("delete", "aaaa")], "第三条の表の「第一項」から「皇太子」（皇嗣）を削る。"))

    def test_continued_row_replaced(self):
        self.assertEqual(self.one([A, B], [A, ("bbbb", ["皇孫", "皇嗣の孫"])]),
                         ([("replace", "bbbb")], "第三条の表の「第一項」の「皇孫」を「皇嗣の子」から「皇嗣の孫」に改める。"))

    def test_shared_cell_replaced_once(self):
        self.assertEqual(self.one([A, B], [("aaaa", [("第二項", "rowspan=2"), "皇太子", "皇嗣"]), B]),
                         ([("replace", "aaaa")], "第三条の表の「第一項」を「第二項」に改める。"))

    def test_group_added_is_one_sentence(self):
        self.assertEqual(self.one([("dddd", ["第三項", "い", "う"])], [("dddd", ["第三項", "い", "う"]), A, B])[1],
                         "第三条の表の「第一項」に「皇太子」（皇嗣）「皇孫」（皇嗣の子）を加える。")

    def test_only_the_extent_of_merging_changed(self):
        """字の並びが同じでも、欄の掛かる行が変われば、変わったとする。"""
        old = [("aaaa", [("あ", "rowspan=2"), "い"]), ("bbbb", ["う"])]
        new = [("aaaa", ["あ", ("い", "rowspan=2")]), ("bbbb", ["う"])]
        self.assertEqual(self.one(old, new)[0], [("replace", "bbbb")])


@pk.needs_validator
class Changes(unittest.TestCase):
    def test_add_rows_makes_one_sentence(self):
        new = BASE + [("cccc", "海の日", "七月二十日"), ("dddd", "山の日", "八月十一日")]
        cs = main_changes(law(BASE), law(new))
        self.assertEqual([(x["op"], x["unit"], x["key"]) for x in cs], [("add", "row", "cccc"), ("add", "row", "dddd")])
        self.assertEqual(c.headline(cs), "第二条の表に「海の日」（七月二十日）「山の日」（八月十一日）を加える。")
        self.assertEqual(c.summary(cs), "第二条（追加2）")

    def test_replace_row_date(self):
        new = [BASE[0], ("bbbb", "成人の日", "一月の第二月曜日")]
        cs = main_changes(law(BASE), law(new))
        self.assertEqual(c.headline(cs), "第二条の表の「成人の日」を「一月十五日」から「一月の第二月曜日」に改める。")

    def test_paragraph_add(self):
        cs = main_changes(law(BASE), law(BASE, "２　前項の規定にかかわらず、…"))
        self.assertEqual(c.headline(cs), "第二条第二項を加える。")

    def test_large_change_has_no_headline(self):
        new = [(k, n + "（改）", d) for k, n, d in BASE] + [("cccc", "x", "y"), ("dddd", "z", "w")]
        cs = main_changes(law(BASE), law(new))
        self.assertGreater(len(cs), c.SMALL)
        self.assertIsNone(c.headline(cs))

    def test_articles_in_text_order(self):
        """項の変わった条が、表の行の変わった条より後にあれば、後に並べる（#23）。"""
        def two(day: str, third: str) -> str:
            return law([BASE[0], ("bbbb", "成人の日", day)]) + "\n".join(
                ["## 第三条", "<!-- loj:paragraph number=1 -->", third, "<!-- loj:end-paragraph -->"]) + "\n"
        cs = main_changes(two("一月十五日", "休日とする。"), two("一月の第二月曜日", "休日とする（改）。"))
        self.assertEqual(c.summary(cs), "第二条（変更1）、第三条（変更1）")
        self.assertEqual([x["article"] for x in cs], ["第二条", "第三条"])

    def test_deleted_article_in_old_place(self):
        """新しい版にない条は、古い版でその前にあった条の後に置く。"""
        def art(n: str, text: str) -> str:
            return f"## 第{n}条\n<!-- loj:paragraph number=1 -->\n{text}\n<!-- loj:end-paragraph -->\n"
        old = art("一", "削る。") + law(BASE) + art("三", "削る。") + art("四", "残す。")
        new = law(BASE[:1]) + art("四", "残す（改）。")
        cs = main_changes(old, new)
        self.assertEqual([x["article"] for x in cs], ["第一条", "第二条", "第三条", "第四条"])
        self.assertEqual([x["op"] for x in cs], ["delete", "delete", "delete", "replace"])

    def test_title_headline_without_summary(self):
        """題名による一言は、概要を付けず、変わった箇所の数だけを添える（#71）。"""
        self.assertEqual(c.title_headline("平成三十年法律第五十七号", 422),
                         "平成三十年法律第五十七号による改正（422か所）")
        self.assertEqual(c.title_headline("平成三十年法律第五十七号", 0), "平成三十年法律第五十七号による改正")

    def test_places(self):
        cs = main_changes(arts([("一", "a")]), arts([("一", "b"), ("二", "c")], para2="２　d"))
        self.assertEqual(c.places(cs), 2)

    def test_consecutive_articles_make_a_range(self):
        """間に変わっていない条を挟まずに続く条は、範囲にまとめる（#71）。"""
        old = arts([("一", "a")])
        new = arts([("一", "a"), ("二", "b"), ("三", "c"), ("四", "d")], para2="２　e")
        cs = main_changes(old, new)
        self.assertEqual(c.summary_parts(cs), ["第二条〜第四条（3か条、追加4）"])

    def test_two_articles_stay_apart(self):
        cs = main_changes(arts([("一", "a")]), arts([("一", "a"), ("二", "b"), ("三", "c")]))
        self.assertEqual(c.summary(cs), "第二条（追加1）、第三条（追加1）")

    def test_unchanged_article_breaks_a_range(self):
        """変わっていない条を間に挟む条は、同じ範囲にまとめない。"""
        names = ["一", "二", "三", "四", "五", "六", "七"]
        old = arts([(n, "a") for n in names])
        new = arts([(n, "a" if n == "四" else "b") for n in names])
        cs = main_changes(old, new)
        self.assertEqual(c.summary_parts(cs), ["第一条〜第三条（3か条、変更3）", "第五条〜第七条（3か条、変更3）"])

    def test_deleted_article_between_breaks_a_range(self):
        """古い版にだけある条も、間に挟まる条として数える。変わっていなければ範囲を切る。"""
        old = arts([("一", "a"), ("二", "a"), ("三", "a"), ("四", "a")])
        new = arts([("一", "b"), ("二", "b"), ("三", "a"), ("四", "b")])
        self.assertEqual(c.summary(main_changes(old, new)), "第一条（変更1）、第二条（変更1）、第四条（変更1）")
        new = arts([("一", "b"), ("二", "b"), ("四", "b")])
        self.assertEqual(c.summary_parts(main_changes(old, new)), ["第一条〜第四条（4か条、変更3・削除1）"])

    def test_range_does_not_cross_scopes(self):
        """本則の条と附則の条は、番号が続いても同じ範囲にまとめない。"""
        main = c.changes(None, pk.main(arts([("一", "a"), ("二", "b")])))
        supp = c.changes(None, pk.supplement("# 附　則\n" + arts([("三", "a"), ("四", "b")])), head="附則")
        self.assertEqual(c.summary(main + supp), "第一条（追加1）、第二条（追加1）、附則第三条（追加1）、附則第四条（追加1）")


def supp(*paras: str) -> str:
    out = ["# 附　則"]
    for i, t in enumerate(paras, 1):
        out += [f"<!-- loj:paragraph number={i} -->", t, "<!-- loj:end-paragraph -->"]
    return "\n".join(out) + "\n"


SUPP_ARTICLES = """# 附　則
## 第一条（施行期日）
<!-- loj:paragraph number=1 -->
この法律は、公布の日から施行する。
<!-- loj:end-paragraph -->
"""


@pk.needs_validator
class SupplementChanges(unittest.TestCase):
    """附則の変更も数え、条・項の名前に附則の見出しのラベルを付ける（#9）。"""

    def test_paragraph_form(self):
        cs = c.changes(pk.supplement(supp("１　施行する。")), pk.supplement(supp("１　施行する。", "２　経過措置。")), head="附則")
        self.assertEqual(c.headline(cs), "附則第二項を加える。")
        self.assertEqual(c.summary(cs), "附則（追加1）")

    def test_article_form(self):
        new = SUPP_ARTICLES + "<!-- loj:paragraph number=2 -->\n２　経過措置。\n<!-- loj:end-paragraph -->\n"
        cs = c.changes(pk.supplement(SUPP_ARTICLES), pk.supplement(new), head="附則")
        self.assertEqual(c.headline(cs), "附則第一条第二項を加える。")
        self.assertEqual(c.summary(cs), "附則第一条（追加1）")

    def test_note_when_two_supplements(self):
        cs = c.changes(pk.supplement(supp("１　施行する。")), pk.supplement(supp("１　改めて施行する。")), head="附則", note="制定附則")
        self.assertEqual(c.headline(cs), "附則第一項（制定附則）を改める。")
        self.assertEqual(c.summary(cs), "附則（制定附則）：変更1")

    def test_appendix_group(self):
        """別表等の組は、組の名前（`head`）を条の外の表の名前とする。"""
        def table(rows):
            lines = law(rows).split("\n")
            return pk.appendix("\n".join(["# 別表第一"] + lines[lines.index("<!-- loj:table number=1 -->"):
                                                                lines.index("<!-- loj:end-table -->") + 1]) + "\n", "別表第一")
        cs = c.changes(table(BASE), table(BASE + [("cccc", "海の日", "七月二十日")]), head="別表第一")
        self.assertEqual(c.headline(cs), "別表第一の表に「海の日」（七月二十日）を加える。")
        self.assertEqual(c.summary(cs), "別表第一（追加1）")

    def test_main_paragraph_outside_article(self):
        cs = main_changes(supp("a").replace("# 附　則\n", ""), supp("b").replace("# 附　則\n", ""))
        self.assertEqual(c.headline(cs), "本則第一項を改める。")


@pk.needs_validator
class RevChanges(unittest.TestCase):
    """版の変更の一覧は、本則と附則の両方を比べる。"""

    def rev(self, main: str, supplement: str):
        from loj_site import model
        return model.Rev({}, {}, pk.read([("main", main), ("supplement/original", supplement)], {"original": "制定附則"}))

    def test_only_supplement_changed(self):
        from loj_site import model
        old = self.rev(law(BASE), supp("１　施行する。"))
        new = self.rev(law(BASE), supp("１　施行する。", "２　経過措置。"))
        cs = model.rev_changes(old, new)
        self.assertEqual(c.headline(cs), "附則第二項を加える。")
        self.assertEqual(c.summary(cs), "附則（追加1）")

    def test_main_then_supplement(self):
        from loj_site import model
        old = self.rev(law(BASE), supp("１　施行する。"))
        new = self.rev(law(BASE + [("cccc", "海の日", "七月二十日")]),
                        supp("１　施行する。", "２　経過措置。"))
        cs = model.rev_changes(old, new)
        self.assertEqual(c.headline(cs), "第二条の表に「海の日」（七月二十日）を加える、附則第二項を加える。")
        self.assertEqual(c.summary(cs), "第二条（追加1）、附則（追加1）")


if __name__ == "__main__":
    unittest.main()
