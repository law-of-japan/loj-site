import unittest

import packages as pk

from loj_site import dates
from loj_site import document as d
from loj_site import model, validator

MD = """## 第一條
<!-- loj:paragraph number=1 -->
第一項の文。
<!-- loj:end-paragraph -->
<!-- loj:paragraph number=2 -->
２　第二項の文。
<!-- loj:item number=1 -->
一　号の文
<!-- loj:end-item -->
<!-- loj:end-paragraph -->
## 第二条の二
<!-- loj:paragraph number=1 -->
表の前の文。
<!-- loj:table number=1 -->
<!-- loj:row key=ab12 -->
<!-- loj:cell -->
元日
<!-- loj:end-cell -->
<!-- loj:cell -->
一月一日
<!-- loj:end-cell -->
<!-- loj:end-row -->
<!-- loj:end-table -->
<!-- loj:end-paragraph -->
## 第六十六条から第六十八条まで
削除
"""

SUPP = """# 附　則
<!-- loj:paragraph number=1 -->
１　この法律は、公布の日から施行する。
<!-- loj:end-paragraph -->
"""

SUPP_ARTICLES = """# 附　則
## 第一条
<!-- loj:paragraph number=1 -->
この法律は、公布の日から施行する。
<!-- loj:end-paragraph -->
## 第二条から第三条まで
削除

"""

SUPP_ARTICLES_REST = """## 第四条
<!-- loj:paragraph number=1 -->
経過措置の文。
<!-- loj:end-paragraph -->
"""


class NumbersTest(unittest.TestCase):
    def test_to_kanji(self):
        self.assertEqual([d.to_kanji(n) for n in (1, 10, 12, 20, 178)], ["一", "十", "十二", "二十", "百七十八"])


@pk.needs_validator
class ReadTest(unittest.TestCase):
    def split(self):
        """附則を二つのファイルに分けた法令。"""
        return pk.read([("main", MD), ("supplement/original", SUPP_ARTICLES), ("supplement/original", SUPP_ARTICLES_REST)],
                       {"original": "制定附則"})

    def test_node_ids(self):
        doc = pk.main(MD)
        ids = [n.id for n in doc.walk() if n.id]
        self.assertIn("main/article/1/paragraph/2/item/1", ids)
        self.assertIn("main/article/2-2/paragraph/1/table/1/row/ab12/cell/2", ids)
        self.assertIn("main/article/66:68", ids)
        self.assertEqual([u.id for u in doc.units()], ["main/article/1", "main/article/2-2", "main/article/66:68"])

    def test_text_is_kept_as_is(self):
        doc = pk.main(MD)
        para2 = next(n for n in doc.walk() if n.id == "main/article/1/paragraph/2")
        self.assertEqual(para2.text, "２　第二項の文。")
        cells = [n.text for n in doc.walk() if n.kind == "cell"]
        self.assertEqual(cells, ["元日", "一月一日"])

    def test_supplement_paragraphs_are_units(self):
        doc = pk.supplement(SUPP)
        self.assertEqual(doc.children[0].kind, "heading")
        self.assertEqual(doc.children[0].title, "附　則")
        units = doc.units()
        self.assertEqual([u.id for u in units], ["supplement/original/paragraph/1"])
        self.assertEqual(d.unit_label(units[0], doc), "附則第一項")

    def test_supplement_articles_differ_from_main(self):
        docs = self.split()
        units = [(u.id, d.unit_label(u, doc)) for doc in docs for u in doc.units()]
        self.assertEqual(units, [
            ("main/article/1", "第一條"), ("main/article/2-2", "第二条の二"),
            ("main/article/66:68", "第六十六条から第六十八条まで"),
            ("supplement/original/article/1", "附則第一条"),
            ("supplement/original/article/2:3", "附則第二条から第三条まで"),
            # 分割した次のファイルの条も、同じ附則に入る
            ("supplement/original/article/4", "附則第四条"),
        ])
        ids = [i for i, _ in units]
        self.assertEqual(len(ids), len(set(ids)))

    def test_several_supplements_are_told_apart(self):
        docs = pk.read([("main", MD), ("supplement/original", SUPP_ARTICLES), ("supplement/h11", SUPP)],
                       {"original": "制定附則", "h11": "平成十一年法律第百六十号附則"})
        labels = [d.unit_label(u, doc) for doc in docs if doc.is_supplement for u in doc.units()]
        self.assertEqual(labels, ["附則第一条（制定附則）", "附則第二条から第三条まで（制定附則）",
                                  "附則第一項（平成十一年法律第百六十号附則）"])

    def test_toc_groups(self):
        from loj_site import model
        rev = model.Rev({}, {}, self.split())
        groups = [(name, [u.label for u in units]) for name, units in rev.unit_groups()]
        self.assertEqual(groups, [
            ("", ["第一條", "第二条の二", "第六十六条から第六十八条まで"]),
            ("附則", ["附則第一条", "附則第二条から第三条まで", "附則第四条"]),
        ])


