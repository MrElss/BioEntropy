import unittest

from input_scales import split_header


class InputScaleTests(unittest.TestCase):
    def test_declared_prefixes_and_raw_headers(self):
        for prefix, scale in [
            ("ln_", "ln"),
            ("LOG10_", "log10"),
            ("log2_", "log2"),
            ("log_", "log"),
            ("", "raw"),
        ]:
            self.assertEqual(
                split_header(prefix + "甘油三酯（mmol/L）"), ("甘油三酯(mmol/L)", scale)
            )

    def test_marker_text_is_retained(self):
        self.assertEqual(
            split_header("ln_γ-谷氨酰转肽酶 (U/L)-105-ADEFF"),
            ("γ-谷氨酰转肽酶 (U/L)-105-ADEFF", "ln"),
        )
