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


def arts(items: list[tuple[str, str]], para2: str = "") -> str:
    """一項の条を並べた本文。`para2`があれば、最後の条に第二項を足す。"""
    out = []
    for n, text in items:
        out += [f"## 第{n}条", "<!-- loj:paragraph number=1 -->", text, "<!-- loj:end-paragraph -->"]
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

    def test_articles_in_text_order(self):
        """項の変わった条が、表の行の変わった条より後にあれば、後に並べる（#23）。"""
        def two(day: str, third: str) -> str:
            return law([BASE[0], ("b", "成人の日", day)]) + "\n".join(
                ["## 第三条", "<!-- loj:paragraph number=1 -->", third, "<!-- loj:end-paragraph -->"]) + "\n"
        cs = c.changes(two("一月十五日", "休日とする。"), two("一月の第二月曜日", "休日とする（改）。"))
        self.assertEqual(c.summary(cs), "第二条（変更1）、第三条（変更1）")
        self.assertEqual([x["article"] for x in cs], ["第二条", "第三条"])

    def test_deleted_article_in_old_place(self):
        """新しい版にない条は、古い版でその前にあった条の後に置く。"""
        def art(n: str, text: str) -> str:
            return f"## 第{n}条\n<!-- loj:paragraph number=1 -->\n{text}\n<!-- loj:end-paragraph -->\n"
        old = art("一", "削る。") + law(BASE) + art("三", "削る。") + art("四", "残す。")
        new = law(BASE[:1]) + art("四", "残す（改）。")
        cs = c.changes(old, new)
        self.assertEqual([x["article"] for x in cs], ["第一条", "第二条", "第三条", "第四条"])
        self.assertEqual([x["op"] for x in cs], ["delete", "delete", "delete", "replace"])

    def test_title_headline_without_summary(self):
        """題名による一言は、概要を付けず、変わった箇所の数だけを添える（#71）。"""
        self.assertEqual(c.title_headline("平成三十年法律第五十七号", 422),
                         "平成三十年法律第五十七号による改正（422か所）")
        self.assertEqual(c.title_headline("平成三十年法律第五十七号", 0), "平成三十年法律第五十七号による改正")

    def test_places(self):
        cs = c.changes(arts([("一", "a")]), arts([("一", "b"), ("二", "c")], para2="d"))
        self.assertEqual(c.places(cs), 2)

    def test_consecutive_articles_make_a_range(self):
        """間に変わっていない条を挟まずに続く条は、範囲にまとめる（#71）。"""
        old = arts([("一", "a")])
        new = arts([("一", "a"), ("二", "b"), ("三", "c"), ("四", "d")], para2="e")
        cs = c.changes(old, new)
        self.assertEqual(c.summary_parts(cs), ["第二条〜第四条（3か条、追加4）"])

    def test_two_articles_stay_apart(self):
        cs = c.changes(arts([("一", "a")]), arts([("一", "a"), ("二", "b"), ("三", "c")]))
        self.assertEqual(c.summary(cs), "第二条（追加1）、第三条（追加1）")

    def test_unchanged_article_breaks_a_range(self):
        """変わっていない条を間に挟む条は、同じ範囲にまとめない。"""
        names = ["一", "二", "三", "四", "五", "六", "七"]
        old = arts([(n, "a") for n in names])
        new = arts([(n, "a" if n == "四" else "b") for n in names])
        cs = c.changes(old, new)
        self.assertEqual(c.summary_parts(cs), ["第一条〜第三条（3か条、変更3）", "第五条〜第七条（3か条、変更3）"])

    def test_deleted_article_between_breaks_a_range(self):
        """古い版にだけある条も、間に挟まる条として数える。変わっていなければ範囲を切る。"""
        old = arts([("一", "a"), ("二", "a"), ("三", "a"), ("四", "a")])
        new = arts([("一", "b"), ("二", "b"), ("三", "a"), ("四", "b")])
        self.assertEqual(c.summary(c.changes(old, new)), "第一条（変更1）、第二条（変更1）、第四条（変更1）")
        new = arts([("一", "b"), ("二", "b"), ("四", "b")])
        self.assertEqual(c.summary_parts(c.changes(old, new)), ["第一条〜第四条（4か条、変更3・削除1）"])

    def test_range_does_not_cross_scopes(self):
        """本則の条と附則の条は、番号が続いても同じ範囲にまとめない。"""
        main = c.changes(arts([]), arts([("一", "a"), ("二", "b")]))
        supp = c.changes(arts([]), arts([("三", "a"), ("四", "b")]), head="附則")
        self.assertEqual(c.summary(main + supp), "第一条（追加1）、第二条（追加1）、附則第三条（追加1）、附則第四条（追加1）")


