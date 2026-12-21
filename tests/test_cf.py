"""CF-контейнер на Python: замена `v8unpack` (чтение и запись)."""

import unittest
from pathlib import Path

from xgen import cf

TREE = {
    "root": b"root-data",
    "nested": {"file.txt": b"nested-data", "deeper": {"x": b"x"}},
}


class RoundTrip(unittest.TestCase):
    def test_formats_detected(self):
        for fmt in (15, 16):
            with self.subTest(fmt=fmt):
                data = cf.build(TREE, fmt=fmt)
                self.assertTrue(cf.is_v8_container(data))
                self.assertEqual(cf.detect_format(data)[0], fmt)

    def test_round_trip_both_formats(self):
        for fmt in (15, 16):
            with self.subTest(fmt=fmt):
                data = cf.build(TREE, fmt=fmt)
                parsed = cf.parse(data)
                self.assertEqual(parsed["root"], b"root-data")
                self.assertEqual(parsed["nested"]["file.txt"], b"nested-data")
                self.assertEqual(parsed["nested"]["deeper"]["x"], b"x")

    def test_file_round_trip(self):
        import tempfile

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.cf"
            cf.build_file(str(path), TREE, fmt=16)
            self.assertTrue(path.is_file())
            parsed = cf.parse_file(str(path))
            self.assertEqual(parsed["root"], b"root-data")

    def test_empty_container(self):
        data = cf.build({}, fmt=16)
        self.assertTrue(cf.is_v8_container(data))
        self.assertEqual(cf.parse(data), {})

    def test_folder_round_trip(self):
        """`build_folder`/`read_folder`: сборка CF из каталога."""
        import tempfile

        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "tree"
            for name, value in TREE.items():
                if isinstance(value, dict):
                    (folder / name).mkdir(parents=True)
                    for inner, payload in value.items():
                        if isinstance(payload, dict):
                            continue
                        (folder / name / inner).write_bytes(payload)
                else:
                    folder.mkdir(parents=True, exist_ok=True)
                    (folder / name).write_bytes(value)
            parsed = cf.parse(cf.build_folder(str(folder)))
            self.assertEqual(parsed["root"], b"root-data")
            self.assertEqual(parsed["nested"]["file.txt"], b"nested-data")

    def test_invalid_data_is_error(self):
        with self.assertRaises(ValueError):
            cf.parse(b"not a cf")

    def test_unpack_rejects_absolute_name(self):
        import tempfile

        from xgen.cf.tree import _write

        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                _write({"C:/Windows/x": b"x"}, Path(directory))

    def test_format_from_version_compatibility(self):
        """`detect_fmt_from_elements` по файлу version (>= 80316 → F16)."""
        from xgen.cf.write import detect_fmt_from_elements

        self.assertEqual(detect_fmt_from_elements({"version": b"{{{80316,1}"}), 16)
        self.assertEqual(detect_fmt_from_elements({"version": b"{{{80315,1}"}), 15)


class RealCf(unittest.TestCase):
    """Настоящий .cf платформы, закоммичен в `tests/data`.

    Побайтовое равенство не требуется: платформа сжимает по-своему и
    оставляет свободное место. Требование — тот же набор после распаковки
    и та же XML-выгрузка платформы из нашего `.cf`.
    """

    CF = Path(__file__).parent / "data" / "set.cf"

    def test_reads_platform_cf(self):
        self.assertTrue(self.CF.is_file())
        parsed = cf.parse_file(str(self.CF))
        self.assertIn("version", parsed)
        self.assertIn("root", parsed)

    def test_rebuild_has_same_tree(self):
        original = cf.parse_file(str(self.CF))
        rebuilt = cf.build(original)
        self.assertEqual(cf.parse(rebuilt), original)

    @unittest.skipUnless(CF.is_file(), "нет эталонного .cf")
    def test_platform_exports_same_xml(self):
        """Наш `.cf` грузится платформой и даёт ту же выгрузку."""
        import tempfile

        try:
            from xgen.model import platform
            from xgen.platform import ibcmd as calls
            from xgen.proof import digest
            ibcmd = platform.ibcmd()
        except Exception as error:  # noqa: BLE001 - платформа не найдена
            self.skipTest("платформа недоступна: %s" % error)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rebuilt = root / "rebuilt.cf"
            rebuilt.write_bytes(cf.build(cf.parse_file(str(self.CF))))
            for label, source in (("old", self.CF), ("new", rebuilt)):
                work = root / label
                ok, output = calls.create_from_file(
                    ibcmd, work, source, work / "ib")
                self.assertTrue(ok, calls.first_error(output))
                ok, output = calls.export_config(
                    ibcmd, work, work / "ib", work / "xml")
                self.assertTrue(ok, calls.first_error(output))
            old = digest.tree_files(root / "old" / "xml")
            new = digest.tree_files(root / "new" / "xml")
            self.assertEqual(sorted(old), sorted(new))
            different = [name for name in old if old[name] != new[name]]
            self.assertEqual(different, [])


if __name__ == "__main__":
    unittest.main()
