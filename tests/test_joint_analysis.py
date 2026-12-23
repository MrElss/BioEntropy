import math
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import numpy as np
import openpyxl
from joint_inputs import Audit, load_inputs, InvalidPair, match_values, WEEKS, parse_precision
from joint_statistics import perm_entropy, baseline, calculate
from comparison_statistics import entropy_labelings
from joint_analysis import run_joint


class JointInputs(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for role in ["entropy", "distance"]:
            folder = self.root / role
            folder.mkdir()
            for week in (*WEEKS, "Normal"):
                normal = week == "Normal"
                wb = openpyxl.Workbook()
                sheet = wb.active
                names = ["健康人ID"] if normal else ["Group", "USUBJID"]
                body = []
                for i in range(12):
                    left = (
                        [f"R{i}"] if normal else ["HTD1801" if i % 2 else "Placebo", f"PCT105-{i}"]
                    )
                    a = i + 1.0
                    b = i % 4 + 0.41
                    body.append(left + ([a, b] if role == "entropy" else [math.log2(b), a]))
                sheet.append(
                    names
                    + (
                        ["BMI (kg/m2)", "WHTR"]
                        if role == "entropy"
                        else ["log2_WHTR", "BMI (kg/m2)"]
                    )
                )
                for row in body if role == "entropy" else reversed(body):
                    sheet.append(row)
                wb.save(folder / ("Normal.xlsx" if normal else f"105-{week}W.xlsx"))
        self.opts = {"studies": {"105": {s: str(self.root / s) for s in ["entropy", "distance"]}}}

    def change(self, cell, value, side="distance", file="105-6W.xlsx"):
        path = self.root / side / file
        wb = openpyxl.load_workbook(path)
        wb.active[cell].value = value
        wb.save(path)
        wb.close()

    def test_reordered_rows_columns_and_normals(self):
        a = Audit()
        c = load_inputs(self.opts, a, lambda s: None)["105"]
        self.assertEqual(a.failed, 0)
        self.assertEqual(c.keep.sum(), 108)
        np.testing.assert_allclose(c.x[:, :, 0], c.y[:, :, 0])
        np.testing.assert_allclose(np.log2(c.rx[:, 1]), c.ry[:, 1])
        self.assertLess(c.ry[0, 1], 0)

    def test_unmatched_value_stops_and_writes_locations(self):
        self.change("C2", 0.22)
        with self.assertRaises(InvalidPair):
            run_joint(self.opts, self.root / "out", lambda s: None, 0)
        self.assertFalse((self.root / "out/结果表.xlsx").exists())
        wb = openpyxl.load_workbook(self.root / "out/输入核查.xlsx", read_only=True)
        data = list(wb.active.values)
        self.assertIn("Sheet!C2", data[1])
        self.assertIn("Sheet!D13", data[1])
        wb.close()

    def test_rounding_must_be_declared(self):
        self.change("C2", round(math.log2(3.41), 3))
        with self.assertRaises(InvalidPair):
            load_inputs(self.opts, Audit())
        self.opts["precision"] = "WHTR=3"
        a = Audit()
        c = load_inputs(self.opts, a)["105"]
        self.assertEqual(a.rounded, 1)
        self.assertEqual(c.y[-1, 1, 1], round(math.log2(3.41), 3))

    def test_unequal_and_equal_missingness(self):
        self.change("D2", None)
        with self.assertRaises(InvalidPair):
            load_inputs(self.opts, Audit())
        self.change("C13", None, "entropy")
        c = load_inputs(self.opts, Audit())["105"]
        self.assertEqual(c.keep.sum(), 107)
        self.assertFalse(c.keep[-1, 1])

    def test_reference_mismatch(self):
        self.change("B2", 0.8, file="Normal.xlsx")
        with self.assertRaises(InvalidPair):
            load_inputs(self.opts, Audit())

    def test_duplicate_id(self):
        self.change("B2", "PCT105-10")
        with self.assertRaises(InvalidPair):
            load_inputs(self.opts, Audit())

    def test_audit_summary(self):
        folder = self.root / "pass"
        run_joint({**self.opts, "check_only": True}, folder, lambda s: None)
        wb = openpyxl.load_workbook(folder / "输入核查.xlsx", read_only=True)
        row = list(wb["核查概览"].values)[1]
        self.assertEqual(row[1:5], ("通过", 120, 120, 0))
        wb.close()
        self.assertFalse((folder / "结果表.xlsx").exists())

    def test_missing_formula_cache(self):
        self.change("C2", "=LOG(3.41,2)")
        a = Audit()
        with self.assertRaises(InvalidPair):
            load_inputs(self.opts, a)
        self.assertIn("Sheet!C2", a.issues[0]["Issue"])

    def test_only_one_patient_record_missing(self):
        path = self.root / "distance/105-18W.xlsx"
        wb = openpyxl.load_workbook(path)
        wb.active.delete_rows(3)
        wb.save(path)
        wb.close()
        a = Audit()
        with self.assertRaises(InvalidPair):
            load_inputs(self.opts, a)
        self.assertEqual(a.issues[0]["Issue"], "Record missing")
        self.assertEqual(a.issues[0]["Week"], 18)
        self.assertEqual(a.issues[0]["EntropyRow"], 12)

    def test_wrong_units(self):
        self.change("D1", "BMI (lb/ft2)")
        a = Audit()
        with self.assertRaises(InvalidPair):
            load_inputs(self.opts, a)
        self.assertIn("Unit mismatch", a.issues[0]["Issue"])
        self.assertEqual(a.issues[0]["DistanceCell"], "Sheet!D1")

    def test_ambiguous_log(self):
        self.change("C1", "log_WHTR")
        with self.assertRaises(InvalidPair):
            load_inputs(self.opts, Audit())
        self.opts["base"] = "log2"
        self.assertEqual(load_inputs(self.opts, Audit())["105"].keep.sum(), 108)

    def test_change_group(self):
        self.change("A2", "Placebo")
        with self.assertRaises(InvalidPair):
            load_inputs(self.opts, Audit())

    def test_full_visit_missing(self):
        (self.root / "distance/105-12W.xlsx").unlink()
        with self.assertRaises(InvalidPair):
            load_inputs(self.opts, Audit())

    def test_scale_mismatch(self):
        self.change("C1", "ln_WHTR")
        with self.assertRaises(InvalidPair):
            load_inputs(self.opts, Audit())

    def test_shared_input(self):
        self.opts["studies"]["105"]["distance"] = self.opts["studies"]["105"]["entropy"]
        cases = load_inputs(self.opts, Audit())
        s = baseline(cases)
        g, pt, stats, norm = calculate(cases, s, 0, lambda s: None)
        self.assertTrue(stats.P.isna().all())
        self.assertEqual(len(pt), 108)
        self.assertAlmostEqual(g.iloc[0].NMD, pt.iloc[:6].NMD.mean())
        self.assertEqual(len(norm), 1)


class NumericalChecks(unittest.TestCase):
    def test_labels(self):
        rng = np.random.default_rng(71)
        x = rng.normal(size=(25, 5))
        a = np.stack([rng.permutation(np.arange(25) < 12) for i in range(17)], axis=1).astype(float)
        ref = entropy_labelings(x, 0.54, a, 7)["Entropy_Shannon"]
        np.testing.assert_allclose(perm_entropy(x, 0.54, a, 7), ref[:, 0] - ref[:, 1], atol=1e-11)

    def test_scaling(self):
        for tag, func in [("ln", math.log), ("log2", math.log2), ("log10", math.log10)]:
            self.assertEqual(match_values(4.0, func(4.0), "raw", tag)[0], "OK")
            self.assertEqual(match_values(func(0.2), 0.2, tag, "raw")[0], "OK")
            self.assertNotEqual(match_values(0, 0, "raw", tag)[0], "OK")
        self.assertEqual(parse_precision("BMI=2;WHTR=5"), {"BMI": 2, "WHTR": 5})
