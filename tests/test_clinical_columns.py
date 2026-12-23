import unittest

from clinical_columns import marker_name, match_columns
from clinical_inputs import InputSelectionError


class ClinicalColumnTests(unittest.TestCase):
    def test_suffix_and_parentheses_do_not_change_matching(self):
        expected = ["甘油三酯 (mmol/L)-105-ADEFF", "丙氨酸氨基转移酶 (U/L)-105-ADEFF"]
        actual = ["丙氨酸氨基转移酶（ U / L ）", "甘油三酯 (mmol/L)"]
        self.assertEqual(
            match_columns(actual, expected, "105-6W.xlsx"), {expected[0]: 1, expected[1]: 0}
        )

    def test_fasting_glucose_remains_distinct_from_general_glucose(self):
        self.assertEqual(marker_name("空腹血糖 (mmol/L)"), "空腹血浆血糖")
        actual = ["血糖 (mmol/L)", "空腹血糖 (mmol/L)"]
        expected = ["空腹血浆血糖 (mmol/L)-105-ADEFF", "血糖 (mmol/L)-105-ADLB"]
        self.assertEqual(
            match_columns(actual, expected, "105-0W.xlsx"), {expected[0]: 1, expected[1]: 0}
        )

    def test_glucose_alias_does_not_fill_missing_general_glucose(self):
        with self.assertRaisesRegex(InputSelectionError, "缺少指标"):
            match_columns(["空腹血糖 (mmol/L)"], ["血糖 (mmol/L)-105-ADLB"], "105-0W.xlsx")

    def test_alias_duplicates_are_rejected(self):
        with self.assertRaisesRegex(InputSelectionError, "多个候选列"):
            match_columns(
                ["空腹血糖 (mmol/L)", "空腹血浆血糖 (mmol/L)"],
                ["空腹血浆血糖 (mmol/L)-105-ADEFF"],
                "105-0W.xlsx",
            )

    def test_wrong_or_missing_units_are_rejected(self):
        for actual in ["甘油三酯 (mg/dL)", "甘油三酯"]:
            with (
                self.subTest(actual=actual),
                self.assertRaisesRegex(InputSelectionError, "单位需为mmol/L"),
            ):
                match_columns([actual], ["甘油三酯 (mmol/L)-105-ADEFF"], "105-0W.xlsx")

    def test_log_prefix_preserves_marker_identity(self):
        self.assertEqual(marker_name("ln_甘油三酯 (mmol/L)"), "甘油三酯")

    def test_legacy_hba1c_is_retained(self):
        legacy = "糖化血红蛋白-105-ADHBA1C"
        self.assertEqual(match_columns([legacy], [legacy], "105-0W.xlsx"), {legacy: 0})
