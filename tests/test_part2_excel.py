import tempfile
import unittest
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from localization import presentation
from part2_exports import export_part2_values, FILENAME


class Part2ExcelTests(unittest.TestCase):
    def tables(self):
        return {
            "模型内合并": pd.DataFrame(
                [
                    dict(
                        Model="DB",
                        HTD_arm="HTD1801",
                        Pooled_G=1.82742623343847,
                        CI_low=1.532684978545402,
                        CI_high=2.5784157712846225,
                        K=5,
                        N_HTD=12,
                        N_PM=12,
                        Bootstrap_total=20000,
                        Bootstrap_valid=19860,
                        Invalid_fraction=0.007,
                        Seed=20261112,
                        Panel="GFR; HbA1c; ITT-AUC; KIM-1; UACR",
                        Status="exploratory_bootstrap",
                        Reason="Whole-animal bootstrap",
                    )
                ]
            ),
            "模型内指标": pd.DataFrame(
                [
                    dict(
                        Model="DB",
                        Endpoint="GFR",
                        g=1.533213456789,
                        SE=0.618,
                        CI_low=0.321,
                        CI_high=2.744,
                        N_HTD=6,
                        N_PM=6,
                        HTD_arm="HTD1801",
                        Inference="exploratory endpoint effect",
                        Direction_basis="higher_better (explicit)",
                    )
                ]
            ),
        }

    def test_numeric_precision_and_source_preservation(self):
        tables = self.tables()
        original = {k: v.copy(deep=True) for k, v in tables.items()}
        with tempfile.TemporaryDirectory() as root, presentation("zh"):
            path = export_part2_values(root, tables)
            self.assertEqual(path.name, FILENAME)
            book = load_workbook(path)
            self.assertEqual(book.sheetnames, ["Part2 pooled G", "单指标g", "说明"])
            sheet = book.worksheets[0]
            for cell, field in [("C2", "Pooled_G"), ("D2", "CI_low"), ("E2", "CI_high")]:
                self.assertEqual(sheet[cell].data_type, "n")
                self.assertAlmostEqual(
                    sheet[cell].value, tables["模型内合并"].iloc[0][field], places=14
                )
            self.assertEqual(sheet["J2"].value, 19860)
            self.assertEqual(book.worksheets[1]["G2"].value, 6)
        for key in tables:
            pd.testing.assert_frame_equal(tables[key], original[key], check_exact=True)

    def test_missing_interval_keeps_point_and_reason(self):
        tables = self.tables()
        tables["模型内合并"].loc[0, ["CI_low", "CI_high"]] = float("nan")
        tables["模型内合并"].loc[0, "Reason"] = "Unverified animal linkage"
        with tempfile.TemporaryDirectory() as root, presentation("en"):
            path = export_part2_values(root, tables, True)
            book = load_workbook(path)
            self.assertEqual(book.sheetnames, ["Part2 pooled G", "Marker g", "Notes"])
            sheet = book.worksheets[0]
            self.assertEqual(sheet["D2"].value, "NA")
            self.assertEqual(sheet["E2"].value, "NA")
            self.assertIsInstance(sheet["C2"].value, float)
            self.assertEqual(sheet["O2"].value, "Unverified animal linkage")
            self.assertEqual(sheet["B1"].value, "Treatment (vs PM)")

    def test_empty_part2_and_explicit_na(self):
        with tempfile.TemporaryDirectory() as root, presentation("zh"):
            path = export_part2_values(root, {})
            book = load_workbook(path)
            self.assertEqual(book.worksheets[0].max_row, 1)
            self.assertEqual(book.worksheets[1].max_row, 1)
            tables = self.tables()
            tables["模型内合并"]["Pooled_G"] = "NA"
            path = export_part2_values(root, tables)
            self.assertEqual(load_workbook(path).worksheets[0]["C2"].value, "NA")


if __name__ == "__main__":
    unittest.main()
