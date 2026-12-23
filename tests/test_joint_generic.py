import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

from comparison_statistics import holm
from joint_analysis import run_joint
from joint_inputs import Audit, InvalidPair, load_inputs
from joint_reports import summarize
from joint_scales import make_scales
from joint_statistics import calculate


def sample_folder(root, t, visits, groups, markers, seed, order="", sign=0):
    d = root / t
    d.mkdir(parents=True)
    for v, visit in enumerate(["Normal", *visits]):
        wb = openpyxl.Workbook()
        s = wb.active
        ref = visit == "Normal"
        s.append((["ID"] if ref else ["Group", "Subject ID", "Trial"]) + markers)
        rng = np.random.default_rng(77 if ref else seed + v)
        for i in range(12 if ref else 8 * len(groups)):
            g = i % len(groups)
            vals = (rng.normal(size=len(markers)) + sign + (0 if ref else g * v * 0.24)).tolist()
            s.append(
                ([i] if ref else [groups[g], str(i % 12), f"S{i // (4 * len(groups))}"]) + vals
            )
        wb.save(d / ("Normal.xlsx" if ref else f"{t}-{visit}.xlsx"))
        wb.close()
    return dict(entropy=str(d), distance=str(d), control=groups[-1], visits=order)


class GenericClinical(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.name = "糖尿病-Study and Care"
        self.a = sample_folder(
            self.root,
            self.name,
            ["0W", "2.5W", "13W"],
            ["小剂量", "大剂量", "基础治疗"],
            ["指标X (IU)", "Marker Y"],
            333,
        )
        self.b = sample_folder(
            self.root, "Study-B", ["初次", "终点"], ["试验", "对照"], ["单项"], 456, "初次,终点"
        )

    def run_calc(self, opts, k=999):
        audit = Audit()
        cases = load_inputs(opts, audit, lambda m: None)
        scales, profile = make_scales(cases, opts)
        res = calculate(cases, scales, k, lambda msg: None)
        tab = summarize(res, audit)
        return res, tab, profile

    def test_mixed_batch(self):
        a, sa, _ = self.run_calc(dict(studies={self.name: self.a}))
        b, sb, _ = self.run_calc(dict(studies={"Study-B": self.b, self.name: self.a}))
        for f, g in zip((*a, *sa[:4]), (*b, *sb[:4])):
            pd.testing.assert_frame_equal(
                f.reset_index(drop=True),
                g.loc[g.Study == self.name].reset_index(drop=True),
                check_exact=True,
                check_dtype=False,
            )
        self.assertEqual(set(b[0].Group), {"小剂量", "大剂量", "基础治疗", "试验", "对照"})
        self.assertEqual(set(a[2].Tests), {18, 12})
        self.assertEqual(set(a[2].Control), {"基础治疗"})
        for k, r in a[2].groupby("Contrast"):
            np.testing.assert_array_equal(r.Holm, holm(r.P))
        self.assertTrue(sa[0].loc[sa[0].Group == "基础治疗", "ShannonRawP"].isna().all())
        self.assertEqual(len(sb[0][sb[0].Study == "Study-B"]), 4)
        self.assertTrue(np.isfinite(sb[0].Gaussian).all())

    def test_profile(self):
        c = sample_folder(
            self.root,
            "Trial C",
            ["0D", "4D", "42D"],
            ["阳性对照", "试药"],
            ["指标X (IU)", "Marker Y"],
            888,
        )
        opts = dict(studies={self.name: self.a, "Trial C": c}, scale_mode="B")
        for kind in ("normal", "baseline"):
            full, summary, p = self.run_calc(
                dict(**opts, calibration=kind, calibration_study=self.name)
            )
            path = self.root / "calibration.json"
            path.write_text(json.dumps(p), "utf8")
            self.assertEqual(full[-1].Shannon.nunique(), 1)
            self.assertEqual(p["profile"]["scale"]["complete"], 24 if kind == "baseline" else 12)
            single = dict(
                studies={"Trial C": c},
                scale_mode="B",
                calibration="file",
                calibration_file=str(path),
            )
            r, tab, p2 = self.run_calc(single)
            self.assertEqual(p, p2)
            for f, g in zip((*r, *tab[:4]), (*full, *summary[:4])):
                pd.testing.assert_frame_equal(
                    f.reset_index(drop=True),
                    g.loc[g.Study == "Trial C"].reset_index(drop=True),
                    check_exact=True,
                    check_dtype=False,
                )
            p["profile"]["scale"]["h"] *= 1.2
            path.write_text(json.dumps(p), "utf8")
            with self.assertRaises(InvalidPair):
                self.run_calc(single)

    def test_different_features(self):
        with self.assertRaises(InvalidPair):
            self.run_calc(dict(studies={self.name: self.a, "Study-B": self.b}, scale_mode="B"))

    def test_normal_identity(self):
        c = sample_folder(
            self.root,
            "Trial C",
            ["0W", "1W"],
            ["试验", "对照"],
            ["指标X (IU)", "Marker Y"],
            888,
            sign=1,
        )
        with self.assertRaises(InvalidPair):
            self.run_calc(dict(studies={self.name: self.a, "Trial C": c}, scale_mode="B"))

    def test_control_missing(self):
        with self.assertRaises(InvalidPair):
            self.run_calc(dict(studies={self.name: dict(self.a, control="错别字")}))

    def test_one_visit(self):
        c = sample_folder(self.root, "ABC", ["0W"], ["I", "II"], ["单项"], 57)
        out, tab, _ = self.run_calc(dict(studies={"ABC": c}))
        self.assertEqual(len(out[2]), 3)
        self.assertTrue(tab[0].ShannonChangeP.isna().all())

    def test_profile_export_on_check(self):
        opts = dict(studies={self.name: self.a}, scale_mode="B", check_only=True)
        out = self.root / "verify"
        run_joint(opts, out, lambda msg: None)
        self.assertTrue((out / "BioEntropy_B.json").is_file())
        self.assertFalse((out / "结果表.xlsx").exists())
        self.assertTrue(
            json.loads((out / "BioEntropy_B.json").read_text("utf8"))["profile"]["origin"]
            == "normal"
        )
