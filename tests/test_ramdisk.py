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

    def test_keyboard_interrupt_before_after_moves_preserves_final(self):
        real_move = ramdisk._move_path
        for mode in ("before_backup", "after_backup", "after_install"):
            with self.subTest(mode=mode):
                base = self.root / mode
                staging = base / "staging"
                final = base / "final"
                self.write("manifest.json", json.dumps({
                    "schema_version": 1,
                    "evidence": {"status": "platform_proven"},
                }), root=staging)
                self.write("pairs.json", json.dumps({
                    "case": "matrix/pair",
                    "configuration": {"path": "Configuration"},
                }), root=staging)
                self.write(
                    "Configuration/New/left/Configuration.xml", "new-left",
                    root=staging)
                self.write("manifest.json", json.dumps({
                    "schema_version": 1,
                    "evidence": {"status": "platform_proven"},
                }), root=final)
                self.write("pairs.json", '{"old":"pairs"}', root=final)
                self.write(
                    "Configuration/Old/left/Configuration.xml", "old-left",
                    root=final)
                before = self.snapshot(final)
                calls = {"count": 0}

                def interrupt_move(source, target, mode=mode):
                    calls["count"] += 1
                    if mode == "before_backup" and calls["count"] == 1:
                        raise KeyboardInterrupt()
                    real_move(source, target)
                    if mode == "after_backup" and calls["count"] == 1:
                        raise KeyboardInterrupt()
                    if mode == "after_install" and calls["count"] == 2:
                        raise KeyboardInterrupt()

                with mock.patch.object(ramdisk, "_move_path",
                                       side_effect=interrupt_move):
                    with self.assertRaises(KeyboardInterrupt):
                        ramdisk.publish(staging, final)
                self.assertEqual(self.snapshot(final), before)
                self.assertTrue(staging.is_dir())
                self.assertFalse(any(
                    path.name.startswith(final.name + ".publish-")
                    for path in final.parent.iterdir()))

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

    def prepare_existing(self):
        self.write("pairs.json", json.dumps({
            "case": "matrix/pair",
            "configuration": {"path": "Configuration"},
        }))
        self.write("Configuration/New/left/Configuration.xml", "new-left")
        self.write("manifest.json", json.dumps({
            "schema_version": 1,
            "evidence": {"status": "platform_proven"},
            "old": True,
        }), root=self.final)
        self.write("pairs.json", '{"old":"pairs"}', root=self.final)
        self.write("Configuration/Old/left/Configuration.xml", "old-left",
                   root=self.final)

    def test_publish_keyboard_interrupt_rolls_back_final(self):
        self.prepare_existing()
        before = self.snapshot(self.final)
        real_move = ramdisk._move_path
        calls = {"count": 0}

        def interrupt_on_second(source, target):
            calls["count"] += 1
            if calls["count"] == 2:
                raise KeyboardInterrupt()
            return real_move(source, target)

        with mock.patch.object(ramdisk, "_move_path",
                               side_effect=interrupt_on_second):
            with self.assertRaises(KeyboardInterrupt):
                ramdisk.publish(self.staging, self.final)
        self.assertEqual(self.snapshot(self.final), before)
        self.assertTrue(self.staging.is_dir())
        self.assertFalse(any(
            path.name.startswith(self.final.name + ".publish-")
            for path in self.final.parent.iterdir()))

    def test_incomplete_rollback_keeps_backup_and_reports_path(self):
        self.prepare_existing()
        real_move = ramdisk._move_path
        calls = {"count": 0}

        def fail_install_and_restore(source, target):
            calls["count"] += 1
            if calls["count"] in (3, 4):
                raise OSError("смоделированный сбой")
            return real_move(source, target)

        with mock.patch.object(ramdisk, "_move_path",
                               side_effect=fail_install_and_restore):
            with self.assertRaises(ramdisk.RamDiskError) as caught:
                ramdisk.publish(self.staging, self.final)
        message = str(caught.exception)
        works = [
            path for path in self.final.parent.iterdir()
            if path.name.startswith(self.final.name + ".publish-")]
        self.assertEqual(len(works), 1)
        self.assertIn(str(works[0]), message)
        old = works[0] / "backup" / "Configuration" / "Old" / "left" \
            / "Configuration.xml"
        self.assertTrue(old.is_file())
        self.assertTrue(self.staging.is_dir())
        self.assertEqual(
            (self.final / "pairs.json").read_text(encoding="utf-8"),
            '{"old":"pairs"}')
        self.assertIn(
            '"old": true',
            (self.final / "manifest.json").read_text(encoding="utf-8"))

    def test_keyboard_interrupt_incomplete_rollback_keeps_backup(self):
        self.prepare_existing()
        real_move = ramdisk._move_path
        calls = {"count": 0}

        def interrupt_then_fail_restore(source, target):
            calls["count"] += 1
            if calls["count"] == 3:
                raise KeyboardInterrupt()
            if calls["count"] == 4:
                raise OSError("восстановление не удалось")
            return real_move(source, target)

        with mock.patch.object(ramdisk, "_move_path",
                               side_effect=interrupt_then_fail_restore):
            with self.assertRaises(ramdisk.RamDiskError) as caught:
                ramdisk.publish(self.staging, self.final)
        works = [
            path for path in self.final.parent.iterdir()
            if path.name.startswith(self.final.name + ".publish-")]
        self.assertEqual(len(works), 1)
        self.assertIn(str(works[0]), str(caught.exception))
        self.assertTrue(
            (works[0] / "backup" / "Configuration" / "Old" / "left"
             / "Configuration.xml").is_file())
        self.assertIn(
            '"old": true',
            (self.final / "manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(self.staging.is_dir())

    def test_old_manifest_is_backed_up_first_and_installed_last(self):
        self.prepare_existing()
        before = self.snapshot(self.final)
        real_move = ramdisk._move_path
        calls = []
        observed = {}

        def observe(source, target):
            calls.append((Path(source), Path(target)))
            if len(calls) == 2:
                observed["manifest_in_final"] = (
                    self.final / "manifest.json").exists()
                observed["backup_manifest"] = any(
                    path.name == "manifest.json"
                    and path.parent.name == "backup"
                    for path in self.final.parent.rglob("manifest.json"))
            return real_move(source, target)

        with mock.patch.object(ramdisk, "_move_path", side_effect=observe):
            ramdisk.publish(self.staging, self.final)
        self.assertEqual(calls[0][0], self.final / "manifest.json")
        self.assertTrue((calls[0][1].parent.name == "backup"))
        self.assertFalse(observed["manifest_in_final"])
        self.assertTrue(observed["backup_manifest"])
        self.assertEqual(calls[-1][1], self.final / "manifest.json")
        self.assertEqual(
            self.snapshot(self.final)["Configuration/New/left/"
                                      "Configuration.xml"],
            b"new-left")
        self.assertNotEqual(self.snapshot(self.final), before)

    def test_move_path_fails_atomically_without_copy_fallback(self):
        source = self.root / "atomic-source.txt"
        source.write_text("original", encoding="utf-8")
        target = self.root / "atomic-backup" / "source.txt"
        target.parent.mkdir()
        with mock.patch.object(
                ramdisk.os, "rename",
                side_effect=OSError(28, "no space left on device")):
            with self.assertRaises(ramdisk.RamDiskError):
                ramdisk._move_path(source, target)
        self.assertEqual(source.read_text(encoding="utf-8"), "original")
        self.assertFalse(target.exists())

    def test_parallel_publish_is_refused_by_lock_without_changes(self):
        self.write("pairs.json", json.dumps({
            "case": "matrix/pair",
            "configuration": {"path": "Configuration"},
        }))
        self.write("Configuration/New/left/Configuration.xml", "new-left")
        self.write("manifest.json", json.dumps({
            "schema_version": 1,
            "evidence": {"status": "platform_proven"},
        }), root=self.final)
        self.write("pairs.json", '{"old":"pairs"}', root=self.final)
        before = self.snapshot(self.final)
        second = self.root / "second-staging"
        self.write("manifest.json", json.dumps({
            "schema_version": 1,
            "evidence": {"status": "platform_proven"},
        }), root=second)
        real_prepare = ramdisk._prepare_publish
        nested = {}

        def prepare(staging_dir, names, final):
            result = real_prepare(staging_dir, names, final)
            if not nested:
                with self.assertRaises(ramdisk.RamDiskError) as caught:
                    ramdisk.publish(second, final)
                nested["message"] = str(caught.exception)
                nested["snapshot"] = self.snapshot(final)
            return result

        with mock.patch.object(ramdisk, "_prepare_publish",
                               side_effect=prepare):
            ramdisk.publish(self.staging, self.final)
        self.assertIn("уже выполняется", nested["message"])
        self.assertEqual(nested["snapshot"], before)
        self.assertTrue((self.final / "manifest.json").is_file())

    def test_pair_ram_without_verify_is_rejected(self):
        import io
        from contextlib import redirect_stderr

        args = SimpleNamespace(
            what="pair", name=None, ram=True, verify=False,
            edge_values=False)
        output = io.StringIO()
        with redirect_stderr(output):
            code = gen.run(args)
        self.assertEqual(code, 2)
        self.assertIn("--ram без --verify", output.getvalue())

    def test_pair_ram_with_verify_still_publishes(self):
        import io
        from contextlib import redirect_stdout

        staging = self.root / "pair-staging"
        final = self.root / "pair-final"
        args = SimpleNamespace(
            what="pair", kind="Configuration", name=None, dst=final,
            version="8.3.27.2170", xml_version="2.20", limit=1,
            compatibility=None, bodies=False, body="Logo", property=None,
            left=None, right=None, ram=True, verify=True,
            edge_values=False, out=None)

        def fake_verify(args_arg, target_arg):
            self.assertEqual(target_arg, staging)
            return 0

        with mock.patch.object(gen, "_model", return_value=object()), \
                mock.patch.object(ramdisk, "ensure",
                                  return_value=self.root / "ram"), \
                mock.patch.object(ramdisk, "prepare_environment"), \
                mock.patch.object(ramdisk, "staging",
                                  return_value=staging), \
                mock.patch.object(ramdisk, "workdir",
                                  return_value=self.root / "work"), \
                mock.patch("xgen.pair.configuration.build",
                           return_value={"objects": 1}), \
                mock.patch.object(gen.verify_set,
                                  "run_configuration_pairs",
                                  side_effect=fake_verify), \
                mock.patch.object(ramdisk, "publish",
                                  return_value=["manifest.json"]) as publish, \
                mock.patch.object(ramdisk, "cleanup_run") as cleanup, \
                mock.patch.object(ramdisk, "cleanup_service") as service, \
                mock.patch.dict("os.environ", {}, clear=False), \
                redirect_stdout(io.StringIO()):
            code = gen.run(args)
        self.assertEqual(code, 0)
        publish.assert_called_once_with(staging, final)
        cleanup.assert_called_once()
        service.assert_called_once()


if __name__ == "__main__":
    unittest.main()
