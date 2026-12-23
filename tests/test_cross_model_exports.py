import csv
import tempfile
import unittest
from pathlib import Path

import pandas as pd
import gvalue_recompute as g


class CrossModelExportTests(unittest.TestCase):
    def fixture(self, root, kk_model="T2D", kk_values=None, omit_model=False, models=None):
        folder = Path(root) / "3 endpoints" / "血糖"
        folder.mkdir(parents=True)
        for model in models or ["DB", "KK", "地鼠"]:
            cols = {
                "Control": [1, 2, 3, 4, 5],
                kk_model if model == "KK" else "Model": kk_values
                if model == "KK" and kk_values is not None
                else [10, 12, 13, 15, 18],
                "HTD1801-M" if model == "KK" else "HTD1801": [4, 5, 8, 9, 12],
                "PM": [7, 8, 10, 14, 16],
            }
            if model == "KK" and omit_model:
                del cols[kk_model]
            pd.DataFrame(cols).to_excel(folder / (model + "-血糖.xlsx"), index=False)
        return g.run_part3(root, [], [], [], [])[0]

    def exported(self, root, ind):
        path = str(Path(root) / "pooled.csv")
        g.write_part3_pooled_csv(path, [ind])
        with open(path, encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))

    def assert_same_primary(self, root, ind):
        rows = self.exported(root, ind)
        primary = next(r for r in rows if r["Pool"] == "PRIMARY")
        plotted = [r for r in g._part3_rows({"part3": [ind]}) if r["kind"] == "pool_primary"]
        if ind.main_pool is None:
            self.assertEqual(plotted, [])
            self.assertEqual(primary["Random_g"], "")
        else:
            self.assertIs(ind.primary_pool, ind.main_pool)
            self.assertEqual(len(plotted), 1)
            for column, key in [
                ("Random_g", "g"),
                ("Random_CIlow", "lo"),
                ("Random_CIhigh", "hi"),
                ("Random_P", "p"),
            ]:
                self.assertEqual(float(primary[column]), plotted[0][key])
            self.assertEqual(primary["Included_models"], plotted[0]["members"])
            self.assertEqual(int(primary["k_models"]), plotted[0]["k"])
        return rows

    def test_t2d_alias_and_dose_labels(self):
        for name in ["T2D", "t2d", " T2D ", "T2DM", "Model Control"]:
            self.assertEqual(g.canonical_group(name), "Model")
        self.assertEqual(g.canonical_group("HTD1801-M"), "HTD1801-M")
        self.assertEqual(g.canonical_group("MET"), "MET")

    def test_three_models_and_unrounded_export(self):
        with tempfile.TemporaryDirectory() as root:
            ind = self.fixture(root)
            self.assertEqual(ind.main_members, ["DB", "KK-ay", "地鼠"])
            self.assert_same_primary(root, ind)

            self.assertAlmostEqual(ind.main_pool[1].estimate, ind.results[0].htd_vs_pm.g, places=14)
            self.assertNotEqual(ind.main_pool[1].estimate, round(ind.main_pool[1].estimate, 3))

    def test_direction_review_retains_preselected_model(self):
        with tempfile.TemporaryDirectory() as root:
            ind = self.fixture(root, kk_values=[0.1, 0.2, 0.3, 0.4, 0.5])
            self.assertEqual(ind.main_members, ["DB", "KK-ay", "地鼠"])
            self.assert_same_primary(root, ind)
            self.assertFalse(any(r.get("excluded", False) for r in g._part3_rows({"part3": [ind]})))

    def test_exclusion_requires_explicit_decision(self):
        with tempfile.TemporaryDirectory() as root:
            ind = self.fixture(root, omit_model=True)
            self.assertEqual(ind.main_members, ["DB", "KK-ay", "地鼠"])
            self.assert_same_primary(root, ind)
            token = g.gp.settings.set({"include": {"KK-ay": {"Blood glucose": False}}})
            try:
                ind = g.run_part3(root, [], [], [], [])[0]
                self.assertEqual(ind.main_members, ["DB", "地鼠"])
                self.assert_same_primary(root, ind)
            finally:
                g.gp.settings.reset(token)

    def test_single_model_and_no_eligible_model(self):
        with tempfile.TemporaryDirectory() as root:
            ind = self.fixture(root, models=["KK"])
            self.assertIsNone(ind.main_pool)
            self.assertEqual(ind.main_members, ["KK-ay"])
            self.assertEqual(len(g._part3_rows({"part3": [ind]})), 1)
            self.assert_same_primary(root, ind)
        with tempfile.TemporaryDirectory() as root:
            ind = self.fixture(root, models=["KK"], omit_model=True)
            self.assertIsNone(ind.main_pool)
            self.assert_same_primary(root, ind)

    def test_context_endpoint_has_no_primary_estimate(self):
        with tempfile.TemporaryDirectory() as root:
            ind = self.fixture(root)
            ind.needs_manual_review = True
            ind.main_pool = ind.primary_pool = None
            ind.main_members = []
            rows = self.assert_same_primary(root, ind)
            self.assertEqual(rows[0]["Note"], "needs_manual_review")
            self.assertTrue(any("sensitivity" in r["Pool"] for r in rows))

    def test_report_agrees_with_primary_dose(self):
        with tempfile.TemporaryDirectory() as root:
            ind = self.fixture(root)
            report = g.endpoint_pool_report([ind], [], [])
            self.assertIn("L and H pools", report)
            self.assertNotIn("KK=H (primary)", report)


if __name__ == "__main__":
    unittest.main()
