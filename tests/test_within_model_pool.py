from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import unittest

import numpy as np
import openpyxl

import gvalue_recompute as engine
import within_model_pool as pool


def write_book(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    book = openpyxl.Workbook()
    for row in rows:
        book.active.append(row)
    book.save(path)
    book.close()


class WithinModelPoolTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.reference = self.root / "4）NMD" / "DB鼠.xlsx"
        self.endpoint = self.root / "2）Pooled" / "DB-HbA1c.xlsx"
        write_book(
            self.reference,
            [
                ["Group", "Sample ID", "HbA1c"],
                ["HTD1801", 1, 2],
                ["HTD1801", 2, 3],
                ["HTD1801", 3, 5],
                ["PM", 1, 4],
                ["PM", 2, 7],
                ["PM", 3, 8],
            ],
        )
        write_book(self.endpoint, [["HTD1801", "PM"], [2, 4], [3, 7], [5, 8]])

    def compute(self, files=None):
        files = files or {"HbA1c": self.endpoint}
        items = []
        for marker, path in files.items():
            groups, _ = engine.read_groups(str(path), model="DB", endpoint=marker)
            item, _ = engine.compute_part2_metric("DB", marker, groups)
            self.assertIsNotNone(item)
            items.append(item)
        return pool.calculate(self.root, "DB", items, files, engine)

    def test_single_marker_matches_original_g_and_repeats_exactly(self):
        result, checks, ledger = self.compute()
        other, _, _ = self.compute()
        self.assertEqual(result, other)
        self.assertEqual(result["Status"], "point_only")
        self.assertFalse(result["Ready"])
        self.assertTrue(np.isnan(result["CI_low"]))
        self.assertTrue(result["Valid"] < 19800 or "variance" in result["Failure"])
        self.assertEqual(len(ledger), 6)
        self.assertTrue(all(row["Match"] for row in checks))
        groups, _ = engine.read_groups(str(self.endpoint), model="DB", endpoint="HbA1c")
        original, _ = engine.compute_part2_metric("DB", "HbA1c", groups)
        self.assertEqual(result["Pooled_G"], original.htd_vs_pm.g)

    def test_reference_mismatch_retains_point_and_blocks_interval(self):
        write_book(
            self.reference,
            [
                ["Group", "Sample ID", "HbA1c"],
                ["HTD1801", 1, 99],
                ["HTD1801", 2, 3],
                ["HTD1801", 3, 5],
                ["PM", 1, 4],
                ["PM", 2, 7],
                ["PM", 3, 8],
            ],
        )
        result, _, _ = self.compute()
        self.assertTrue(np.isfinite(result["Pooled_G"]))
        self.assertTrue(np.isnan(result["CI_low"]))
        self.assertIn("values differ", result["Reason"])

    def test_duplicate_id_blocks_interval(self):
        write_book(
            self.reference, [["Group", "Sample ID", "HbA1c"], ["HTD1801", 1, 2], ["HTD1801", 1, 3]]
        )
        result, _, _ = self.compute()
        self.assertIn("Duplicate animal ID", result["Reason"])
        self.assertTrue(np.isnan(result["CI_low"]))

    def test_confirmed_link_preserves_missing_position_and_detects_changes(self):
        marker = "ITT-AUC"
        endpoint = self.root / "2）Pooled" / "DB-ITT-AUC.xlsx"
        write_book(endpoint, [["HTD1801", "PM"], [8, 13], [None, 15], [10, 18]])
        files = {"HbA1c": self.endpoint, marker: endpoint}
        missing, _, _ = self.compute(files)
        self.assertTrue(np.isnan(missing["CI_low"]))
        self.assertIn("Animal IDs unavailable", missing["Reason"])
        link = dict(
            endpoint_file=str(endpoint.relative_to(self.root)),
            reference_file=str(self.reference.relative_to(self.root)),
            endpoint_sha256=hashlib.sha256(endpoint.read_bytes()).hexdigest(),
            reference_sha256=hashlib.sha256(self.reference.read_bytes()).hexdigest(),
            groups=["HTD1801", "PM"],
            mode="group_row_order_preserve_missing",
            confirmation="Confirmed group order; missing positions retained",
        )
        (self.root / "part2_animal_id_links.json").write_text(
            json.dumps(dict(schema=1, links=[link]))
        )
        result, _, ledger = self.compute(files)
        self.assertEqual(result["Status"], "point_only")
        self.assertFalse(result["Ready"])
        self.assertTrue(np.isnan(result["CI_low"]))
        self.assertTrue(result["Valid"] < 19800 or "variance" in result["Failure"])
        second = next(r for r in ledger if r["Group"] == "HTD1801" and r["Animal_ID"] == "2")
        self.assertTrue(np.isnan(second[marker]))
        self.assertEqual(second["HbA1c"], 3)
        self.assertLess(result["Bootstrap_valid"], result["Bootstrap_total"])
        write_book(endpoint, [["HTD1801", "PM"], [8, 13], [9, 15], [10, 18]])
        changed, _, _ = self.compute(files)
        self.assertTrue(np.isnan(changed["CI_low"]))
        self.assertIn("file changed", changed["Reason"])

    def test_missing_selected_marker_prevents_partial_panel_average(self):
        groups, _ = engine.read_groups(str(self.endpoint), model="DB", endpoint="HbA1c")
        item, _ = engine.compute_part2_metric("DB", "HbA1c", groups)
        result, _, _ = pool.calculate(
            self.root, "DB", [item], {"HbA1c": self.endpoint, "ITT-AUC": self.endpoint}, engine
        )
        self.assertTrue(np.isnan(result["Pooled_G"]))
        self.assertTrue(np.isnan(result["CI_low"]))

    def test_marker_covariance_is_preserved_in_the_interval(self):
        marker = "ITT-AUC"
        endpoint = self.root / "2）Pooled" / "DB-ITT-AUC.xlsx"
        write_book(endpoint, [["HTD1801", "PM"], [2, 4], [3, 7], [5, 8]])
        paired = [
            ["Group", "Sample ID", "HbA1c", marker],
            ["HTD1801", 1, 2, 2],
            ["HTD1801", 2, 3, 3],
            ["HTD1801", 3, 5, 5],
            ["PM", 1, 4, 4],
            ["PM", 2, 7, 7],
            ["PM", 3, 8, 8],
        ]
        write_book(self.reference, paired)
        positive, _, _ = self.compute({"HbA1c": self.endpoint, marker: endpoint})
        for start in [1, 4]:
            values = [paired[i][3] for i in range(start, start + 3)][::-1]
            for i, value in zip(range(start, start + 3), values):
                paired[i][3] = value
        write_book(self.reference, paired)
        negative, _, _ = self.compute({"HbA1c": self.endpoint, marker: endpoint})
        self.assertEqual(positive["Pooled_G"], negative["Pooled_G"])
        self.assertNotAlmostEqual(positive["CI_high"], negative["CI_high"])