# 分類の所属は見出しの`#`の数ではなくrankで決める（HEAD-01・HEAD-02）。`#`の数をわざと揃えずに書く
DIVIDED = """# 第一編　総則
#### 第一章　通則
## 第一条
<!-- loj:paragraph number=1 -->
第一条の文。
<!-- loj:end-paragraph -->
## 第二章　人
### 第一節　能力
## 第二条
<!-- loj:paragraph number=1 -->
第二条の文。
<!-- loj:end-paragraph -->
### 第一節ノ二　住所
## 第三条
<!-- loj:paragraph number=1 -->
第三条の文。
<!-- loj:end-paragraph -->
# 第二編　物権
## 第四条
<!-- loj:paragraph number=1 -->
第四条の文。
<!-- loj:end-paragraph -->
"""

DIVIDED_REST = """## 第五条
<!-- loj:paragraph number=1 -->
第五条の文。
<!-- loj:end-paragraph -->
"""


@pk.needs_validator
class DivisionTest(unittest.TestCase):
    def docs(self):
        return pk.read([("main", DIVIDED), ("main", DIVIDED_REST), ("supplement/original", SUPP_ARTICLES),
                        ("supplement/original", SUPP_ARTICLES_REST)], {"original": "制定附則"})

    def test_division_ids(self):
        main = self.docs()[0]
        ids = [n.id for n in main.children if n.is_division]
        self.assertEqual(ids, ["main/part/1", "main/part/1/chapter/1", "main/part/1/chapter/2",
                               "main/part/1/chapter/2/section/1", "main/part/1/chapter/2/section/1-2", "main/part/2"])
        # 条のIDは分類を飛ばす（ID-01）
        self.assertEqual([u.id for u in main.units()], ["main/article/1", "main/article/2", "main/article/3",
                                                         "main/article/4", "main/article/5"])

    def test_paths_and_depths(self):
        docs = self.docs()
        got = [([h.title for h in u.path], u.depth) for doc in docs for u in doc.units()]
        self.assertEqual(got, [
            (["第一編　総則", "第一章　通則"], 2),
            (["第一編　総則", "第二章　人", "第一節　能力"], 3),
            (["第一編　総則", "第二章　人", "第一節ノ二　住所"], 3),
            (["第二編　物権"], 1),
            (["第二編　物権"], 1),                 # 分割した次のファイルも、開いている分類に属する
            ([], 1), ([], 1), ([], 1),             # 附則の条は附則の見出しの中。附則の見出しは分類でない
        ])
        heads = [(n.title, n.depth) for n in docs[0].children if n.kind == "heading"]
        self.assertEqual(heads[:4], [("第一編　総則", 0), ("第一章　通則", 1), ("第二章　人", 1), ("第一節　能力", 2)])
        supp = docs[1].children[0]
        self.assertEqual((supp.title, supp.is_division, supp.depth), ("附　則", False, 0))

    def test_trails(self):
        """見出しの所から今いる分類（外側から）。分類の見出しは自分を含み、分類でない見出しは空。"""
        docs = self.docs()
        got = [(n.title, [h.title for h in n.trail]) for doc in docs for n in doc.children if n.kind == "heading"]
        self.assertEqual(got, [
            ("第一編　総則", ["第一編　総則"]),
            ("第一章　通則", ["第一編　総則", "第一章　通則"]),
            ("第二章　人", ["第一編　総則", "第二章　人"]),
            ("第一節　能力", ["第一編　総則", "第二章　人", "第一節　能力"]),
            ("第一節ノ二　住所", ["第一編　総則", "第二章　人", "第一節ノ二　住所"]),
            ("第二編　物権", ["第二編　物権"]),
            ("附　則", []),
        ])

    def test_outline(self):
        docs = self.docs()
        units = [u for u in docs[0].units()]

        def shape(entries):
            return [(e["heading"].title, e["first"].number, e["last"].number, shape(e["children"]))
                    if isinstance(e, dict) else e.number for e in entries]

        self.assertEqual(shape(d.outline(units)), [
            ("第一編　総則", "1", "3", [
                ("第一章　通則", "1", "1", ["1"]),
                ("第二章　人", "2", "3", [("第一節　能力", "2", "2", ["2"]), ("第一節ノ二　住所", "3", "3", ["3"])]),
            ]),
            ("第二編　物権", "4", "5", ["4", "5"]),
        ])
        # 分類のない法令は、単位をそのまま並べる
        plain = pk.main(MD).units()
        self.assertEqual(d.outline(plain), plain)


