"""RAM-публикация: корневые пары и fail-closed при неполном составе."""

import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from xgen import ramdisk
from xgen.commands import gen


class Publish(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root, True))
        self.staging = self.root / "staging"
        self.final = self.root / "final"
        self.staging.mkdir()
        self.write("manifest.json", json.dumps({
            "schema_version": 1,
            "evidence": {"status": "platform_proven"},
        }))

    def write(self, relative, data="x", *, root=None):
        target = (root or self.staging) / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(data, encoding="utf-8")
        return target

    def test_publish_includes_root_configuration_pairs(self):
        self.write("pairs.json", json.dumps({
            "case": "matrix/pair",
            "configuration": {"path": "Configuration"},
        }))
        self.write("Configuration/Case_1/left/Configuration.xml", "left")
        self.write("Configuration/Case_1/right/Configuration.xml", "right")
        self.write("Configuration/stale/old.xml", "old", root=self.final)
        copied = ramdisk.publish(self.staging, self.final)
        self.assertIn("Configuration", copied)
        self.assertIn("pairs.json", copied)
        self.assertTrue(
            (self.final / "Configuration" / "Case_1" / "left"
             / "Configuration.xml").is_file())
        self.assertFalse((self.final / "Configuration" / "stale").exists())

    def test_publish_includes_explicit_configuration_cases(self):
        self.write("pairs.json", json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": "Case_1", "left": "Case_1/left",
                       "right": "Case_1/right"}],
        }))
        self.write("Case_1/left/Configuration.xml", "left")
        self.write("Case_1/right/Configuration.xml", "right")
        copied = ramdisk.publish(self.staging, self.final)
        self.assertIn("Case_1", copied)
        self.assertTrue(
            (self.final / "Case_1" / "right" / "Configuration.xml").is_file())

    def test_publish_refuses_missing_configuration_before_writing(self):
        self.write("pairs.json", json.dumps({
            "configuration": {"path": "Configuration"}}))
        marker = self.write("keep.txt", "old", root=self.final)
        with self.assertRaises(ramdisk.RamDiskError):
            ramdisk.publish(self.staging, self.final)
        self.assertEqual(marker.read_text(encoding="utf-8"), "old")
        self.assertFalse((self.final / "pairs.json").exists())
        self.assertTrue(self.staging.is_dir())

    def test_publish_failure_keeps_staging_and_work(self):
        args = SimpleNamespace(ram=True, work=self.root / "work")
        error = ramdisk.RamDiskError("неполная публикация")
        with mock.patch("xgen.ramdisk.publish", side_effect=error), \
                mock.patch("xgen.ramdisk.cleanup_run") as cleanup, \
                mock.patch("xgen.ramdisk.cleanup_service") as service, \
                redirect_stderr(__import__("io").StringIO()):
            code = gen._finish_ram(
                args, self.staging, self.final, 0)
        self.assertEqual(code, 2)
        cleanup.assert_not_called()
        service.assert_called_once()
        self.assertTrue(self.staging.is_dir())

    def snapshot(self, root):
        return {
            path.relative_to(root).as_posix(): path.read_bytes()
            for path in sorted(root.rglob("*")) if path.is_file()
        }

    def test_publish_install_error_restores_previous_final(self):
        self.write("pairs.json", json.dumps({
            "case": "matrix/pair",
            "configuration": {"path": "Configuration"},
        }))
        self.write("Configuration/New/left/Configuration.xml", "new-left")
        self.write("Configuration/New/right/Configuration.xml", "new-right")
        self.write("manifest.json", json.dumps({
            "schema_version": 1,
            "evidence": {"status": "platform_proven"},
        }), root=self.final)
        self.write("pairs.json", '{"old":"pairs"}', root=self.final)
        self.write("Configuration/Old/left/Configuration.xml", "old-left",
                   root=self.final)
        before = self.snapshot(self.final)
        real_move = ramdisk._move_path
        calls = {"count": 0}

        def fail_on_second(source, target):
            calls["count"] += 1
            if calls["count"] == 2:
                raise OSError("смоделированный сбой публикации")
            return real_move(source, target)

        with mock.patch.object(ramdisk, "_move_path",
                               side_effect=fail_on_second):
            with self.assertRaises(ramdisk.RamDiskError):
                ramdisk.publish(self.staging, self.final)
        self.assertEqual(self.snapshot(self.final), before)
        self.assertTrue(self.staging.is_dir())
        self.assertFalse(any(
            path.name.startswith(self.final.name + ".publish-")
            for path in self.final.parent.iterdir()))


if __name__ == "__main__":
    unittest.main()