def supp(*paras: str) -> str:
    out = ["# 附　則"]
    for i, t in enumerate(paras, 1):
        out += [f"<!-- loj:paragraph number={i} -->", t, "<!-- loj:end-paragraph -->"]
    return "\n".join(out) + "\n"


SUPP_ARTICLES = """# 附　則
## 第一条　（施行期日）
<!-- loj:paragraph number=1 -->
この法律は、公布の日から施行する。
<!-- loj:end-paragraph -->
"""


class SupplementChanges(unittest.TestCase):
    """附則の変更も数え、条・項の名前に附則の見出しのラベルを付ける（#9）。"""

    def test_paragraph_form(self):
        cs = c.changes(supp("１　施行する。"), supp("１　施行する。", "２　経過措置。"), head="附則")
        self.assertEqual(c.headline(cs), "附則第二項を加える。")
        self.assertEqual(c.summary(cs), "附則（追加1）")

    def test_article_form(self):
        new = SUPP_ARTICLES + "<!-- loj:paragraph number=2 -->\n２　経過措置。\n<!-- loj:end-paragraph -->\n"
        cs = c.changes(SUPP_ARTICLES, new, head="附則")
        self.assertEqual(c.headline(cs), "附則第一条第二項を加える。")
        self.assertEqual(c.summary(cs), "附則第一条（追加1）")

    def test_note_when_two_supplements(self):
        cs = c.changes(supp("１　施行する。"), supp("１　改めて施行する。"), head="附則", note="制定附則")
        self.assertEqual(c.headline(cs), "附則第一項（制定附則）を改める。")
        self.assertEqual(c.summary(cs), "附則（制定附則）：変更1")

    def test_appendix_group(self):
        """別表等の組は、組の名前（`head`）を条の外の項・表の名前とする。"""
        cs = c.changes(supp("１　a"), supp("１　b"), head="別表第一")
        self.assertEqual(c.headline(cs), "別表第一第一項を改める。")
        self.assertEqual(c.summary(cs), "別表第一（変更1）")
        rows = law(BASE).replace("## 第二条\n", "# 別表第一\n")
        cs = c.changes(rows, law(BASE + [("c", "海の日", "七月二十日")]).replace("## 第二条\n", "# 別表第一\n"),
                       head="別表第一")
        self.assertEqual(c.headline(cs), "別表第一の表に「海の日」（七月二十日）を加える。")

    def test_main_paragraph_outside_article(self):
        cs = c.changes(supp("１　a"), supp("１　b"))
        self.assertEqual(c.headline(cs), "本則第一項を改める。")


class RevChanges(unittest.TestCase):
    """版の変更の一覧は、本則と附則の両方を比べる。"""

    def rev(self, files: dict[str, str]):
        from loj_site import document, model
        law = {"supplements": [{"key": "original", "title": "制定附則"}],
               "documents": [{"path": "main.md", "parent": "main"},
                             {"path": "supplement.md", "parent": "supplement/original"}]}
        docs = document.read_version(law, lambda path: files[path])
        return model.Rev({}, law, docs, {d["parent"]: files[d["path"]] for d in law["documents"]})

    def test_only_supplement_changed(self):
        from loj_site import model
        old = self.rev({"main.md": law(BASE), "supplement.md": supp("１　施行する。")})
        new = self.rev({"main.md": law(BASE), "supplement.md": supp("１　施行する。", "２　経過措置。")})
        cs = model.rev_changes(old, new)
        self.assertEqual(c.headline(cs), "附則第二項を加える。")
        self.assertEqual(c.summary(cs), "附則（追加1）")

    def test_main_then_supplement(self):
        from loj_site import model
        old = self.rev({"main.md": law(BASE), "supplement.md": supp("１　施行する。")})
        new = self.rev({"main.md": law(BASE + [("c", "海の日", "七月二十日")]),
                        "supplement.md": supp("１　施行する。", "２　経過措置。")})
        cs = model.rev_changes(old, new)
        self.assertEqual(c.headline(cs), "第二条の表に「海の日」（七月二十日）を加える、附則第二項を加える。")
        self.assertEqual(c.summary(cs), "第二条（追加1）、附則（追加1）")


if __name__ == "__main__":
    unittest.main()
