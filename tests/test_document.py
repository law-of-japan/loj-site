import unittest

from loj_site import dates
from loj_site import document as d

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
<!-- loj:paragraph number=1 -->
削除
<!-- loj:end-paragraph -->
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
<!-- loj:paragraph number=1 -->
削除
<!-- loj:end-paragraph -->
"""

SUPP_ARTICLES_REST = """## 第四条
<!-- loj:paragraph number=1 -->
経過措置の文。
<!-- loj:end-paragraph -->
"""


def read_law(law: dict, files: dict[str, str]) -> list:
    return d.read_version(law, lambda path: files[path])


class NumbersTest(unittest.TestCase):
    def test_kanji(self):
        for s, n in [("一", 1), ("十", 10), ("十一", 11), ("二十三", 23), ("百七十八", 178), ("千二百", 1200), ("一〇", 10)]:
            self.assertEqual(d.kanji_to_int(s), n, s)

    def test_article_number(self):
        self.assertEqual(d.article_number("第二條"), "2")
        self.assertEqual(d.article_number("第二条の二"), "2-2")
        self.assertEqual(d.article_number("第十条の二の三　（目的）"), "10-2-3")
        self.assertEqual(d.article_number("第六十六条から第六十八条まで"), "66:68")
        self.assertIsNone(d.article_number("附　則"))
        self.assertIsNone(d.article_number("第一章　総則"))

    def test_to_kanji(self):
        self.assertEqual([d.to_kanji(n) for n in (1, 10, 12, 20, 178)], ["一", "十", "十二", "二十", "百七十八"])


class ParseTest(unittest.TestCase):
    def test_node_ids(self):
        doc = d.parse(MD, "main", "本則")
        ids = [n.id for n in doc.walk() if n.id]
        self.assertIn("main/article/1/paragraph/2/item/1", ids)
        self.assertIn("main/article/2-2/paragraph/1/table/1/row/ab12/cell/2", ids)
        self.assertIn("main/article/66:68", ids)
        self.assertEqual([u.id for u in doc.units()], ["main/article/1", "main/article/2-2", "main/article/66:68"])

    def test_text_is_kept_as_is(self):
        doc = d.parse(MD, "main", "本則")
        para2 = next(n for n in doc.walk() if n.id == "main/article/1/paragraph/2")
        self.assertEqual(para2.text, "２　第二項の文。")
        cells = [n.text for n in doc.walk() if n.kind == "cell"]
        self.assertEqual(cells, ["元日", "一月一日"])

    def test_supplement_paragraphs_are_units(self):
        doc = d.parse(SUPP, "supplement/original", "附則")
        self.assertEqual(doc.children[0].kind, "heading")
        self.assertEqual(doc.children[0].title, "附　則")
        units = doc.units()
        self.assertEqual([u.id for u in units], ["supplement/original/paragraph/1"])
        self.assertEqual(d.unit_label(units[0], doc), "附則第一項")

    def test_supplement_articles_differ_from_main(self):
        law = {"supplements": [{"key": "original", "title": "制定附則"}],
               "documents": [{"path": "main.md", "parent": "main"},
                             {"path": "s1.md", "parent": "supplement/original"},
                             {"path": "s2.md", "parent": "supplement/original"}]}
        docs = read_law(law, {"main.md": MD, "s1.md": SUPP_ARTICLES, "s2.md": SUPP_ARTICLES_REST})
        units = [(u.id, d.unit_label(u, doc)) for doc in docs for u in doc.units()]
        self.assertEqual(units, [
            ("main/article/1", "第一條"), ("main/article/2-2", "第二条の二"),
            ("main/article/66:68", "第六十六条から第六十八条まで"),
            ("supplement/original/article/1", "附則第一条"),
            ("supplement/original/article/2:3", "附則第二条から第三条まで"),
            # 附則の見出しのない後続のファイルにも、最初のファイルのラベルを付ける
            ("supplement/original/article/4", "附則第四条"),
        ])
        ids = [i for i, _ in units]
        self.assertEqual(len(ids), len(set(ids)))

    def test_several_supplements_are_told_apart(self):
        law = {"supplements": [{"key": "original", "title": "制定附則"}, {"key": "h11", "title": "平成十一年法律第百六十号附則"}],
               "documents": [{"path": "main.md", "parent": "main"},
                             {"path": "s1.md", "parent": "supplement/original"},
                             {"path": "s2.md", "parent": "supplement/h11"}]}
        docs = read_law(law, {"main.md": MD, "s1.md": SUPP_ARTICLES, "s2.md": SUPP})
        labels = [d.unit_label(u, doc) for doc in docs if doc.is_supplement for u in doc.units()]
        self.assertEqual(labels, ["附則第一条（制定附則）", "附則第二条から第三条まで（制定附則）",
                                  "附則第一項（平成十一年法律第百六十号附則）"])

    def test_toc_groups(self):
        from loj_site import model
        law = {"supplements": [{"key": "original", "title": "制定附則"}],
               "documents": [{"path": "main.md", "parent": "main"},
                             {"path": "s1.md", "parent": "supplement/original"},
                             {"path": "s2.md", "parent": "supplement/original"}]}
        docs = read_law(law, {"main.md": MD, "s1.md": SUPP_ARTICLES, "s2.md": SUPP_ARTICLES_REST})
        rev = model.Rev({}, law, docs, {})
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


class DivisionTest(unittest.TestCase):
    def docs(self):
        law = {"supplements": [{"key": "original", "title": "制定附則"}],
               "documents": [{"path": "a.md", "parent": "main"}, {"path": "b.md", "parent": "main"},
                             {"path": "s1.md", "parent": "supplement/original"},
                             {"path": "s2.md", "parent": "supplement/original"}]}
        return read_law(law, {"a.md": DIVIDED, "b.md": DIVIDED_REST, "s1.md": SUPP_ARTICLES,
                              "s2.md": SUPP_ARTICLES_REST})

    def test_division_ids(self):
        main = self.docs()[0]
        ids = [n.id for n in main.children if n.is_division]
        self.assertEqual(ids, ["main/part/1", "main/part/1/chapter/1", "main/part/1/chapter/2",
                               "main/part/1/chapter/2/section/1", "main/part/1/chapter/2/section/1-2", "main/part/2"])
        # 条のIDは分類を飛ばす（ID-01）
        self.assertEqual([u.id for u in main.units()], ["main/article/1", "main/article/2", "main/article/3",
                                                         "main/article/4"])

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
        supp = docs[2].children[0]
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
        units = [u for doc in docs[:2] for u in doc.units()]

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
        plain = d.parse(MD, "main", "本則").units()
        self.assertEqual(d.outline(plain), plain)

    def test_not_divisions(self):
        self.assertIsNone(d.division_of("附　則"))
        self.assertIsNone(d.division_of("第一条"))
        self.assertIsNone(d.division_of("第一章"))           # 名称のない分類は分類として読まない
        self.assertEqual(d.division_of("第二章の二　補則"), (2, "chapter", "2-2"))
        self.assertEqual(d.division_of("第三款 雑則"), (4, "subsection", "3"))


class DatesTest(unittest.TestCase):
    def test_wareki(self):
        self.assertEqual(dates.jp("1948-07-20"), "1948年（昭和23年）7月20日")
        self.assertEqual(dates.jp("1989-02-17"), "1989年（平成元年）2月17日")
        self.assertEqual(dates.jp("2019-05-01"), "2019年（令和元年）5月1日")
        self.assertEqual(dates.jp("2019-04-30"), "2019年（平成31年）4月30日")


if __name__ == "__main__":
    unittest.main()
