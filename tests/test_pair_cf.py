"""Сохранение .cf обеих сторон после парной проверки."""

import tempfile
import unittest
from pathlib import Path

from xgen.verify import pair


class KeepCf(unittest.TestCase):
    def test_copies_both_sides(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            work = root / "work"
            target = root / "set"
            work.mkdir()
            target.mkdir()
            (work / "left.cf").write_bytes(b"left")
            (work / "right.cf").write_bytes(b"right")
            result = pair.keep_cf(work, target)
            self.assertEqual(result, {"left": "left.cf", "right": "right.cf"})
            self.assertEqual((target / "left.cf").read_bytes(), b"left")
            self.assertEqual((target / "right.cf").read_bytes(), b"right")

    def test_platform_export_is_kept(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            work = root / "work"
            target = root / "set"
            (work / "left_platform").mkdir(parents=True)
            (work / "left_platform" / "Configuration.xml").write_text("x")
            (work / "right_platform").mkdir(parents=True)
            (work / "right_platform" / "Configuration.xml").write_text("y")
            target.mkdir()
            result = pair.keep_platform(work, target)
            self.assertEqual(result, {"left": "left_platform",
                                      "right": "right_platform"})
            self.assertTrue((target / "left_platform" / "Configuration.xml").is_file())

    def test_normalization_ignores_dump_info(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            left = root / "left"
            right = root / "right"
            left.mkdir()
            right.mkdir()
            (left / "Configuration.xml").write_text("same")
            (right / "Configuration.xml").write_text("same")
            (left / "ConfigDumpInfo.xml").write_text("a")
            (right / "ConfigDumpInfo.xml").write_text("b")
            self.assertTrue(pair.compare_platform(left, right)["clean"])

    def test_normalization_reports_difference(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            left = root / "left"
            right = root / "right"
            left.mkdir()
            right.mkdir()
            (left / "Configuration.xml").write_text("a")
            (right / "Configuration.xml").write_text("b")
            result = pair.compare_platform(left, right)
            self.assertFalse(result["clean"])
            self.assertEqual(result["different"], ["Configuration.xml"])

    def test_long_export_path_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = root / "tree"
            tree.mkdir()
            (tree / "file.xml").write_text("x", encoding="utf-8")
            long_target = root / ("x" * 240)
            error = pair._long_path_error(
                [tree], [("platform", long_target)])
            self.assertIn("длиннее", error)
            self.assertIsNone(pair._long_path_error(
                [tree], [("platform", root / "short")]))

    def test_long_export_path_counts_utf16_wchar(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = root / "tree"
            tree.mkdir()
            relative = "📁" * 20
            (tree / relative).write_text("x", encoding="utf-8")
            target = root / ("x" * (
                230 - len(str(root.resolve()))))
            full = str(target.resolve() / relative)
            self.assertLessEqual(len(full), pair.WINDOWS_PATH_LIMIT)
            self.assertGreater(pair._win_len(full),
                               pair.WINDOWS_PATH_LIMIT)
            error = pair._long_path_error(
                [tree], [("platform", target)])
            self.assertIn("длиннее", error)

    def test_platform_normalization_requires_both_exports(self):
        with tempfile.TemporaryDirectory() as directory:
            pair_dir = Path(directory)
            (pair_dir / "left").mkdir()
            (pair_dir / "right").mkdir()
            with self.assertRaises(pair.PairVerifyError):
                pair._platform_normalization(pair_dir)
            (pair_dir / "left_platform").mkdir()
            with self.assertRaises(pair.PairVerifyError):
                pair._platform_normalization(pair_dir)
            (pair_dir / "right_platform").mkdir()
            normalization, clean = pair._platform_normalization(pair_dir)
            self.assertTrue(clean)
            self.assertEqual(set(normalization), {"left", "right"})


if __name__ == "__main__":
    unittest.main()
