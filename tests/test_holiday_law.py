"""祝日法の正本で確かめる試験。

正本のcheckoutが`LOJ_HOLIDAY_REPO`（既定は`../19480720-law-178`）になければ飛ばす。
"""

from __future__ import annotations

import datetime as dt
import os
import unittest

import packages as pk
import yaml

from loj_site import changes as c
from loj_site import document as d
from loj_site import history as h

REPO = os.environ.get("LOJ_HOLIDAY_REPO",
                      os.path.join(os.path.dirname(__file__), "..", "..", "19480720-law-178"))


@pk.needs_validator
@unittest.skipUnless(os.path.isfile(os.path.join(REPO, "history.yaml")), "祝日法の正本のcheckoutがない")
class HolidayLaw(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(REPO, "history.yaml"), encoding="utf-8") as f:
            cls.history = yaml.safe_load(f)
        cls.plan = h.select(cls.history)

    def read(self, rid: str) -> d.Document:
        return d.read_version(os.path.join(REPO, "versions", rid))[1][0]

    def test_twelve_revisions_in_order(self):
        ids = [r["id"] for r in self.plan.listed]
        self.assertEqual(len(ids), 12)
        self.assertEqual((ids[0], ids[-1]), ("ry273we4", "1n7ncr7s"))
        self.assertEqual(self.plan.unlisted, [])

    def test_current_revision(self):
        self.assertEqual(h.current(self.plan, dt.date(2026, 12, 6))["id"], "1n7ncr7s")
        self.assertEqual(h.current(self.plan, dt.date(2019, 5, 1))["id"], "9m198xvh")

    def test_headlines(self):
        made = []
        for r in self.plan.listed[1:]:
            cs = c.changes(self.read(r["basedOn"]), self.read(r["id"]))
            self.assertTrue(cs, r["id"])
            made.append(c.headline(cs) is not None)
        self.assertEqual(sum(made), 10)        # 11件のうち平成17年（変更4か所）だけ作らない


if __name__ == "__main__":
    unittest.main()
