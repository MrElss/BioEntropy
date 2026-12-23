import tempfile
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from gvalue_recompute import compute_maha_model, canonical_group, hedges_g
from experiment_config import discover
from shannon_cross_dialog import default_comparisons
from shannon_cross_model import prepare
from animal_cohort import cohort_counts


class CommonCohortTests(unittest.TestCase):
    def test_g_and_shannon_use_identical_ids_distances_and_effect_inputs(self):
        rng = np.random.default_rng(42)
        with tempfile.TemporaryDirectory() as temp:
            paths = []
            for model in ["DB", "KK"]:
                rows = []
                for group, shift in [
                    ("Normal Control", 0),
                    ("Model Control", 3),
                    ("HTD1801-M", 1),
                    ("PM", 2),
                ]:
                    for i in range(6):
                        rows.append(
                            {
                                "Group": group,
                                "Sample ID": f"A{i}",
                                "ALT": rng.normal() + 10 + shift,
                                "TG": rng.normal() + 10 + shift,
                            }
                        )
                    if group != "Normal Control":
                        rows[-1]["TG"] = np.nan
                path = Path(temp) / (model + ".xlsx")
                pd.DataFrame(rows).to_excel(path, index=False)
                paths.append(str(path))
            selected, _ = prepare(default_comparisons(discover(paths)))
            for e, d, nmd, raw, keep, h, mask, x, label in selected:
                warnings = []
                result = compute_maha_model(e.name, e.files[0], warnings)
                self.assertIsNotNone(result, warnings)
                ledger = pd.DataFrame(result.individual_rows)
                np.testing.assert_array_equal(ledger.Included_common, keep)
                np.testing.assert_allclose(ledger.NMD, nmd, rtol=1e-12, atol=1e-12, equal_nan=True)
                np.testing.assert_allclose(ledger.NMD_before_selection, raw, rtol=1e-12, atol=1e-12)
                self.assertEqual(
                    ledger.loc[~keep, "Selection_reason"].unique().tolist(),
                    ["Incomplete entropy panel"],
                )
                for group in d["groups"].unique():
                    ids = set(d["ids"][keep & d["groups"].eq(group)])
                    self.assertEqual(
                        ids,
                        set(
                            ledger.loc[
                                ledger.Included_common & ledger.Group.eq(canonical_group(group)),
                                "Sample_ID",
                            ]
                        ),
                    )
                expected = hedges_g(
                    nmd[d["groups"].eq("PM") & keep],
                    nmd[d["groups"].eq("HTD1801-M") & keep],
                    "PM",
                    "HTD1801-M",
                )
                self.assertAlmostEqual(expected.g, result.htd_vs_pm["HTD1801-M"].g, places=12)
                counts = cohort_counts(ledger)
                self.assertEqual(counts.N_input.sum(), 24)
                self.assertEqual(counts.N_included.sum(), 21)
                self.assertEqual(counts.N_excluded.sum(), 3)

    def test_small_group_is_excluded_from_both(self):
        from animal_inputs import read_animal
        from animal_cohort import select_common

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "DB.xlsx"
            pd.DataFrame(
                {
                    "Group": ["Normal Control"] * 4 + ["PM"] * 2,
                    "Sample ID": [1, 2, 3, 4, 5, 6],
                    "A": [1, 3, 2, 4, 5, 6],
                    "B": [2, 4, 3, 1, 7, np.nan],
                }
            ).to_excel(path, index=False)
            d = read_animal(path)
            _, _, keep, _, _ = select_common(d)
            self.assertEqual(keep.tolist(), [True] * 4 + [False] * 2)
            r = compute_maha_model("DB", str(path), [])
            self.assertNotIn("PM", r.group_stats)
            self.assertEqual(
                r.individual_rows[4]["Selection_reason"], "Fewer than two common records in group"
            )


if __name__ == "__main__":
    unittest.main()
