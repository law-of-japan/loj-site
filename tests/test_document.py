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


class DatesTest(unittest.TestCase):
    def test_wareki(self):
        self.assertEqual(dates.jp("1948-07-20"), "1948年（昭和23年）7月20日")
        self.assertEqual(dates.jp("1989-02-17"), "1989年（平成元年）2月17日")
        self.assertEqual(dates.jp("2019-05-01"), "2019年（令和元年）5月1日")
        self.assertEqual(dates.jp("2019-04-30"), "2019年（平成31年）4月30日")


if __name__ == "__main__":
    unittest.main()
