import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
from scipy.stats import norm, rankdata
from experiment_config import discover
from shannon_cross_dialog import default_comparisons
from shannon_cross_model import (
    prepare,
    directional_scores,
    permutation_probability,
    joint_results,
    run_cross_model,
    Settings,
)
from entropy_resampling import weighted_entropy
from entropy_methods import shannon_animal


class ShannonCrossTests(unittest.TestCase):
    def test_ties_and_plus_one(self):
        self.assertEqual(permutation_probability([2, 0, 1, 2])[0], 0.5)
        self.assertEqual(permutation_probability(np.zeros(100))[0], 1)
        np.testing.assert_array_equal(directional_scores(np.zeros(100)), np.zeros(100))

    def test_reversing_both_arms_preserves_two_sided_probability(self):
        rng = np.random.default_rng(8)
        d = rng.normal(size=(3, 100))
        z = np.array([directional_scores(a) for a in d])
        reverse = np.array([directional_scores(-a) for a in d])
        np.testing.assert_allclose(z, -reverse, atol=1e-14)
        first = joint_results(["A", "B", "C"], z)
        second = joint_results(["A", "B", "C"], reverse)
        np.testing.assert_array_equal(first.P_joint_two_sided, second.P_joint_two_sided)
        np.testing.assert_array_equal(first.K, [3, 2, 2, 2])
        self.assertEqual(first.Models.iloc[1], "B; C")
        expected = permutation_probability((z[1] + z[2]) / np.sqrt(2))[0]
        self.assertEqual(first.P_joint_two_sided.iloc[1], expected)

    def test_weighted_kde_matches_expanded_resample(self):
        x = np.array([[0.0, 1.0], [1.0, 2.0], [3.0, -0.5]])
        weights = np.array([[2 / 3, 0, 1 / 3]])
        actual, _ = weighted_entropy(x, 0.7, weights, power=10, reps=4)
        expected, _ = shannon_animal(x[[0, 0, 2]], 0.7, power=10, reps=4)
        self.assertAlmostEqual(actual[0], expected, places=12)

    def workbooks(self, folder):
        rng = np.random.default_rng(12)
        paths = []
        for model in ["DB", "KK", "Hamster"]:
            rows = []
            for group in ["Normal Control", "Model Control", "HTD1801-M", "PM"]:
                for i in range(5):
                    row = dict(
                        Group=group,
                        Sample_ID=str(i + 1),
                        A=float(rng.uniform(1, 3)),
                        B=float(rng.uniform(2, 5)),
                    )
                    if group == "PM" and i == 4:
                        row["B"] = np.nan
                    rows.append(row)
            path = folder / (model + ".xlsx")
            pd.DataFrame(rows).to_excel(path, index=False)
            paths.append(str(path))
        return default_comparisons(discover(paths))

    def test_complete_records_and_duplicate_detection(self):
        with tempfile.TemporaryDirectory() as td:
            es = self.workbooks(Path(td))
            prepared, _ = prepare(es)
            for e, d, nmd, raw, keep, h, mask, x, label in prepared:
                self.assertEqual(label.sum(), 4)
                self.assertEqual((~label).sum(), 5)
                self.assertEqual(keep.sum(), 19)
                self.assertFalse(keep[-1])
                self.assertTrue(np.isfinite(raw[-1]))
            with self.assertRaises(ValueError):
                prepare(es + [copy.deepcopy(es[0])])
            es[0].treatment = es[0].reference
            with self.assertRaises(ValueError):
                prepare(es)

    def test_end_to_end_numeric_exports_and_both_languages(self):
        from shannon_cross_outputs import export_results
        from openpyxl import load_workbook

        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            es = self.workbooks(folder)
            config = Settings(
                permutations=39,
                bootstrap=40,
                permutation_power=5,
                bootstrap_power=5,
                bootstrap_reps=2,
            )
            output = run_cross_model(es, folder / "result", lambda _: None, settings=config)
            book = load_workbook(output / "Shannon_cross_model.xlsx", read_only=True)
            self.assertIn("各模型熵差", book.sheetnames)
            self.assertEqual(book["各模型熵差"].max_row, 4)
            book.close()
            frames = pd.read_excel(output / "Shannon_cross_model.xlsx", sheet_name=None)
            m = frames["各模型熵差"]
            np.testing.assert_allclose(m.DeltaH, m.H_comparator - m.H_treatment, atol=1e-12)
            self.assertTrue((m.P_Holm >= m.P_raw).all())
            ledger = frames["个体纳入清单"]
            self.assertEqual(int(ledger.Included_comparison.sum()), 27)
            self.assertEqual(len(frames["重抽样熵差"]), 120)
            for e in es:
                from analysis_engine import animal

                main = animal(
                    e.files[0],
                    folder / "main",
                    lambda _: None,
                    {**e.record(), "_method": "Shannon"},
                )
                observed = m.loc[m.Model.eq(e.name)].iloc[0]
                for group, column in [(e.comparator, "H_comparator"), (e.treatment, "H_treatment")]:
                    summary = next(r for r in main["summary"] if r["Group"] == group)
                    self.assertAlmostEqual(summary["Entropy_Shannon"], observed[column], places=12)
                original = pd.DataFrame(main["observations"])
                recorded = ledger.loc[ledger.Model.eq(e.name)].reset_index(drop=True)
                np.testing.assert_array_equal(original.Included_common, recorded.Included_common)
                np.testing.assert_allclose(original.NMD, recorded.NMD, equal_nan=True, atol=1e-12)
            en = folder / "english"
            en.mkdir()
            export_results(
                en,
                m,
                frames["总体与删除模型检验"],
                ledger,
                frames["指标及尺度"],
                frames["数值积分核查"],
                frames["重抽样熵差"],
                config,
                True,
            )
            self.assertTrue((en / "Shannon_cross_model.pdf").is_file())
            with pd.ExcelFile(en / "Shannon_cross_model.xlsx") as book:
                self.assertIn("Model contrasts", book.sheet_names)
            with self.assertRaises(ValueError):
                run_cross_model(es, output, lambda _: None, settings=config)

    def test_cli_routes_to_cross_model(self):
        import BioEntropy

        with patch("shannon_cross_model.run_cross_model", return_value="ok") as run:
            with tempfile.TemporaryDirectory() as td:
                es = self.workbooks(Path(td))
                self.assertEqual(BioEntropy.execute("shannon_cross", es, td), "ok")
                self.assertEqual(run.call_args.args[0][0].comparator, "PM")


if __name__ == "__main__":
    unittest.main()
