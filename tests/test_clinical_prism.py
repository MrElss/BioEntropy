import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
from openpyxl import load_workbook

from clinical_prism import export
from joint_statistics import EXTRA, PRIMARY


class ClinicalPrism(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name)
        self.name = "Study A"
        self.case = SimpleNamespace(
            mode="A", arms=["Tx", "Tx2", "Control"], weeks=["Start", "Later", "End"]
        )
        groups, measures, points = [], [], []
        for i, week in enumerate(self.case.weeks):
            for j, group in enumerate(self.case.arms):
                base = {"Study": self.name, "Week": week, "Group": group}
                trials = ["B"] if (i, j) == (1, 0) else ["A", "B"]
                groups.append(dict(**base, N=len(trials), NMDChangeP=0.045 if i else None))
                for k, name in enumerate((*PRIMARY, *EXTRA)):
                    val = 1000 * k + 100 * i + 10 * j
                    measures.append(
                        dict(**base, Metric=name, Value=val, Display=val + 1, Change=val - 1)
                    )
                for trial in trials:
                    p = dict(**base, Trial=trial, USUBJID="same ID")
                    for k, name in enumerate(PRIMARY):
                        n = 1000 * k + 100 * i + 10 * j + int(trial == "B")
                        p.update(
                            {name + "Score": n, name + "Display": n + 10, name + "Change": n - 10}
                        )
                    points.append(p)
        self.tables = [pd.DataFrame(rows) for rows in (groups, points, measures)]

    def open(self, lang):
        old = [frame.copy(deep=True) for frame in self.tables]
        path = export(self.dest, {self.name: self.case}, self.tables, lang)
        for a, b in zip(old, self.tables):
            pd.testing.assert_frame_equal(a, b, check_exact=True)
        wb = load_workbook(path)
        self.addCleanup(wb.close)
        return wb

    def test_arms_visits_gaps_and_source_trials(self):
        book = self.open("zh")
        g = list(book["组结果"].values)[1:]
        self.assertEqual(
            [(r[2], r[1]) for r in g], [(a, w) for a in self.case.arms for w in self.case.weeks]
        )
        self.assertEqual([r[4] for r in g[:3]], [None, 0.045, 0.045])
        self.assertEqual(list(book["XY Study A"].values)[2], ("Start", 1, 11, 21))
        dots = book["散点 Study A"]
        self.assertEqual(list(dots.values)[2], (10, None, 210, 20, 120, 220, 30, 130, 230))
        self.assertEqual(list(dots.values)[3][:3], (11, 111, 211))
        self.assertEqual(book["绘图索引"]["E4"].hyperlink.location, "'散点 Study A'!A3:I4")
        self.assertNotIn("same ID", str(list(book["患者散点"].values)))
        self.assertIsNone(book["绘图索引"]["E7"].value)
        self.assertIsNone(book["绘图索引"]["E8"].value)

    def test_english_mode_b(self):
        self.case.mode = "B"
        wb = self.open("en")
        self.assertEqual(wb["Plot guide"]["C4"].hyperlink.location, "'XY Study A'!A3:D5")
        self.assertEqual(wb["XY Study A"]["B3"].value, -1)
        self.assertEqual(wb["XY Study A"]["B9"].value, 0)
        self.assertEqual(wb["Points Study A"]["A3"].value, -10)
        self.assertEqual(wb["Points Study A"]["A8"].value, 0)

    def test_duplicate_record_stops_before_export(self):
        self.tables[1] = pd.concat([self.tables[1], self.tables[1].iloc[:1]])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            export(self.dest, {self.name: self.case}, self.tables, "en")
        self.assertFalse(list(self.dest.iterdir()))
