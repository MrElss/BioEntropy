import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from analysis_engine import clinical, profiles
from clinical_inputs import InputBundle, InputSelectionError
from clinical_patient_ids import family, load_patient_data
from energy_analysis import clinical_energy
from localization import presentation, translate
from reference_data import clinical_nmd


class ClinicalPanelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.profile = profiles()["106"]
        self.weeks = [0, 6, 24]
        self.files = []
        rng = np.random.default_rng(715)
        for week in self.weeks:
            frame = pd.DataFrame(rng.uniform(1, 5, (10, 12)), columns=self.profile["features"])
            frame.insert(0, "USUBJID", [f"PCT106-S{i:03}" for i in range(10)])
            frame.insert(0, "Sample ID", range(1, 11))
            frame.insert(0, "Group", ["HTD1801"] * 5 + ["安慰剂"] * 5)
            path = self.root / f"106-{week}W.xlsx"
            frame.to_excel(path, index=False)
            self.files.append(path)
        self.normal = self.root / "Normal.xlsx"
        pd.DataFrame(rng.uniform(1, 3, (12, 7)), columns=self.profile["normal_features"]).to_excel(
            self.normal, index=False
        )
        self.bundle = InputBundle("106", self.root, self.normal, visit_files=tuple(self.files))
        self.options = {"weeks": self.weeks}

    def tearDown(self):
        self.tmp.cleanup()

    def remove(self, markers, paths=None):
        for path in paths or self.files:
            frame = pd.read_excel(path)
            frame.drop(columns=[name for name in frame if family(name) in markers]).to_excel(
                path, index=False
            )

    def load(self):
        return load_patient_data("106", self.profile, self.bundle, self.options)

    def test_uniform_deletion_selects_matching_reference_columns(self):
        self.remove({"总胆固醇", "空腹血浆血糖", "血糖", "非高密度脂蛋白胆固醇"})
        data = self.load()
        self.assertEqual(len(data["entropy_config"]["features"]), 6)
        self.assertEqual(len(data["nmd_indices"]), 5)
        self.assertEqual(data["entropy_config"]["bandwidth"], 0.546123009231248)
        normal = pd.read_excel(self.normal)[data["profile"]["normal_features"]].to_numpy()
        expected, _ = clinical_nmd(data["Y"], data["nmd_indices"], normal, "test")
        np.testing.assert_array_equal(data["NMD"], expected)

    def test_renamed_visit_headers_preserve_values_and_distances(self):
        before = self.load()
        for path in self.files:
            frame = pd.read_excel(path)
            frame.columns = [
                name.split("-106-")[0].replace("空腹血浆血糖", "空腹血糖") for name in frame.columns
            ]
            frame.to_excel(path, index=False)
        after = self.load()
        for key in ("Y", "NMD", "technical", "ids"):
            np.testing.assert_array_equal(before[key], after[key])

    def test_log_labelled_study_requires_matching_reference(self):
        for path in self.files:
            frame = pd.read_excel(path)
            name = next(name for name in frame if family(name) == "甘油三酯")
            frame.rename(columns={name: "ln_甘油三酯 (mmol/L)"}).to_excel(path, index=False)
        with self.assertRaisesRegex(InputSelectionError, "同一尺度的参照数据"):
            self.load()

    def test_one_visit_missing_column_reports_file_and_marker(self):
        self.remove({"总胆固醇"}, [self.files[1]])
        with self.assertRaises(InputSelectionError) as caught:
            self.load()
        self.assertIn("106-6W.xlsx", str(caught.exception))
        self.assertIn("总胆固醇", str(caught.exception))
        self.assertIn("各访视指标列不一致", str(caught.exception))

    def log_tg(self, prefix="ln_"):
        for path in [*self.files, self.normal]:
            frame = pd.read_excel(path)
            col = next(name for name in frame if family(name) == "甘油三酯")
            values = np.linspace(0.1, 0.9, len(frame))
            frame[col] = np.log(values)
            frame.rename(columns={col: prefix + col}).to_excel(path, index=False)

    def test_log_values_remain_exact_and_negative_normal_records_are_retained(self):
        from sklearn.covariance import LedoitWolf

        before = self.load()
        self.log_tg()
        data = self.load()
        j = next(j for j, name in enumerate(data["features"]) if family(name) == "甘油三酯")
        supplied = pd.read_excel(self.files[0])["ln_" + data["features"][j]].to_numpy()
        np.testing.assert_array_equal(data["Y"][:, 0, j], supplied)
        self.assertFalse(data["technical"][:, :, j].any())
        self.assertEqual(data["normal"]["n"], 12)
        self.assertEqual(data["entropy_config"], before["entropy_config"])
        normal = pd.read_excel(self.normal)
        reference = np.column_stack(
            [normal[f if f in normal else "ln_" + f] for f in data["profile"]["normal_features"]]
        )
        center, sd = reference.mean(0), reference.std(0, ddof=1)
        fit = LedoitWolf().fit((reference - center) / sd)
        z = (data["Y"][:, :, data["nmd_indices"]] - center) / sd
        expected = np.sqrt(np.einsum("...i,ij,...j->...", z, fit.precision_, z))
        np.testing.assert_allclose(data["NMD"], expected, rtol=1e-12, equal_nan=True)

    def test_log_visit_mismatch_reports_file_and_marker(self):
        self.log_tg()
        frame = pd.read_excel(self.files[1])
        frame.columns = [name.removeprefix("ln_") for name in frame]
        frame.to_excel(self.files[1], index=False)
        with self.assertRaisesRegex(InputSelectionError, "106-6W.xlsx.*甘油三酯"):
            self.load()

    def test_raw_and_logged_duplicate_columns_are_rejected(self):
        frame = pd.read_excel(self.files[0])
        name = next(c for c in frame if family(c) == "甘油三酯")
        frame["ln_" + name] = np.log(frame[name])
        frame.to_excel(self.files[0], index=False)
        with self.assertRaisesRegex(InputSelectionError, "多个候选列"):
            self.load()

    def test_log_shared_cohort_and_scores_use_input_values(self):
        self.log_tg()
        data = self.load()
        cfg = data["entropy_config"]
        with patch("analysis_engine.estimate", return_value={"Entropy_Shannon": 1.0}):
            sh = clinical(
                self.bundle,
                self.root / "log_sh",
                lambda _: None,
                {**self.options, "_method": "Shannon"},
            )
        en = clinical_energy(self.bundle, self.root / "log_en", lambda _: None, self.options)
        left, right = pd.DataFrame(sh["observations"]), pd.DataFrame(en["observations"])
        for name in ["USUBJID", "Week", "NMD", "Included_common", "Included_entropy"]:
            pd.testing.assert_series_equal(left[name], right[name])
        indices = [
            next(j for j, f in enumerate(data["features"]) if family(f) == name)
            for name in cfg["features"]
        ]
        expected = ((data["Y"][:, :, indices] - cfg["center"]) / cfg["scale"])[data["present"]]
        np.testing.assert_array_equal(sh["_z"], expected)

    def test_baseline_missing_column_reports_later_additions(self):
        self.remove({"总胆固醇"}, [self.files[0]])
        with self.assertRaisesRegex(InputSelectionError, "多出：总胆固醇"):
            self.load()

    def test_auxiliary_columns_can_be_removed(self):
        self.remove({"超敏C反应蛋白", "非高密度脂蛋白胆固醇"})
        data = self.load()
        self.assertEqual(data["non_hdl"]["observed_triplets"], 0)
        self.assertEqual(len(data["entropy_config"]["features"]), 9)
        self.assertTrue(np.isfinite(data["NMD"][:, 0]).all())

    def test_unit_validation_is_retained(self):
        for path in self.files:
            frame = pd.read_excel(path)
            frame.columns = [name.replace("mg/L", "mg/dL") for name in frame.columns]
            frame.to_excel(path, index=False)
        with self.assertRaisesRegex(InputSelectionError, "mg/L"):
            self.load()

    def test_mislabelled_retained_marker_is_rejected(self):
        for path in self.files:
            frame = pd.read_excel(path)
            frame.rename(columns={self.profile["features"][0]: "γ-谷氨酰转肽酶 (mg/L)"}).to_excel(
                path, index=False
            )
        with self.assertRaisesRegex(InputSelectionError, "单位需为U/L"):
            self.load()

    def test_duplicate_marker_is_rejected(self):
        frame = pd.read_excel(self.files[0])
        frame["总胆固醇 (mmol/L)-other"] = 2.0
        frame.to_excel(self.files[0], index=False)
        with self.assertRaisesRegex(InputSelectionError, "多个候选列"):
            self.load()

    def test_partial_record_remains_missing_and_shared_between_methods(self):
        self.remove({"总胆固醇", "空腹血浆血糖", "血糖", "非高密度脂蛋白胆固醇"})
        frame = pd.read_excel(self.files[1])
        frame.loc[0, self.profile["features"][0]] = np.nan
        frame.to_excel(self.files[1], index=False)
        inputs = {path: path.read_bytes() for path in self.files}
        with patch("analysis_engine.estimate", return_value={"Entropy_Shannon": 1.0}):
            sh = clinical(
                self.bundle,
                self.root / "sh",
                lambda _: None,
                {**self.options, "_method": "Shannon"},
            )
        en = clinical_energy(self.bundle, self.root / "en", lambda _: None, self.options)
        left, right = pd.DataFrame(sh["observations"]), pd.DataFrame(en["observations"])
        for name in ["USUBJID", "Week", "NMD", "Included_common", "Included_entropy"]:
            pd.testing.assert_series_equal(left[name], right[name])
        self.assertEqual([row["N_entropy"] for row in sh["summary"]], [5, 4, 5, 5, 5, 5])
        self.assertFalse(left.iloc[1].Included_common)
        self.assertEqual(inputs, {path: path.read_bytes() for path in self.files})

    def test_one_marker_supported(self):
        self.remove({family(name) for name in self.profile["features"]} - {"低密度脂蛋白胆固醇"})
        data = self.load()
        self.assertEqual(len(data["entropy_config"]["features"]), 1)
        self.assertTrue(np.isfinite(data["NMD"][:, 0]).all())

    def test_entropy_can_continue_when_nmd_panel_is_empty(self):
        self.remove({family(name) for name in self.profile["features"]} - {"丙氨酸氨基转移酶"})
        data = self.load()
        self.assertTrue(np.isnan(data["NMD"]).all())
        result = clinical(
            self.bundle, self.root / "renyi", lambda _: None, {**self.options, "_method": "Renyi2"}
        )
        self.assertTrue(all(np.isfinite(row["Entropy_Renyi2"]) for row in result["summary"]))
        with self.assertRaisesRegex(InputSelectionError, "没有能量距离"):
            clinical_energy(self.bundle, self.root / "energy", lambda _: None, self.options)

    def test_empty_entropy_panel_has_clear_error(self):
        self.remove({family(name) for name in self.profile["features"]} - {"超敏C反应蛋白"})
        with self.assertRaisesRegex(InputSelectionError, "没有可用熵指标"):
            self.load()

    def test_new_messages_have_english_translations(self):
        with presentation("en"):
            self.assertEqual(translate("指标选择"), "Marker selection")
            translated = translate(
                "各访视指标列不一致（以106-0W.xlsx为准）。请统一保留的指标列后计算："
            )
            self.assertIn("Marker columns differ", translated)
            self.assertNotIn("请", translated)


if __name__ == "__main__":
    unittest.main()
