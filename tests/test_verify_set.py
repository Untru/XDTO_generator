"""`--verify`: манифест внутрь набора, рабочая уборка, отказ не скрыт."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from xgen.commands import verify_set
from xgen.proof import manifest


def fake_sides(report, *, omit=()):
    """Мок платформы: оба `.cf` и обе выгрузки, как у реального compare_sides."""
    def side_effect(ibcmd, designer, left, right, work, **kwargs):
        work = Path(work)
        work.mkdir(parents=True, exist_ok=True)
        (work / "left.cf").write_bytes(b"left-cf")
        (work / "right.cf").write_bytes(b"right-cf")
        for side, tree in (("left", Path(left)), ("right", Path(right))):
            target = work / ("%s_platform" % side)
            shutil.copytree(tree, target, dirs_exist_ok=True)
            if side == "right":
                for relative in omit:
                    path = target / relative
                    if path.exists():
                        path.unlink()
        return report
    return side_effect


def main_result(status="platform_proven"):
    return {
        "evidence": {"status": status},
        "objects": 1,
        "excluded": 0,
        "cf": {},
        "platform": {},
        "normalization": {},
    }


def args(work, **options):
    data = dict(
        version="8.3.27.2214", xml_version="2.20", work=Path(work),
        keep_work=False, verify_report_type="Full",
        ibcmd=Path("ib"), designer=Path("designer"))
    data.update(options)
    return SimpleNamespace(**data)


def document(status="platform_proven"):
    return manifest.build("set", "mixed", platform_version="8.3.27.2214",
                          xml_version="2.20", ibcmd_sha256="x",
                          inputs_sha256="y", files=[], cf=None,
                          variants=[], status=status,
                          refusal=None if status == "platform_proven" else "нет")


class VerifySet(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root, True))
        self.target = self.root / "set"
        self.target.mkdir()
        (self.target / "Configuration.xml").write_text("x", encoding="utf-8")
        self.work = self.root / "work"

    def call(self, fake, pair_mode=False):
        with mock.patch("xgen.model.platform.ibcmd", return_value=Path("ib")), \
                mock.patch("xgen.model.platform.designer",
                           return_value=Path("designer")), \
                mock.patch("xgen.verify.round_trip.round_trip",
                           side_effect=fake):
            return verify_set.run(args(self.work), self.target,
                                  collection="Documents", pair_mode=pair_mode)

    def test_success_writes_manifest_and_cleans_work(self):
        self.work.mkdir()
        (self.work / "ib").mkdir()
        code = self.call(lambda *a, **k: document())
        self.assertEqual(code, 0)
        self.assertTrue((self.target / "manifest.json").is_file())
        self.assertFalse(self.work.exists())

    def test_refusal_is_not_hidden(self):
        self.work.mkdir()
        (self.work / "ib").mkdir()
        code = self.call(lambda *a, **k: document("platform_refused"))
        self.assertEqual(code, 2)
        self.assertTrue((self.target / "manifest.json").is_file())
        self.assertTrue(self.work.exists())

    def test_error_keeps_work(self):
        self.work.mkdir()
        (self.work / "ib").mkdir()

        def boom(*a, **k):
            raise RuntimeError("платформа недоступна")

        code = self.call(boom)
        self.assertEqual(code, 2)
        self.assertTrue(self.work.exists())

    def test_pair_manifest_keeps_cf(self):
        self.work.mkdir()
        fake = {
            "evidence": {"status": "platform_proven"},
            "objects": 1,
            "excluded": 0,
            "cf": {"left": "left.cf", "right": "right.cf"},
        }
        with mock.patch("xgen.verify.pair.verify_matrix",
                        return_value=fake):
            code = verify_set.run(args(self.work), self.target,
                                  pair_mode=True)
        self.assertEqual(code, 0)
        document = __import__("json").loads(
            (self.target / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(document["cf"],
                         {"left": "left.cf", "right": "right.cf"})

    def test_configuration_pairs_success_and_failure_manifest(self):
        success = {
            "evidence": {"status": "platform_proven"},
            "objects": 1,
            "excluded": 0,
            "cases": [{"name": "Case_1", "status": "changed"}],
            "errors": 0,
            "normalized": 0,
        }
        with mock.patch("xgen.verify.pair.verify_configuration_pairs",
                        return_value=success):
            code = verify_set.run_configuration_pairs(
                args(self.work), self.target)
        self.assertEqual(code, 0)
        document = __import__("json").loads(
            (self.target / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(document["evidence"]["status"], "platform_proven")
        self.assertEqual(document["cases"], success["cases"])

        failure = {
            "evidence": {"status": "platform_refused"},
            "objects": 1,
            "excluded": 0,
            "cases": [{"name": "Case_1", "status": "error",
                       "error": "отказ"}],
            "errors": 1,
            "normalized": 0,
        }
        with mock.patch("xgen.verify.pair.verify_configuration_pairs",
                        return_value=failure):
            code = verify_set.run_configuration_pairs(
                args(self.work), self.target)
        self.assertEqual(code, 2)
        document = __import__("json").loads(
            (self.target / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(document["evidence"]["status"], "platform_refused")
        self.assertEqual(document["errors"], 1)

    def test_pair_verification_includes_configuration_results(self):
        config_root = self.target / "Configuration"
        config_root.mkdir()
        (config_root / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": "Case_1"}],
        }), encoding="utf-8")
        config = {
            "evidence": {"status": "platform_refused"},
            "objects": 1,
            "excluded": 0,
            "cases": [{"name": "Case_1", "status": "error"}],
            "errors": 1,
            "normalized": 0,
        }
        with mock.patch("xgen.verify.pair.verify_matrix",
                        return_value=main_result()), \
                mock.patch("xgen.verify.pair.verify_configuration_pairs",
                           return_value=config):
            code = verify_set.run(
                args(self.work), self.target, pair_mode=True,
                configuration_dir=config_root)
        self.assertEqual(code, 2)
        document = manifest.read(self.target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")
        self.assertEqual(document["evidence"]["components"]["configuration"],
                         "platform_refused")
        self.assertEqual(
            document["configuration"]["evidence"]["status"],
            "platform_refused")
        self.assertEqual(document["configuration"]["errors"], 1)

    def test_pair_status_combines_configuration_results(self):
        cases = (
            ("platform_proven", "platform_proven", 0, "platform_proven"),
            ("platform_proven", "platform_refused", 2, "platform_refused"),
            ("platform_proven", "platform_normalized", 2,
             "platform_normalized"),
            ("platform_normalized", "platform_proven", 2,
             "platform_normalized"),
        )
        for index, (main, config, code_expected, status) in enumerate(cases):
            with self.subTest(main=main, config=config):
                target = self.root / ("combined-%d" % index)
                config_root = target / "Configuration"
                config_root.mkdir(parents=True)
                (config_root / "pairs.json").write_text(json.dumps({
                    "case": "configuration/pair",
                    "cases": [{"name": "Case_1"}],
                }), encoding="utf-8")
                result = {
                    "evidence": {"status": config},
                    "objects": 1, "excluded": 0, "cases": [],
                    "errors": int(config == "platform_refused"),
                    "normalized": int(config == "platform_normalized"),
                }
                with mock.patch("xgen.verify.pair.verify_matrix",
                                return_value=main_result(main)), \
                        mock.patch(
                            "xgen.verify.pair.verify_configuration_pairs",
                            return_value=result):
                    code = verify_set.run(
                        args(self.root / ("work-%d" % index)), target,
                        pair_mode=True, configuration_dir=config_root)
                self.assertEqual(code, code_expected)
                document = manifest.read(target / "manifest.json")
                self.assertEqual(document["evidence"]["status"], status)
                self.assertEqual(
                    document["configuration"]["evidence"]["status"], config)

    def test_configuration_pairs_artifact_and_report_failure(self):
        from xgen.verify import pair as pair_verify

        case = self.target / "Case_1"
        (case / "left").mkdir(parents=True)
        (case / "right").mkdir(parents=True)
        (self.target / "pairs.json").write_text(
            __import__("json").dumps({
                "case": "configuration/pair",
                "cases": [{"name": "Case_1", "property": "Body.Logo",
                           "expected": "changed"}],
            }), encoding="utf-8")
        report = {"configuration": {
            "state": "changed",
            "properties": [{"name": "Логотип", "state": "Изменено"}],
        }}
        with mock.patch.object(pair_verify, "_sides_with_retry",
                               side_effect=fake_sides(report)):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "verify-work",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_proven")
        self.assertEqual(result["cases"][0]["status"], "changed")
        self.assertTrue((case / "compare.json").is_file())
        self.assertTrue((case / "normalization.json").is_file())
        self.assertTrue(result["inputs_sha256"])
        self.assertTrue(result["configuration_cf"]["files"])
        with mock.patch.object(
                pair_verify, "_sides_with_retry",
                side_effect=fake_sides(
                    {"configuration": {"properties": []}})):
            failed = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "verify-work-fail",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(failed["evidence"]["status"], "platform_refused")
        self.assertEqual(failed["errors"], 1)
        self.assertEqual(failed["cases"][0]["status"], "error")

    def test_configuration_pairs_require_both_platform_exports(self):
        from xgen.verify import pair as pair_verify

        case = self.target / "Case_1"
        (case / "left").mkdir(parents=True)
        (case / "right").mkdir(parents=True)
        (self.target / "pairs.json").write_text(
            json.dumps({
                "case": "configuration/pair",
                "cases": [{"name": "Case_1", "expected": "changed"}],
            }), encoding="utf-8")

        def only_left(ibcmd, designer, left, right, work, **kwargs):
            (Path(work) / "left_platform").mkdir(parents=True)
            return {"configuration": {"properties": [{"name": "X"}]}}

        for index, side_effect in enumerate((
                lambda *a, **k: {"configuration": {"properties": []}},
                only_left)):
            with self.subTest(only_left=index == 1):
                with mock.patch.object(
                        pair_verify, "_sides_with_retry",
                        side_effect=side_effect):
                    result = pair_verify.verify_configuration_pairs(
                        Path("ib"), Path("designer"), self.target,
                        self.root / ("exports-work-%d" % index),
                        platform_version="8.5.1.1150", xml_version="2.21",
                        report_type="Brief")
                self.assertEqual(result["evidence"]["status"],
                                 "platform_refused")
                self.assertIn("нет платформенной выгрузки",
                              result["cases"][0]["error"])

    def test_missing_configuration_index_is_refused(self):
        config_root = self.target / "Configuration"
        with mock.patch("xgen.verify.pair.verify_matrix") as verify:
            code = verify_set.run(
                args(self.work), self.target, pair_mode=True,
                configuration_dir=config_root)
        self.assertEqual(code, 2)
        verify.assert_not_called()
        document = manifest.read(self.target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")
        self.assertEqual(
            document["configuration"]["evidence"]["status"],
            "platform_refused")
        self.assertIn("нет пар Configuration",
                      document["configuration"]["error"])

    def test_missing_index_for_configuration_pairs_is_refused(self):
        code = verify_set.run_configuration_pairs(
            args(self.work), self.target)
        self.assertEqual(code, 2)
        document = manifest.read(self.target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")
        self.assertIn("нет пар Configuration", document["evidence"]["refusal"])

    def test_configuration_body_requires_platform_export(self):
        from xgen.verify import pair as pair_verify

        case_name = "Case_Body"
        case = self.target / case_name
        (case / "left").mkdir(parents=True)
        right_file = case / "right" / "Ext" / "ParentConfigurations.bin"
        right_file.parent.mkdir(parents=True)
        right_file.write_bytes(b"body")
        (self.target / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{
                "name": case_name,
                "property": "Body.ParentConfigurations",
                "body": {"property": "ParentConfigurations",
                         "left": "absent", "right": "minimal"},
                "expected": "changed",
                "left_files": [],
                "right_files": ["Ext/ParentConfigurations.bin"],
            }],
        }), encoding="utf-8")
        report = {"configuration": {"properties": []}, "objects": []}
        with mock.patch.object(
                pair_verify, "_sides_with_retry",
                side_effect=fake_sides(
                    report, omit=("Ext/ParentConfigurations.bin",))):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "missing-body-work",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_refused")
        self.assertEqual(result["cases"][0]["status"], "error")
        self.assertIn("не подтверждено платформенной выгрузкой",
                      result["cases"][0]["error"])

    def test_stale_platform_export_is_not_reused(self):
        from xgen.verify import pair as pair_verify

        case = self.target / "Case_Stale"
        (case / "left").mkdir(parents=True)
        (case / "right").mkdir(parents=True)
        old_platform = case / "right_platform"
        old_platform.mkdir()
        (old_platform / "stale.txt").write_text("old", encoding="utf-8")
        (self.target / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": "Case_Stale", "property": "X",
                       "expected": "changed"}],
        }), encoding="utf-8")

        def only_left(ibcmd, designer, left, right, work, **kwargs):
            (Path(work) / "left_platform").mkdir(parents=True)
            return {"configuration": {"properties": [{"name": "X"}]}}

        with mock.patch.object(pair_verify, "_sides_with_retry",
                               side_effect=only_left):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "stale-work",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_refused")
        self.assertEqual(result["cases"][0]["status"], "error")
        self.assertIn("текущего запуска", result["cases"][0]["error"])
        self.assertTrue((old_platform / "stale.txt").is_file())
        self.assertFalse((case / "normalization.json").exists())

    def test_configuration_body_pair_accepts_file_delta_without_property(self):
        from xgen.verify import pair as pair_verify

        case_name = "Case_Body"
        case = self.target / case_name
        (case / "left").mkdir(parents=True)
        right_file = case / "right" / "Ext" / "ParentConfigurations.bin"
        right_file.parent.mkdir(parents=True)
        right_file.write_bytes(b"body")
        (self.target / "pairs.json").write_text(
            __import__("json").dumps({
                "case": "configuration/pair",
                "cases": [{
                    "name": case_name,
                    "property": "Body.ParentConfigurations",
                    "body": {"property": "ParentConfigurations",
                             "left": "absent", "right": "minimal"},
                    "expected": "changed",
                    "left_files": [],
                    "right_files": ["Ext/ParentConfigurations.bin"],
                }],
            }), encoding="utf-8")
        with mock.patch.object(
                pair_verify, "_sides_with_retry",
                side_effect=fake_sides(
                    {"configuration": {"properties": []},
                     "objects": []})):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "verify-body-work",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_proven")
        self.assertEqual(result["cases"][0]["status"], "changed")
        self.assertEqual(result["ignored"] if "ignored" in result else 0, 0)

    def test_configuration_body_platform_bytes_mismatch(self):
        from xgen.verify import pair as pair_verify

        case_name = "Case_Body"
        case = self.target / case_name
        (case / "left").mkdir(parents=True)
        right_file = case / "right" / "Ext" / "ParentConfigurations.bin"
        right_file.parent.mkdir(parents=True)
        right_file.write_bytes(b"body")
        (self.target / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{
                "name": case_name,
                "property": "Body.ParentConfigurations",
                "body": {"property": "ParentConfigurations",
                         "left": "absent", "right": "minimal"},
                "expected": "changed",
                "left_files": [],
                "right_files": ["Ext/ParentConfigurations.bin"],
            }],
        }), encoding="utf-8")
        report = {"configuration": {"properties": []}, "objects": []}
        base_effect = fake_sides(report)

        def altered_bytes(*args, **kwargs):
            result = base_effect(*args, **kwargs)
            work = Path(args[4])
            (work / "right_platform" / "Ext"
             / "ParentConfigurations.bin").write_bytes(b"other")
            return result

        with mock.patch.object(pair_verify, "_sides_with_retry",
                               side_effect=altered_bytes):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "altered-body-work",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_refused")
        self.assertEqual(result["cases"][0]["status"], "error")
        self.assertIn("не подтверждено платформенной выгрузкой",
                      result["cases"][0]["error"])

    def test_configuration_inputs_changed_during_verification_is_refused(self):
        from xgen.verify import pair as pair_verify

        case = self.target / "Case_Race"
        left_file = case / "left" / "Configuration.xml"
        right_file = case / "right" / "Configuration.xml"
        left_file.parent.mkdir(parents=True)
        right_file.parent.mkdir(parents=True)
        left_file.write_text("left", encoding="utf-8")
        right_file.write_text("right", encoding="utf-8")
        (self.target / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": "Case_Race", "property": "X",
                       "expected": "changed"}],
        }), encoding="utf-8")
        report = {"configuration": {
            "state": "changed",
            "properties": [{"name": "X", "state": "Изменено"}],
        }}
        base_effect = fake_sides(report)

        def mutating(*args, **kwargs):
            result = base_effect(*args, **kwargs)
            left_file.write_text("changed-during-check", encoding="utf-8")
            return result

        with mock.patch.object(pair_verify, "_sides_with_retry",
                               side_effect=mutating):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "race-work",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_refused")
        self.assertIn("изменены во время проверки",
                      result["evidence"]["error"])
        self.assertGreaterEqual(result["errors"], 1)
        manifest.verify_files(self.target, {"files": result["files"]})

    def test_configuration_inputs_changed_during_snapshot_is_refused(self):
        from xgen.verify import pair as pair_verify

        case = self.target / "Case_LateRace"
        left_file = case / "left" / "Configuration.xml"
        right_file = case / "right" / "Configuration.xml"
        left_file.parent.mkdir(parents=True)
        right_file.parent.mkdir(parents=True)
        left_file.write_text("left", encoding="utf-8")
        right_file.write_text("right", encoding="utf-8")
        (self.target / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": "Case_LateRace", "property": "X",
                       "expected": "changed"}],
        }), encoding="utf-8")
        report = {"configuration": {
            "state": "changed",
            "properties": [{"name": "X", "state": "Изменено"}],
        }}
        real_collect = manifest.collect_files
        calls = {"count": 0}

        def collecting(set_dir, exclude=("manifest.json",)):
            result = real_collect(set_dir, exclude)
            calls["count"] += 1
            if calls["count"] == 1:
                right_file.write_text("changed-during-collect",
                                      encoding="utf-8")
            return result

        with mock.patch.object(pair_verify, "_sides_with_retry",
                               side_effect=fake_sides(report)), \
                mock.patch("xgen.proof.manifest.collect_files",
                           side_effect=collecting):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "late-race-work",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_refused")
        self.assertIn("при сборе файлов", result["evidence"]["error"])
        manifest.verify_files(self.target, {"files": result["files"]})

    def test_configuration_changed_after_verifier_is_refused(self):
        config_root = self.target / "Configuration"
        case = config_root / "Case_Changed"
        left_file = case / "left" / "Configuration.xml"
        right_file = case / "right" / "Configuration.xml"
        left_file.parent.mkdir(parents=True)
        right_file.parent.mkdir(parents=True)
        left_file.write_text("left", encoding="utf-8")
        right_file.write_text("right", encoding="utf-8")
        (config_root / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": "Case_Changed", "property": "X",
                       "expected": "changed"}],
        }), encoding="utf-8")
        snapshot = manifest.collect_files(config_root)

        def verifier(*args, **kwargs):
            left_file.write_text("changed-after-check", encoding="utf-8")
            return {
                "evidence": {"status": "platform_proven"},
                "objects": 1, "excluded": 0, "cases": [],
                "errors": 0, "normalized": 0,
                "inputs_sha256": "inputs", "configuration_cf": {"files": []},
                "files": snapshot,
            }

        with mock.patch("xgen.verify.pair.verify_matrix",
                        return_value=main_result()), \
                mock.patch("xgen.verify.pair.verify_configuration_pairs",
                           side_effect=verifier):
            code = verify_set.run(
                args(self.work), self.target, pair_mode=True,
                configuration_dir=config_root)
        self.assertEqual(code, 2)
        document = manifest.read(self.target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")
        self.assertEqual(
            document["configuration"]["evidence"]["status"],
            "platform_refused")
        self.assertEqual(document["configuration"]["files"], snapshot)
        self.assertIn("изменён файл", document["configuration"]["error"])

    def test_changed_configuration_after_explicit_verifier_is_refused(self):
        case_name = "Case_Explicit"
        case = self.target / case_name
        left_file = case / "left" / "Configuration.xml"
        right_file = case / "right" / "Configuration.xml"
        left_file.parent.mkdir(parents=True)
        right_file.parent.mkdir(parents=True)
        left_file.write_text("left", encoding="utf-8")
        right_file.write_text("right", encoding="utf-8")
        (self.target / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": case_name, "property": "X",
                       "expected": "changed"}],
        }), encoding="utf-8")
        snapshot = manifest.collect_files(self.target)

        def verifier(*args, **kwargs):
            left_file.write_text("changed-after-check", encoding="utf-8")
            return {
                "evidence": {"status": "platform_proven"},
                "objects": 1, "excluded": 0, "cases": [],
                "errors": 0, "normalized": 0,
                "inputs_sha256": "inputs", "configuration_cf": {"files": []},
                "files": snapshot,
            }

        with mock.patch("xgen.verify.pair.verify_configuration_pairs",
                        side_effect=verifier):
            code = verify_set.run_configuration_pairs(
                args(self.work), self.target)
        self.assertEqual(code, 2)
        document = manifest.read(self.target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")
        self.assertIn("изменён файл", document["evidence"]["refusal"])

    def test_cli_verify_pairs_combined_and_plain_sets(self):
        import contextlib
        import io

        from xgen import cli
        from xgen.verify import pair as pair_verify

        target = self.root / "combined"
        config_root = target / "Configuration"
        case = config_root / "Case_Combined"
        left_file = case / "left" / "Configuration.xml"
        right_file = case / "right" / "Configuration.xml"
        left_file.parent.mkdir(parents=True)
        right_file.parent.mkdir(parents=True)
        left_file.write_text("left", encoding="utf-8")
        right_file.write_text("right", encoding="utf-8")
        (config_root / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": "Case_Combined", "property": "X",
                       "expected": "changed"}],
        }), encoding="utf-8")
        report = {"configuration": {
            "state": "changed",
            "properties": [{"name": "X", "state": "Изменено"}],
        }}
        argv = [
            "verify", "pairs", "--set", str(target),
            "--version", "8.3.27.2170", "--xml-version", "2.20",
            "--ibcmd", "ib", "--designer", "designer",
            "--work", str(self.root / "combined-work")]
        with mock.patch("xgen.verify.pair.verify_matrix",
                        return_value=main_result()), \
                mock.patch.object(pair_verify, "_sides_with_retry",
                                  side_effect=fake_sides(report)), \
                contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(argv)
        self.assertEqual(code, 0)
        document = manifest.read(target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_proven")
        self.assertIn("configuration", document)
        self.assertTrue(document["configuration"]["inputs_sha256"])
        manifest.verify_files(target, document)
        left_file.write_text("tampered", encoding="utf-8")
        with self.assertRaises(ValueError):
            manifest.verify_files(target, document)

        plain = self.root / "plain"
        plain.mkdir()
        (plain / "pairs.json").write_text("{}", encoding="utf-8")
        argv_plain = [
            "verify", "pairs", "--set", str(plain),
            "--version", "8.3.27.2170", "--xml-version", "2.20",
            "--ibcmd", "ib", "--designer", "designer",
            "--work", str(self.root / "plain-work")]
        with mock.patch("xgen.verify.pair.verify_matrix",
                        return_value=main_result()), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(argv_plain), 0)
        plain_doc = manifest.read(plain / "manifest.json")
        self.assertEqual(plain_doc["evidence"]["status"], "platform_proven")
        self.assertNotIn("configuration", plain_doc)

        missing = self.root / "missing-config"
        (missing / "Configuration").mkdir(parents=True)
        (missing / "pairs.json").write_text("{}", encoding="utf-8")
        argv_missing = [
            "verify", "pairs", "--set", str(missing),
            "--version", "8.3.27.2170", "--xml-version", "2.20",
            "--ibcmd", "ib", "--designer", "designer",
            "--work", str(self.root / "missing-work")]
        with mock.patch("xgen.verify.pair.verify_matrix",
                        return_value=main_result()), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(argv_missing), 2)
        missing_doc = manifest.read(missing / "manifest.json")
        self.assertNotEqual(missing_doc["evidence"]["status"],
                            "platform_proven")

    def test_explicit_configuration_manifest_files_and_digests(self):
        case = self.target / "Case_Files"
        left_file = case / "left" / "Configuration.xml"
        right_file = case / "right" / "Configuration.xml"
        left_file.parent.mkdir(parents=True)
        right_file.parent.mkdir(parents=True)
        left_file.write_text("left", encoding="utf-8")
        right_file.write_text("right", encoding="utf-8")
        (self.target / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": "Case_Files", "property": "X",
                       "expected": "changed"}],
        }), encoding="utf-8")
        report = {"configuration": {
            "state": "changed",
            "properties": [{"name": "X", "state": "Изменено"}],
        }}
        from xgen.verify import pair as pair_verify

        with mock.patch.object(pair_verify, "_sides_with_retry",
                               side_effect=fake_sides(report)):
            code = verify_set.run_configuration_pairs(
                args(self.work), self.target)
        self.assertEqual(code, 0)
        document = manifest.read(self.target / "manifest.json")
        paths = {item["path"] for item in document["files"]}
        self.assertIn("pairs.json", paths)
        self.assertIn("Case_Files/left/Configuration.xml", paths)
        self.assertIn("Case_Files/right.cf", paths)
        self.assertTrue(document["inputs_sha256"])
        self.assertEqual(
            {item["path"] for item in document["configuration_cf"]["files"]},
            {"Case_Files/left.cf", "Case_Files/right.cf"})
        manifest.verify_files(self.target, document)
        from xgen import cli
        with mock.patch("sys.stdout"):
            self.assertEqual(cli.main([
                "verify", "manifest", "--set", str(self.target)]), 0)
        original_left = left_file.read_bytes()
        left_file.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            manifest.verify_files(self.target, document)
        left_file.write_bytes(original_left)
        manifest.verify_files(self.target, document)
        (case / "right.cf").unlink()
        with self.assertRaises(ValueError):
            manifest.verify_files(self.target, document)

    def test_nested_configuration_manifest_files_are_verified(self):
        config_root = self.target / "Configuration"
        case = config_root / "Case_Nested"
        left_file = case / "left" / "Configuration.xml"
        right_file = case / "right" / "Configuration.xml"
        left_file.parent.mkdir(parents=True)
        right_file.parent.mkdir(parents=True)
        left_file.write_text("left", encoding="utf-8")
        right_file.write_text("right", encoding="utf-8")
        (config_root / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": "Case_Nested", "property": "X",
                       "expected": "changed"}],
        }), encoding="utf-8")
        report = {"configuration": {
            "state": "changed",
            "properties": [{"name": "X", "state": "Изменено"}],
        }}
        from xgen.verify import pair as pair_verify

        with mock.patch("xgen.verify.pair.verify_matrix",
                        return_value=main_result()), \
                mock.patch.object(pair_verify, "_sides_with_retry",
                                  side_effect=fake_sides(report)):
            code = verify_set.run(
                args(self.work), self.target, pair_mode=True,
                configuration_dir=config_root)
        self.assertEqual(code, 0)
        document = manifest.read(self.target / "manifest.json")
        configuration = document["configuration"]
        self.assertEqual(configuration["path"], "Configuration")
        self.assertIn("Case_Nested/left/Configuration.xml",
                      {item["path"] for item in configuration["files"]})
        self.assertTrue(configuration["inputs_sha256"])
        self.assertTrue(configuration["configuration_cf"]["files"])
        manifest.verify_files(self.target, document)
        original = left_file.read_bytes()
        left_file.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            manifest.verify_files(self.target, document)
        left_file.write_bytes(original)
        (case / "right.cf").unlink()
        with self.assertRaises(ValueError):
            manifest.verify_files(self.target, document)


if __name__ == "__main__":
    unittest.main()