def nested(inner: str) -> str:
    return f"## 第一条\n<!-- loj:paragraph number=1 -->\n次による。\n{inner}<!-- loj:end-paragraph -->\n"


TABLE = """<!-- loj:table number=1 -->
<!-- loj:row key=ab12{row} -->
<!-- loj:cell{cell} -->
あ
<!-- loj:end-cell -->
<!-- loj:cell -->
い
<!-- loj:end-cell -->
<!-- loj:end-row -->
<!-- loj:end-table -->
"""


@pk.needs_validator
class FromAstTest(unittest.TestCase):
    """サイトが本文を独自に読んでいたときに、読み違えていた・落としていた書き方（#61）。"""

    def test_caption_without_space(self):
        doc = pk.main("## 第一条（目的）\n" + pk.PARA.format(1, "本文。"))
        unit = doc.units()[0]
        self.assertEqual((unit.id, unit.title, d.unit_label(unit, doc)), ("main/article/1", "第一条（目的）", "第一条"))

    def test_reference_mark_is_text(self):
        doc = pk.main("## 第一条\n" + pk.PARA.format(1, "[第二条](lojref:main/article/2)による。")
                      + "## 第二条\n" + pk.PARA.format(1, "本文。"))
        self.assertEqual(doc.units()[0].plain(), "第一条\n第二条による。")

    def test_deleted_article(self):
        doc = pk.main("## 第一条\n" + pk.PARA.format(1, "本文。") + "## 第二条\n削除\n")
        self.assertEqual(doc.units()[1].plain(), "第二条\n削除")
        self.assertEqual([u.is_deleted for u in doc.units()], [False, True])

    def test_line_break_in_cell(self):
        """欄の中の改行を残す（docs/policy.md「本文と、本文の外の文」）。"""
        doc = pk.main("## 第一条\n" + pk.PARA.format(1, "次の表による。\n" + pk.table([("aaaa", ["あ", "六　い\n七　う"])])))
        self.assertEqual([n.text for n in doc.units()[0].walk() if n.kind == "cell"], ["あ", "六　い\n七　う"])

    def test_front_matter_comes_before_main(self):
        doc = pk.main("<!-- loj:toc -->\n第一章　総則\n第二章　雑則\n<!-- loj:end-toc -->\n" + pk.MAIN)
        self.assertEqual([(n.kind, n.text) for n in doc.children[:2]], [("line", "第一章　総則"), ("line", "第二章　雑則")])

    def test_appendix(self):
        doc = pk.appendix("# 別表第一\n備考の文。\n## 小見出し\n" + TABLE.format(row="", cell=""), "別表第一")
        self.assertEqual([(n.kind, n.title or n.text, n.level) for n in doc.children],
                         [("heading", "別表第一", 1), ("line", "備考の文。", 0), ("heading", "小見出し", 2), ("table", "", 0)])
        self.assertEqual((doc.scope, doc.group_name), ("appendix/a1", "別表第一"))

    def test_unsupported(self):
        """表示に対応していない構造は、黙って落とさずに止める。"""
        item = "<!-- loj:item number=1 -->\n一　号の文\n{}<!-- loj:end-item -->\n"
        cases = {
            "号の細分": (item.format("<!-- loj:subitem level=1 number=1 -->\nイ　細目\n<!-- loj:end-subitem -->\n"), "Subitem"),
            "列記": ("<!-- loj:list number=1 -->\n列記の文\n<!-- loj:end-list -->\n", "List"),
            "号の後の本文": (item.format("") + "後に続く文。\n", "号・表・図の後に続く本文"),
            "見出しの行": (TABLE.format(row=" role=header", cell="").replace(
                "<!-- loj:end-table -->", TABLE.format(row="", cell="").replace("ab12", "cd34").split("\n", 1)[1].rstrip("\n")), "role"),
        }
        for name, (inner, word) in cases.items():
            with self.subTest(name), self.assertRaisesRegex(d.Unsupported, word):
                pk.main(nested(inner))

    def test_merged_cells(self):
        """結合したセルは、占める行・列のすべてで、その字として読む。"""
        doc = pk.main("## 第一条\n" + pk.PARA.format(1, "次の表による。\n" + pk.table([
            ("aaaa", [("第一項", "rowspan=2"), "あ", "い"]),
            ("bbbb", ["う", "え"]),
            ("cccc", [("第二項", "colspan=2"), "お"])])))
        table = next(n for n in doc.walk() if n.kind == "table")
        self.assertTrue(table.has_spans)
        self.assertEqual([(c.text, c.rowspan, c.colspan) for r in table.children for c in r.children],
                         [("第一項", 2, 1), ("あ", 1, 1), ("い", 1, 1), ("う", 1, 1), ("え", 1, 1),
                          ("第二項", 1, 2), ("お", 1, 1)])
        self.assertEqual([r.plain() for r in table.children],
                         ["第一項 ｜ あ ｜ い", "第一項 ｜ う ｜ え", "第二項 ｜ 第二項 ｜ お"])
        self.assertEqual([[c.carried for c in r.row_cells()] for r in table.children],
                         [[False] * 3, [True, False, False], [False, True, False]])

    def test_merged_cells_in_the_middle(self):
        """上の行から続くセルが、行の途中や、行と列の両方に掛かるとき。"""
        doc = pk.main("## 第一条\n" + pk.PARA.format(1, "次の表による。\n" + pk.table([
            ("aaaa", ["あ", ("い", "rowspan=3"), "う"]),
            ("bbbb", ["え", "お"]),
            ("cccc", ["か", "き"]),
            ("dddd", [("く", "colspan=2 rowspan=2"), "け"]),
            ("eeee", ["こ"])])))
        table = next(n for n in doc.walk() if n.kind == "table")
        self.assertEqual([[c.text for c in r.row_cells()] for r in table.children],
                         [["あ", "い", "う"], ["え", "い", "お"], ["か", "い", "き"], ["く", "く", "け"], ["く", "く", "こ"]])

    def test_table_without_spans(self):
        doc = pk.main("## 第一条\n" + pk.PARA.format(1, "次の表による。\n" + pk.table([("aaaa", ["あ", "い"])])))
        self.assertFalse(next(n for n in doc.walk() if n.kind == "table").has_spans)

    def test_not_conforming(self):
        with self.assertRaises(validator.NotConforming):
            pk.main(pk.MAIN + "<!-- loj:bogus -->\n")


