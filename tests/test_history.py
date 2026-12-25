"""版の選び方・並べ方と、今の版の試験。"""

from __future__ import annotations

import datetime as dt
import unittest

from loj_site import history as h


def rev(rid, date, based_on=None, **extra):
    r = {"id": rid, "status": "active", "basedOn": based_on,
         "effective": {"state": "date", "precision": "day", "value": date}}
    r.update(extra)
    return r


class Select(unittest.TestCase):
    def test_order_by_date_then_based_on(self):
        hist = {"revisions": [
            rev("c", "2000-01-01", "b"),
            rev("b", "2000-01-01", "a"),       # 同日: basedOn の先後を守る
            rev("a", "1990-01-01"),
        ]}
        self.assertEqual([r["id"] for r in h.select(hist).listed], ["a", "b", "c"])

    def test_excluded_revisions(self):
        hist = {"revisions": [
            rev("a", "1990-01-01"),
            rev("x", "2000-01-01", "a", status="retracted"),
            {"id": "y", "status": "active", "basedOn": "a",
             "effective": {"state": "unknown", "raw": "政令で定める日"}},
        ]}
        plan = h.select(hist)
        self.assertEqual([r["id"] for r in plan.listed], ["a"])
        self.assertEqual([r["id"] for r, _ in plan.unlisted], ["x", "y"])

    def test_conditions(self):
        """適用の条件がある版は、併存する版がなければ並べ、あれば除く（docs/policy.md「適用の条件がある版」）。"""
        cond = {"state": "conditions", "conditions": [{"text": "条件"}]}
        hist = {"revisions": [rev("a", "1990-01-01"), rev("z", "2001-01-01", "a", applicability=cond)]}
        plan = h.select(hist)
        self.assertEqual([r["id"] for r in plan.listed], ["a", "z"])
        self.assertEqual(plan.unlisted, [])
        self.assertEqual(h.current(plan, dt.date(2001, 1, 1))["id"], "z")
        hist["revisions"].append(rev("w", "2001-01-01", "a"))
        plan = h.select(hist)
        self.assertEqual([r["id"] for r in plan.listed], ["a", "w"])
        self.assertEqual([r["id"] for r, _ in plan.unlisted], ["z"])
        self.assertEqual(plan.concurrent, {"w": ["z"]})
        self.assertEqual(h.current(plan, dt.date(2001, 1, 1))["id"], "w")
        hist["revisions"][-1]["applicability"] = cond       # どちらにも条件があれば、どちらも並べない
        plan = h.select(hist)
        self.assertEqual([r["id"] for r in plan.listed], ["a"])
        self.assertEqual([r["id"] for r, _ in plan.unlisted], ["z", "w"])

    def test_undated_revisions(self):
        """施行日だけが確定しない、本文のある版を別に並べる（docs/policy.md「施行日の確定しない版」）。"""
        unknown = {"state": "unknown", "reason": "未照合"}
        hist = {"revisions": [
            rev("a", "1990-01-01", text={"status": "complete"}),
            {"id": "u", "status": "active", "effective": unknown, "text": {"status": "complete"}},
            {"id": "p", "status": "active", "effective": unknown, "text": {"status": "partial"}},
            {"id": "n", "status": "active", "effective": unknown},                      # 本文なし
            {"id": "r", "status": "retracted", "effective": unknown, "text": {"status": "complete"}},
            {"id": "c", "status": "active", "effective": unknown, "text": {"status": "complete"},
             "applicability": {"state": "conditions", "conditions": [{"text": "条件"}]}},
        ]}
        plan = h.select(hist)
        self.assertEqual([r["id"] for r in plan.listed], ["a"])
        self.assertEqual([r["id"] for r in plan.undated], ["u", "p"])
        self.assertEqual({r["id"] for r, _ in plan.unlisted}, {"u", "p", "n", "r", "c"})

    def test_cycle_on_same_day_is_an_error(self):
        hist = {"revisions": [rev("a", "2000-01-01", "b"), rev("b", "2000-01-01", "a")]}
        with self.assertRaises(ValueError):
            h.select(hist)

    def test_derived_date_is_confirmed(self):
        eff = {"state": "derived", "value": "2019-05-01",
               "base": {"state": "date", "precision": "day", "value": "2017-12-13"}}
        self.assertTrue(h.is_confirmed_date(eff))
        self.assertFalse(h.is_confirmed_date({"state": "date", "precision": "month", "value": "2019-05"}))


class Current(unittest.TestCase):
    def setUp(self):
        self.plan = h.select({"revisions": [
            rev("a", "1990-01-01"), rev("b", "2000-01-01", "a"), rev("c", "2099-01-01", "b"),
        ]})

    def test_latest_in_force(self):
        self.assertEqual(h.current(self.plan, dt.date(2026, 12, 6))["id"], "b")

    def test_on_effective_day(self):
        self.assertEqual(h.current(self.plan, dt.date(2000, 1, 1))["id"], "b")

    def test_before_enactment(self):
        self.assertIsNone(h.current(self.plan, dt.date(1989, 12, 31)))


if __name__ == "__main__":
    unittest.main()
