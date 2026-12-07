import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from plots import aligned_table, display_table
from weekly_state import coordinates, draw
from analysis_outputs import annotation
from localization import presentation, translate, install_rendering


def example(name="105", change=-2.0):
    result = dict(
        name=name,
        mode="clinical",
        selected_method="Shannon",
        summary=[],
        observations=[],
        comparisons=[],
        comparisons_visit=[],
    )
    for group, baseline in [("HTD1801", 10.0), ("Placebo", 13.0)]:
        for week, delta in [(0, 0.0), (6, change if group == "HTD1801" else change / 2)]:
            result["summary"].append(
                dict(
                    Group=group,
                    Week=week,
                    NMD=baseline + delta,
                    Entropy_Shannon=baseline / 2 + delta,
                    N_NMD=2,
                    N_entropy=2,
                )
            )
            for i in range(2):
                result["observations"].append(
                    dict(
                        Group=group,
                        Week=week,
                        USUBJID=f"{group}-{i}",
                        NMD=baseline + delta + i - 0.5,
                        Shannon_information_score=baseline / 2 + delta + 3 * i - 1.5,
                    )
                )
    for metric in ["NMD", "Entropy_Shannon"]:
        result["comparisons"].append(
            dict(Metric=metric, Week=6, Contrast="change", P_Holm=0.02, Annotation="*")
        )
        result["comparisons_visit"].append(
            dict(Metric=metric, Week=6, Contrast="raw", P_Holm=0.7, Annotation="ns")
        )
    return result


class WeeklyAlignmentTests(unittest.TestCase):
    def test_centers_and_points_use_trend_scale_without_changing_inputs(self):
        result = example()
        original = copy.deepcopy(result)
        displays, _ = aligned_table([result])
        groups, points = coordinates(result, "Entropy_Shannon", displays)
        for axis, metric in [("X", "Entropy_Shannon"), ("Y", "NMD")]:
            expected = displays[displays.Metric.eq(metric)].set_index(["Group", "Week"])
            np.testing.assert_allclose(
                groups[axis],
                [expected.loc[(r.Group, r.Week), "Display"] for r in groups.itertuples()],
                atol=1e-12,
            )
            self.assertEqual(groups.loc[groups.Week.eq(0), axis].nunique(), 1)
            field = "NMD" if axis == "Y" else "Shannon_information_score"
            np.testing.assert_allclose(
                points[axis],
                (points[field] - points[axis + "_baseline"]) * points[axis + "_slope"]
                + points[axis + "_offset"],
            )
        self.assertEqual(result, original)
        raw_groups, raw_points = coordinates(result, "Entropy_Shannon", displays, aligned=False)
        np.testing.assert_array_equal(raw_groups.X, raw_groups.Entropy_Shannon)
        np.testing.assert_array_equal(raw_points.Y, raw_points.NMD)
        np.testing.assert_array_equal(points.Joint_plot_included, raw_points.Joint_plot_included)

    def test_constant_experiment_uses_shared_scale_from_other_experiment(self):
        constant, varying = example("105", 0.0), example("106", -3.0)
        displays, _ = aligned_table([constant, varying])
        groups, _ = coordinates(constant, "Entropy_Shannon", displays)
        self.assertTrue(np.allclose(groups.X, 100.0))
        self.assertTrue(np.allclose(groups.Y, 100.0))

    def test_joint_plot_annotations_and_export_use_matching_policy(self):
        result = example()
        displays, _ = aligned_table([result])
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            (output / "figures/Shannon").mkdir(parents=True)
            (output / "图形数据_GraphPad/105").mkdir(parents=True)
            for aligned, number, expected_p, expected_note in [
                (True, 10, 0.02, "*"),
                (False, 12, 0.7, "ns"),
            ]:
                with patch.object(Figure, "savefig"):
                    entry = draw(result, "Entropy_Shannon", displays, output, aligned=aligned)
                self.assertEqual(entry["Number"], number)
                table = pd.read_csv(output / entry["Data"])
                row = table[table.Week.eq(6)].iloc[0]
                self.assertEqual(row.Metric_P_Holm, expected_p)
                self.assertEqual(row.Metric_Annotation, expected_note)
                self.assertEqual(
                    row.Metric_Annotation,
                    annotation(
                        result,
                        "Entropy_Shannon",
                        6,
                        aligned,
                        source="常规" if aligned else "分周原值",
                    ),
                )
                if aligned:
                    self.assertTrue(table.loc[table.Week.eq(0), "Metric_P_Holm"].isna().all())
                    self.assertEqual(
                        table.loc[table.Week.eq(0), "Metric_Annotation"].iloc[0], "0W对齐"
                    )

    def test_english_plot_labels(self):
        with presentation("en"):
            for text in [
                "联合变化轨迹图",
                "NMD · 基线对齐显示指数",
                "完整分布\nNMD显示指数",
                "大点及小点均减所属组0W组估计，再按趋势图尺度换算。",
            ]:
                self.assertFalse(any("\u3400" <= c <= "\u9fff" for c in translate(text)))


if __name__ == "__main__":
    unittest.main()