RUBY = "旗<ruby>竿<rt>ざお</rt></ruby>"
FIGURE = "<!-- loj:figure number={} -->\n"


@pk.needs_validator
class RubyAndFigureTest(unittest.TestCase):
    """ルビ・図・項の見出し（docs/policy.md「ルビと図」）。"""

    def test_ruby(self):
        doc = pk.main("## 第一条\n" + pk.PARA.format(1, f"𠮷の{RUBY}側と\n次の<ruby>行<rt>ぎょう</rt></ruby>。"))
        p = doc.units()[0].children[0]
        self.assertEqual(p.text, "𠮷の旗竿側と\n次の行。")
        self.assertEqual(p.segments(), [("𠮷の旗", ""), ("竿", "ざお"), ("側と\n次の", ""), ("行", "ぎょう"), ("。", "")])
        self.assertNotIn("ざお", doc.units()[0].plain())

    def test_ruby_in_item_and_cell(self):
        doc = pk.main(nested(f"<!-- loj:item number=1 -->\n一　{RUBY}\n<!-- loj:end-item -->\n" + pk.table([("aaaa", ["あ", RUBY])]) + "\n"))
        got = [(n.kind, n.segments()) for n in doc.walk() if n.rubies]
        self.assertEqual(got, [("item", [("一　旗", ""), ("竿", "ざお")]), ("cell", [("旗", ""), ("竿", "ざお")])])

    def test_ruby_is_part_of_the_content(self):
        plain, ruby, other = (pk.main("## 第一条\n" + pk.PARA.format(1, t)).units()[0]
                              for t in ("旗竿", RUBY, RUBY.replace("ざお", "さお")))
        self.assertEqual(plain.plain(), ruby.plain())
        self.assertEqual(len({n.content_key() for n in (plain, ruby, other)}), 3)

    def test_appendix(self):
        """附属資料では、図と行を出現の順に並べる。図の前後の行のルビも、その行に付く。"""
        doc = pk.appendix(f"# 別記\n前の{RUBY}\n{FIGURE.format(1)}後の行\nまた{RUBY}\n{FIGURE.format(2)}", "別記")
        self.assertEqual([(n.kind, n.id, n.segments()) for n in doc.children[1:]], [
            ("line", "", [("前の旗", ""), ("竿", "ざお")]), ("figure", "appendix/a1/figure/1", []),
            ("line", "", [("後の行", "")]), ("line", "", [("また旗", ""), ("竿", "ざお")]),
            ("figure", "appendix/a1/figure/2", [])])

    def test_ruby_on_blank_line(self):
        node = {"id": "x", "content": [{"text": "　\n文"}], "rubies": [{"offset": 0, "base": "　", "text": "あ"}]}
        with self.assertRaisesRegex(d.Unsupported, "空白だけの行のルビ"):
            d._lines(node)

    def test_comparison_with_prev_and_base(self):
        """列で前の版とも、基礎の版とも比べて、ルビのある条が変わっていれば止める。"""
        def rev(rid, text):
            return model.Rev({"id": rid}, {}, [pk.main("## 第一条\n" + pk.PARA.format(1, text))])
        for prev, base, stops in ((RUBY, RUBY, False), (RUBY, "旗竿", True), ("旗竿", RUBY, True), (RUBY, None, False)):
            with self.subTest(prev=prev, base=base):
                new = rev("new", RUBY)
                new.prev, new.base = rev("prev", prev), rev("base", base) if base else None
                if stops:
                    with self.assertRaisesRegex(d.Unsupported, "新旧対照の表示に対応していない: new: main/article/1"):
                        model.check_comparable(new)
                else:
                    model.check_comparable(new)

    def test_ruby_in_front_matter(self):
        for name in ("enact-statement", "toc", "preamble"):
            with self.subTest(name):
                doc = pk.main(f"<!-- loj:{name} -->\n{RUBY}\n<!-- loj:end-{name} -->\n" + pk.MAIN)
                self.assertEqual(doc.children[0].segments(), [("旗", ""), ("竿", "ざお")])

    def test_ruby_in_preamble(self):
        doc = pk.main(f"<!-- loj:preamble -->\n前文の一行目\n{RUBY}\n<!-- loj:end-preamble -->\n" + pk.MAIN)
        self.assertEqual([n.segments() for n in doc.children[:2]], [[("前文の一行目", "")], [("旗", ""), ("竿", "ざお")]])

    def test_figure_in_paragraph(self):
        doc = pk.main("## 第一条\n" + pk.PARA.format(1, "次の図による。\n" + FIGURE.format(1).rstrip()))
        p = doc.units()[0].children[0]
        self.assertEqual([(c.kind, c.id) for c in p.children], [("figure", "main/article/1/paragraph/1/figure/1")])
        self.assertEqual(model.excerpt(doc.units()[0]), "次の図による。…")
        with self.assertRaisesRegex(d.Unsupported, "図の後に続く本文"):
            pk.main("## 第一条\n" + pk.PARA.format(1, "次の図による。\n" + FIGURE.format(1) + "後の文。"))

    def test_fields_on_other_kinds(self):
        """読まない所に付いた項の見出し・ルビは、落とさずに止める。

        今の検査器はこうした版を合格にしないので、意味ASTのノードを直に与える。
        """
        ruby = [{"offset": 0, "base": "竿", "text": "ざお"}]
        reader = d._Reader(d.Document("main", "本則"), "main/")
        for kind, read in (("Part", reader.division), ("Article", reader.article), ("Item", reader.block),
                           ("Table", reader.block), ("Row", reader.block), ("Cell", reader.block), ("Figure", reader.block)):
            for key, value in (("caption", "（特例）"), ("rubies", ruby)):
                if key == "rubies" and kind in ("Item", "Cell"):
                    continue
                with self.subTest(kind=kind, key=key), self.assertRaisesRegex(d.Unsupported, key):
                    read({"kind": kind, "id": "main/x", "number": "1", "display": "竿", "status": "active",
                          "content": [], key: value})

    def test_caption(self):
        """項の見出しを文と分ける。ルビの位置は、見出しを除いた文での位置に直す。"""
        md = f"# 附　則\n<!-- loj:paragraph number=1 caption=present -->\n（特例）\n１　{RUBY}側。\n<!-- loj:end-paragraph -->\n"
        p = pk.supplement(md).units()[0]
        self.assertEqual((p.caption, p.text), ("（特例）", "１　旗竿側。"))
        self.assertEqual(p.segments(), [("１　旗", ""), ("竿", "ざお"), ("側。", "")])
        self.assertEqual(p.plain(), "（特例）\n１　旗竿側。")
        self.assertEqual((model.preview(p), model.excerpt(p)), ("（特例）旗竿側。",) * 2)
        self.assertEqual([(i, k, t) for i, k, t, _ in model.blocks(p)],
                         [(p.id + "#caption", "caption", "（特例）"), (p.id, "paragraph", "１　旗竿側。")])


class DatesTest(unittest.TestCase):
    def test_wareki(self):
        self.assertEqual(dates.jp("1948-07-20"), "1948年（昭和23年）7月20日")
        self.assertEqual(dates.jp("1989-02-17"), "1989年（平成元年）2月17日")
        self.assertEqual(dates.jp("2019-05-01"), "2019年（令和元年）5月1日")
        self.assertEqual(dates.jp("2019-04-30"), "2019年（平成31年）4月30日")


if __name__ == "__main__":
    unittest.main()
