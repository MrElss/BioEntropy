from pathlib import Path
import tempfile
import unittest
import openpyxl

from import_catalog import scan, ImportProblem


class TestFolderImport(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)

    def write(self, path, header, values):
        path.parent.mkdir(exist_ok=True, parents=True)
        doc = openpyxl.Workbook()
        ws = doc.active
        ws.append(header)
        for row in values:
            ws.append(row)
        doc.save(path)
        doc.close()

    def animal(self, sub, name):
        self.write(
            sub / name / (name + ".xlsx"),
            ["Group", "Sample ID", "Marker A", "Marker B"],
            [
                [g, i + 1, i + 0.1, (i * 0.9 + 1 if i % 4 < 2 else None)]
                for i, g in enumerate(
                    ["Normal Control"] * 4 + ["Model Control"] * 4 + ["HTD1801"] * 4 + ["PM"] * 4
                )
            ],
        )

    def clinical(self, name="Study04", dual=True):
        root = self.root / name
        paths = [root / "02_raw", root / "03_test"] if dual else [root]
        for d in paths:
            self.write(
                d / "Normal.xlsx",
                ["ID", "Alpha", "Beta"],
                [[i, i + 0.25, i + 0.6] for i in range(1, 7)],
            )
            for week in ["0W", "8W"]:
                self.write(
                    d / f"{name}-{week}.xlsx",
                    ["Group", "Subject ID", "Alpha", "Beta"],
                    [
                        [g, i + 1, i * 2 + 0.45, i * 3 + 0.2]
                        for i, g in enumerate(["X"] * 4 + ["Placebo"] * 4)
                    ],
                )
        return paths

    def test_equal_names_keep_separate_versions(self):
        for d in (self.root / "动物", self.root / "动物" / "另一版"):
            for name in ("Y", "SampleModel"):
                self.animal(d, name)
        self.clinical()
        c = scan(self.root)
        self.assertFalse(c.notes, c.notes)
        self.assertEqual((c.total, len(c.animals), len(c.studies)), (10, 2, 1))
        a, b = c.animals
        self.assertEqual(a.counts, b.counts)
        self.assertEqual(a.warnings["Y"], [("Marker B", 2, 2)])
        paths = lambda s: {p for e in s.experiments for p in e.files}
        self.assertTrue(paths(a).isdisjoint(paths(b)))
        self.assertTrue(all("另一版" in f for f in paths(b)))
        self.assertEqual(len(scan(b.folder).animals), 1)

    def test_select_study_or_parent(self):
        raw, dist = self.clinical()
        self.clinical("Example", False)
        c = scan(self.root)
        self.assertFalse(c.notes, c.notes)
        self.assertEqual(len(c.studies), 2)
        c.check_studies(c.studies)
        st = scan(raw.parent).studies[0]
        self.assertEqual(st, next(s for s in c.studies if s.name == st.name))
        self.assertEqual(st.weeks, (0, 8))
        self.assertEqual(st.markers, 2)
        self.assertEqual(st.control, "Placebo")
        self.assertTrue(Path(st.spec["entropy_normal"]).samefile(raw / "Normal.xlsx"))
        self.assertTrue(Path(st.spec["distance_normal"]).samefile(dist / "Normal.xlsx"))
        self.assertFalse(scan(raw).studies)
        self.assertFalse(scan(dist).studies)

    def test_missing_normal_and_visit_stop_one_study(self):
        raw, dist = self.clinical()
        self.clinical("Other")
        (dist / "Normal.xlsx").unlink()
        c = scan(self.root)
        self.assertEqual([x.name for x in c.studies], ["Other"])
        self.assertIn("Normal", c.notes[0])
        self.clinical()
        (raw / "Study04-8W.xlsx").unlink()
        c = scan(self.root)
        self.assertEqual([x.name for x in c.studies], ["Other"])
        self.assertIn("8", c.notes[0])

    def test_changed_file_requires_reload(self):
        raw, dist = self.clinical()
        c = scan(self.root)
        new = dist / "Study04-10W.xlsx"
        new.write_bytes((dist / "Study04-8W.xlsx").read_bytes())
        with self.assertRaises(ImportProblem):
            c.check_studies(c.studies)
        new.unlink()
        (raw / "Normal.xlsx").write_bytes(b"file changed")
        with self.assertRaises(ImportProblem):
            c.check_studies(c.studies)

    def test_renamed_marker_reports_workbook(self):
        raw, dist = self.clinical()
        self.write(
            dist / "Study04-8W.xlsx", ["Group", "Subject ID", "Alpha", "Gamma"], [["X", 1, 2, 3]]
        )
        c = scan(self.root)
        self.assertFalse(c.studies)
        for text in ["8W.xlsx", "Beta", "Gamma"]:
            self.assertIn(text, c.notes[0])

    def test_lock_files_and_results(self):
        raw, dist = self.clinical()
        (raw / "~$Study04-8W.xlsx").touch()
        output = self.root / "old_results"
        output.mkdir()
        (output / "查看结果.html").touch()
        self.animal(output, "Ignore")
        c = scan(self.root)
        self.assertFalse(c.notes, c.notes)
        self.assertEqual(c.total, 6)
        self.assertFalse(c.animals)
