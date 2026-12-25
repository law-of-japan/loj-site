"""版の名前（model.revision_name）の試験。"""

from __future__ import annotations

import unittest

from loj_site import model as m

REGISTRY = {"20170616-law-63": {"label": "天皇の退位等に関する皇室典範特例法（平成二十九年法律第六十三号）"}}


def rev(label: str, rid: str, from_label: str, bases: int = 1) -> m.Rev:
    r = m.Rev({"id": "x", "label": label, "basis": [{"relation": f"rel{i}"} for i in range(bases)]}, {}, [])
    r.relation = {"id": "rel0", "from": {"id": rid, "label": from_label}}
    return r


class RevisionName(unittest.TestCase):
    def test_from_registry(self):
        r = rev("平成29年法律第63号（天皇の退位等に関する皇室典範特例法）附則第十条による改正後",
                "20170616-law-63", "平成二十九年法律第六十三号")
        self.assertEqual(m.revision_name(r, REGISTRY), "平成二十九年法律第六十三号による改正後")

    def test_from_relation_when_not_in_registry(self):
        r = rev("令和2年法律第1号による改正後", "20200101-law-1", "令和二年法律第一号")
        self.assertEqual(m.revision_name(r, REGISTRY), "令和二年法律第一号による改正後")

    def test_keep_label_when_no_law_number(self):
        # 台帳になく、関係のlabelが法令番号の形でなければ、履歴のlabelのまま
        for from_label in ("令和2年法律第1号", "何々法", "令和二年法律第一号附則第十条", ""):
            with self.subTest(from_label=from_label):
                r = rev("令和2年法律第1号による改正後", "20200101-law-1", from_label)
                self.assertEqual(m.revision_name(r, REGISTRY), "令和2年法律第1号による改正後")

    def test_keep_label_with_two_amending_laws(self):
        r = rev("二つの法律による改正後", "20170616-law-63", "平成二十九年法律第六十三号", bases=2)
        self.assertEqual(m.revision_name(r, REGISTRY), "二つの法律による改正後")

    def test_original_version(self):
        r = m.Rev({"id": "x", "label": "制定（昭和23年9月28日官報正誤反映）"}, {}, [])
        self.assertEqual(m.revision_name(r, REGISTRY), "制定（昭和23年9月28日官報正誤反映）")


class LineBreaks(unittest.TestCase):
    def test_excerpts_are_one_line(self):
        """読む助けの書き出しでは、本文の改行を空白にする。本文（`Node.text`）は変えない。"""
        node = m.Node("article", "main/article/1", children=[m.Node("paragraph", "p", text="一行目\n二行目")])
        self.assertEqual(m.preview(node), "一行目 二行目")
        self.assertEqual(m.excerpt(node), "一行目 二行目")
        self.assertEqual(node.children[0].text, "一行目\n二行目")


class ConditionScope(unittest.TestCase):
    def test_shown_only_when_not_in_text(self):
        """対象の範囲は、条件の原文にない字句のときだけ添える（docs/policy.md「適用の条件がある版」）。"""
        self.assertEqual(m.Rev.condition_scope({"scope": {"text": "第三条"}, "text": "なお従前の例による。"}), "第三条")
        self.assertEqual(m.Rev.condition_scope({"scope": {"text": "第三条"}, "text": "第三条の規定は、適用しない。"}), "")


if __name__ == "__main__":
    unittest.main()
