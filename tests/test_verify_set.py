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

    def write_main(self, target=None, *, config_path=None):
        target = Path(target or self.target)
        for side in ("left", "right"):
            directory = target / side
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / "Configuration.xml"
            if not path.exists():
                path.write_text(side, encoding="utf-8")
        document = {"case": "matrix/pair", "cases": []}
        if config_path is not None:
            document["configuration"] = {"path": config_path}
        (target / "pairs.json").write_text(
            json.dumps(document), encoding="utf-8")
        return document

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
        self.write_main()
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
        self.write_main(self.target, config_path="Configuration")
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
                self.write_main(target, config_path="Configuration")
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
        self.write_main(self.target, config_path="Configuration")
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

    def test_configuration_excluded_case_is_not_an_error(self):
        from xgen.verify import pair as pair_verify

        case = self.target / "Case_1"
        (case / "left").mkdir(parents=True)
        (case / "right").mkdir(parents=True)
        (self.target / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "objects": 1,
            "excluded": [{"name": "Case_X", "property": "P",
                          "error": "пустая дельта"}],
            "cases": [
                {"name": "Case_1", "property": "P", "expected": "changed"},
                {"name": "Case_X", "property": "P", "error": "пустая дельта"},
            ],
        }), encoding="utf-8")
        report = {"configuration": {
            "state": "changed",
            "properties": [{"name": "P", "state": "Изменено"}],
        }}
        with mock.patch.object(pair_verify, "_sides_with_retry",
                               side_effect=fake_sides(report)):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "excluded-work",
                platform_version="8.3.27.2170", xml_version="2.20",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_proven")
        self.assertEqual(result["errors"], 0)
        self.assertEqual(result["objects"], 1)
        self.assertEqual(result["excluded"], 1)
        self.assertEqual([item["name"] for item in result["cases"]],
                         ["Case_1"])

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
        from xgen.verify import pair as pair_verify

        report = {"configuration": {
            "state": "changed",
            "properties": [{"name": "X", "state": "Изменено"}],
        }}
        real_snapshot = pair_verify._configuration_snapshot
        calls = {"count": 0}

        def snapshot(set_dir):
            calls["count"] += 1
            if calls["count"] == 1:
                right_file.write_text("changed-during-collect",
                                      encoding="utf-8")
            return real_snapshot(set_dir)

        with mock.patch.object(pair_verify, "_sides_with_retry",
                               side_effect=fake_sides(report)), \
                mock.patch.object(pair_verify, "_configuration_snapshot",
                                  side_effect=snapshot):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "late-race-work",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_refused")
        self.assertIn("изменены во время проверки",
                      result["evidence"]["error"])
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
        self.write_main(self.target, config_path="Configuration")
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
        self.write_main(target, config_path="Configuration")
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
        self.write_main(plain)
        (plain / "Configuration").mkdir()
        (plain / "Configuration" / "stale.txt").write_text(
            "stale", encoding="utf-8")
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
        self.assertNotIn(
            "Configuration/stale.txt",
            {item["path"] for item in plain_doc["files"]})

        missing = self.root / "missing-config"
        missing.mkdir()
        (missing / "pairs.json").write_text(json.dumps({
            "case": "matrix/pair", "cases": [],
            "configuration": {"path": "Configuration"},
        }), encoding="utf-8")
        argv_missing = [
            "verify", "pairs", "--set", str(missing),
            "--version", "8.3.27.2170", "--xml-version", "2.20",
            "--ibcmd", "ib", "--designer", "designer",
            "--work", str(self.root / "missing-work")]
        with mock.patch("xgen.verify.pair.verify_matrix") as verify_matrix, \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(argv_missing), 2)
        verify_matrix.assert_not_called()
        missing_doc = manifest.read(missing / "manifest.json")
        self.assertEqual(missing_doc["evidence"]["status"],
                         "platform_refused")
        self.assertEqual(
            missing_doc["configuration"]["evidence"]["status"],
            "platform_refused")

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

    def write_configuration_index(self, config_root, case_name="Case_1",
                                  property_name="X",
                                  expected="changed"):
        config_root = Path(config_root)
        case_dir = config_root / case_name
        for side in ("left", "right"):
            directory = case_dir / side
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "Configuration.xml").write_text(
                side, encoding="utf-8")
        case = {"name": case_name, "property": property_name,
                "expected": expected}
        document = {
            "case": "configuration/pair",
            "objects": 1,
            "cases": [case],
            "excluded": [],
        }
        (config_root / "pairs.json").write_text(
            json.dumps(document), encoding="utf-8")
        return case_dir, case, document

    def test_main_matrix_inputs_changed_during_configuration_are_refused(self):
        mutations = (
            ("pairs", lambda target: (
                target / "pairs.json").write_text(
                    json.dumps({
                        "case": "matrix/pair", "cases": [],
                        "configuration": {"path": "Configuration"},
                    }) + "\n", encoding="utf-8")),
            ("left", lambda target: (
                target / "left" / "Configuration.xml").write_text(
                    "changed", encoding="utf-8")),
            ("new", lambda target: (
                target / "left" / "New.xml").write_text(
                    "new", encoding="utf-8")),
        )
        for label, mutate in mutations:
            with self.subTest(label=label):
                target = self.root / ("main-race-" + label)
                config_root = target / "Configuration"
                self.write_main(target, config_path="Configuration")
                self.write_configuration_index(config_root, "Case_Race")
                result = {
                    "evidence": {"status": "platform_proven"},
                    "objects": 1, "excluded": 0, "cases": [],
                    "errors": 0, "normalized": 0,
                    "inputs_sha256": "inputs",
                    "configuration_cf": {"files": []},
                    "files": [],
                }

                def verifier(*a, **k):
                    mutate(target)
                    return result

                with mock.patch("xgen.verify.pair.verify_matrix",
                                return_value=main_result()), \
                        mock.patch(
                            "xgen.verify.pair.verify_configuration_pairs",
                            side_effect=verifier):
                    code = verify_set.run(
                        args(self.root / ("main-race-work-" + label)),
                        target, pair_mode=True,
                        configuration_dir=config_root)
                self.assertEqual(code, 2)
                document = manifest.read(target / "manifest.json")
                self.assertEqual(document["evidence"]["status"],
                                 "platform_refused")
                self.assertEqual(
                    document["evidence"]["components"]["pair_matrix"],
                    "platform_refused")
                self.assertIn("основной матрицы",
                              document["evidence"]["refusal"])
                self.assertTrue(document["inputs_sha256"])
                self.assertTrue(document["files"])

    def test_main_matrix_output_change_during_configuration_is_refused(self):
        target = self.root / "main-output-race"
        config_root = target / "Configuration"
        self.write_main(target, config_path="Configuration")
        self.write_configuration_index(config_root, "Case_Output")

        def fake_matrix(*a, **k):
            (target / "left.cf").write_bytes(b"left-cf")
            return main_result()

        def verifier(*a, **k):
            (target / "left.cf").write_bytes(b"tampered")
            return {
                "evidence": {"status": "platform_proven"},
                "objects": 1, "excluded": 0, "cases": [],
                "errors": 0, "normalized": 0,
                "inputs_sha256": "inputs",
                "configuration_cf": {"files": []},
                "files": [],
            }

        with mock.patch("xgen.verify.pair.verify_matrix",
                        side_effect=fake_matrix), \
                mock.patch("xgen.verify.pair.verify_configuration_pairs",
                           side_effect=verifier):
            code = verify_set.run(
                args(self.root / "main-output-work"), target,
                pair_mode=True, configuration_dir=config_root)
        self.assertEqual(code, 2)
        document = manifest.read(target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")
        self.assertIn("файлы основной матрицы изменены",
                      document["evidence"]["refusal"])

    def test_combined_manifest_main_files_and_declaration_match(self):
        from xgen.verify import pair as pair_verify

        target = self.root / "combined-files"
        config_root = target / "Configuration"
        self.write_main(target, config_path="Configuration")
        _, case, nested = self.write_configuration_index(
            config_root, "Case_Combined", "X")
        top = json.loads((target / "pairs.json").read_text(encoding="utf-8"))
        top["configuration"].update({
            "objects": nested["objects"],
            "excluded": nested["excluded"],
            "cases": nested["cases"],
        })
        (target / "pairs.json").write_text(
            json.dumps(top), encoding="utf-8")
        report = {"configuration": {
            "state": "changed",
            "properties": [{"name": "X", "state": "Изменено"}],
        }}
        with mock.patch("xgen.verify.pair.verify_matrix",
                        return_value=main_result()), \
                mock.patch.object(pair_verify, "_sides_with_retry",
                                  side_effect=fake_sides(report)):
            code = verify_set.run(
                args(self.root / "combined-files-work"), target,
                pair_mode=True, configuration_dir=config_root)
        self.assertEqual(code, 0)
        document = manifest.read(target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_proven")
        paths = {item["path"] for item in document["files"]}
        self.assertIn("pairs.json", paths)
        self.assertIn("left/Configuration.xml", paths)
        self.assertIn("right/Configuration.xml", paths)
        self.assertFalse(any(path.startswith("Configuration/")
                             for path in paths))
        self.assertTrue(document["inputs_sha256"])
        self.assertEqual(document["configuration"]["objects"],
                         nested["objects"])
        manifest.verify_files(target, document)
        left = target / "left" / "Configuration.xml"
        original = left.read_bytes()
        left.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            manifest.verify_files(target, document)
        left.write_bytes(original)
        manifest.verify_files(target, document)

    def test_configuration_index_rejects_unsafe_names_and_paths(self):
        from xgen.verify import pair as pair_verify

        outside = self.root / "unsafe-outside"
        outside.write_text("keep", encoding="utf-8")
        work = self.root / "unsafe-work"
        work.mkdir()
        (work / "sentinel").write_text("keep", encoding="utf-8")
        invalid_documents = [
            {"case": "configuration/pair", "cases": [
                {"name": "../outside", "property": "X"}]},
            {"case": "configuration/pair", "cases": [
                {"name": str(self.root / "outside"), "property": "X"}]},
            {"case": "configuration/pair", "cases": [
                {"name": "Bad/Name", "property": "X"}]},
            {"case": "configuration/pair", "cases": [
                {"name": "Bad\\Name", "property": "X"}]},
            {"case": "configuration/pair", "cases": [
                {"name": "..", "property": "X"}]},
            {"case": "configuration/pair", "cases": [
                {"name": ".", "property": "X"}]},
            {"case": "configuration/pair", "cases": [
                {"name": "Dup", "property": "X"},
                {"name": "Dup", "property": "Y"}]},
            {"case": "configuration/pair", "cases": [
                {"name": "Case_1", "left": "../outside/left"}]},
            {"case": "configuration/pair", "cases": [
                {"name": "Case_1", "left": "Other/left"}]},
            {"case": "configuration/pair", "cases": [
                {"name": "Case_1",
                 "right": "Case_1/../../outside/right"}]},
            {"case": "configuration/pair", "cases": [
                {"name": "Case_1", "left_files": ["../secret"]}]},
            {"case": "configuration/pair", "cases": ["not-a-case"]},
        ]
        for index, document in enumerate(invalid_documents):
            with self.subTest(index=index):
                set_dir = self.root / ("unsafe-%d" % index)
                set_dir.mkdir()
                (set_dir / "pairs.json").write_text(
                    json.dumps(document), encoding="utf-8")
                with mock.patch.object(pair_verify, "_sides_with_retry") as sides:
                    with self.assertRaises(pair_verify.PairVerifyError):
                        pair_verify.verify_configuration_pairs(
                            Path("ib"), Path("designer"), set_dir, work,
                            platform_version="8.5.1.1150",
                            xml_version="2.21", report_type="Brief")
                sides.assert_not_called()
                self.assertTrue((work / "sentinel").is_file())
                self.assertTrue(outside.is_file())

    def test_cli_rejects_unsafe_configuration_index_before_work_cleanup(self):
        import contextlib
        import io

        from xgen import cli

        target = self.root / "unsafe-cli"
        target.mkdir()
        (target / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": "../escape", "property": "X"}],
        }), encoding="utf-8")
        work = self.root / "unsafe-cli-work"
        work.mkdir()
        (work / "sentinel").write_text("keep", encoding="utf-8")
        argv = [
            "verify", "pairs", "--set", str(target),
            "--version", "8.3.27.2170", "--xml-version", "2.20",
            "--ibcmd", "ib", "--designer", "designer",
            "--work", str(work)]
        with mock.patch("xgen.verify.pair._sides_with_retry") as sides, \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(argv)
        self.assertEqual(code, 2)
        sides.assert_not_called()
        self.assertTrue((work / "sentinel").is_file())
        self.assertFalse((self.root / "escape").exists())
        document = manifest.read(target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")

    def test_cli_declared_configuration_path_errors_are_refused(self):
        import contextlib
        import io

        from xgen import cli

        cases = (
            ("missing", "Configuration"),
            ("relative", "../Configuration"),
            ("absolute", str(self.root / "Configuration")),
        )
        for label, path in cases:
            with self.subTest(label=label):
                target = self.root / ("declared-" + label)
                target.mkdir()
                (target / "pairs.json").write_text(json.dumps({
                    "case": "matrix/pair", "cases": [],
                    "configuration": {"path": path},
                }), encoding="utf-8")
                argv = [
                    "verify", "pairs", "--set", str(target),
                    "--version", "8.3.27.2170", "--xml-version", "2.20",
                    "--ibcmd", "ib", "--designer", "designer",
                    "--work", str(self.root / ("declared-work-" + label))]
                with mock.patch("xgen.verify.pair.verify_matrix") as matrix, \
                        mock.patch(
                            "xgen.verify.pair.verify_configuration_pairs"
                        ) as config, \
                        contextlib.redirect_stdout(io.StringIO()), \
                        contextlib.redirect_stderr(io.StringIO()):
                    code = cli.main(argv)
                self.assertEqual(code, 2)
                matrix.assert_not_called()
                config.assert_not_called()
                document = manifest.read(target / "manifest.json")
                self.assertEqual(document["evidence"]["status"],
                                 "platform_refused")

    def test_explicit_configuration_dir_must_match_declaration(self):
        target = self.root / "explicit-config"
        config_root = target / "Configuration"
        self.write_main(target)
        self.write_configuration_index(config_root, "Case_Explicit")
        with mock.patch("xgen.verify.pair.verify_matrix") as matrix:
            code = verify_set.run(
                args(self.root / "explicit-work-1"), target,
                pair_mode=True, configuration_dir=config_root)
        self.assertEqual(code, 2)
        matrix.assert_not_called()
        document = manifest.read(target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")

        self.write_main(target, config_path="Configuration")
        other = self.root / "other-config"
        self.write_configuration_index(other, "Case_Explicit")
        with mock.patch("xgen.verify.pair.verify_matrix") as matrix:
            code = verify_set.run(
                args(self.root / "explicit-work-2"), target,
                pair_mode=True, configuration_dir=other)
        self.assertEqual(code, 2)
        matrix.assert_not_called()
        document = manifest.read(target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")
        self.assertIn("не совпадает", document["configuration"]["error"])

    def test_configuration_declaration_cases_must_match_nested_index(self):
        target = self.root / "declaration-mismatch"
        config_root = target / "Configuration"
        self.write_main(target, config_path="Configuration")
        self.write_configuration_index(
            config_root, "Case_Actual", "X")
        top = json.loads((target / "pairs.json").read_text(encoding="utf-8"))
        top["configuration"]["cases"] = [
            {"name": "Case_Other", "property": "Y",
             "expected": "changed"}]
        (target / "pairs.json").write_text(
            json.dumps(top), encoding="utf-8")
        with mock.patch("xgen.verify.pair.verify_matrix") as matrix, \
                mock.patch("xgen.verify.pair.verify_configuration_pairs") \
                as config:
            code = verify_set.run(
                args(self.root / "declaration-work"), target,
                pair_mode=True, configuration_dir=config_root)
        self.assertEqual(code, 2)
        matrix.assert_not_called()
        config.assert_not_called()
        document = manifest.read(target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")
        self.assertEqual(document["configuration"]["evidence"]["status"],
                         "platform_refused")
        self.assertIn("перечень кейсов Configuration",
                      document["configuration"]["error"])

    def test_configuration_missing_artifacts_in_snapshot_is_refused(self):
        from xgen.verify import pair as pair_verify

        _, case, _ = self.write_configuration_index(
            self.target, "Case_Lost", "X")
        report = {"configuration": {
            "state": "changed",
            "properties": [{"name": "X", "state": "Изменено"}],
        }}
        real_case = pair_verify._verify_configuration_case

        def wipe_artifacts(ibcmd, designer, set_dir, item, work, **kwargs):
            entry = real_case(
                ibcmd, designer, set_dir, item, work, **kwargs)
            case_dir = Path(set_dir) / item["name"]
            for name in ("left.cf", "right.cf", "compare.json",
                         "normalization.json"):
                path = case_dir / name
                if path.exists():
                    path.unlink()
            for side in ("left", "right"):
                path = case_dir / ("%s_platform" % side)
                if path.exists():
                    shutil.rmtree(path)
            return entry

        with mock.patch.object(pair_verify, "_sides_with_retry",
                               side_effect=fake_sides(report)), \
                mock.patch.object(pair_verify, "_verify_configuration_case",
                                  side_effect=wipe_artifacts):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "lost-artifacts-work",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_refused")
        self.assertIn("нет артефактов проверки Configuration",
                      result["evidence"]["error"])
        self.assertGreaterEqual(result["errors"], 1)

    def test_configuration_replaced_after_verifier_returns_is_refused(self):
        from xgen.verify import pair as pair_verify

        report = {"configuration": {
            "state": "changed",
            "properties": [{"name": "X", "state": "Изменено"}],
        }}
        real_verify = pair_verify.verify_configuration_pairs
        for standalone in (False, True):
            with self.subTest(standalone=standalone):
                target = self.root / ("replace-after-%s"
                                      % ("config" if standalone else "pair"))
                target.mkdir()
                config_root = (target if standalone
                               else target / "Configuration")
                self.write_configuration_index(config_root, "Case_Keep", "X")
                if not standalone:
                    self.write_main(target, config_path="Configuration")

                def replace_after(*a, **k):
                    result = real_verify(*a, **k)
                    case_dir = config_root / "Case_Keep"
                    for name in ("left.cf", "right.cf", "compare.json",
                                 "normalization.json"):
                        path = case_dir / name
                        if path.exists():
                            path.unlink()
                    for side in ("left", "right"):
                        path = case_dir / ("%s_platform" % side)
                        if path.exists():
                            shutil.rmtree(path)
                    return result

                with mock.patch.object(pair_verify, "_sides_with_retry",
                                       side_effect=fake_sides(report)), \
                        mock.patch.object(pair_verify,
                                          "verify_configuration_pairs",
                                          side_effect=replace_after):
                    if standalone:
                        code = verify_set.run_configuration_pairs(
                            args(self.root / "replace-standalone-work"),
                            target)
                    else:
                        with mock.patch(
                                "xgen.verify.pair.verify_matrix",
                                return_value=main_result()):
                            code = verify_set.run(
                                args(self.root / "replace-combined-work"),
                                target, pair_mode=True,
                                configuration_dir=config_root)
                self.assertEqual(code, 2)
                document = manifest.read(target / "manifest.json")
                self.assertEqual(document["evidence"]["status"],
                                 "platform_refused")
                self.assertTrue((config_root / "Case_Keep" / "left"
                                 / "Configuration.xml").is_file())
                self.assertIn(
                    "нет файла",
                    document["evidence"].get("refusal", "")
                    or document.get("configuration", {}).get("error", ""))

    def test_cli_verify_pairs_forwards_language(self):
        import contextlib
        import io

        from xgen import cli

        config_result = {
            "evidence": {"status": "platform_proven"},
            "objects": 1, "excluded": 0,
            "cases": [{"name": "Case_Lang", "status": "changed"}],
            "errors": 0, "normalized": 0,
            "inputs_sha256": "inputs",
            "configuration_cf": {"files": []},
            "files": [],
        }
        for language in ("en", None):
            with self.subTest(language=language):
                target = self.root / ("language-%s" % (language or "default"))
                config_root = target / "Configuration"
                self.write_main(target, config_path="Configuration")
                self.write_configuration_index(config_root, "Case_Lang", "X")
                argv = [
                    "verify", "pairs", "--set", str(target),
                    "--version", "8.3.27.2170", "--xml-version", "2.20",
                    "--ibcmd", "ib", "--designer", "designer",
                    "--work", str(self.root / ("language-work-%s"
                                               % (language or "default")))]
                if language:
                    argv.extend(["--language", language])
                with mock.patch("xgen.verify.pair.verify_matrix",
                                return_value=main_result()) as matrix, \
                        mock.patch(
                            "xgen.verify.pair.verify_configuration_pairs",
                            return_value=config_result) as config, \
                        contextlib.redirect_stdout(io.StringIO()):
                    code = cli.main(argv)
                self.assertEqual(code, 0)
                self.assertEqual(
                    matrix.call_args.kwargs.get("language"), language)
                self.assertEqual(
                    config.call_args.kwargs.get("language"), language)

        standalone = self.root / "language-standalone"
        self.write_configuration_index(standalone, "Case_Lang", "X")
        with mock.patch(
                "xgen.verify.pair.verify_configuration_pairs",
                return_value=config_result) as config, \
                contextlib.redirect_stdout(io.StringIO()):
            code = cli.main([
                "verify", "pairs", "--set", str(standalone),
                "--version", "8.3.27.2170", "--xml-version", "2.20",
                "--ibcmd", "ib", "--designer", "designer",
                "--language", "en",
                "--work", str(self.root / "language-standalone-work")])
        self.assertEqual(code, 0)
        self.assertEqual(config.call_args.kwargs.get("language"), "en")

    def make_dir_link(self, link, target):
        import os
        import subprocess

        link = Path(link)
        target = Path(target)
        if os.name == "nt":
            result = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(target)],
                capture_output=True, text=True)
            if result.returncode != 0:
                self.skipTest("junction недоступен: %s"
                              % (result.stderr or result.stdout).strip())
        else:
            try:
                os.symlink(target, link, target_is_directory=True)
            except OSError as error:
                self.skipTest("symlink недоступен: %s" % error)

    def test_manifest_link_outside_set_is_not_written(self):
        outside = self.root / "manifest-outside"
        outside.mkdir()
        refusal = self.root / "manifest-link-refusal"
        refusal.mkdir()
        (refusal / "pairs.json").write_text(json.dumps({
            "case": "matrix/pair", "cases": [],
            "configuration": {"path": "Configuration"},
        }), encoding="utf-8")
        self.make_dir_link(refusal / "manifest.json", outside)
        code = verify_set.run(
            args(self.root / "manifest-link-work-1"), refusal,
            pair_mode=True, configuration_dir=refusal / "Configuration")
        self.assertEqual(code, 2)
        self.assertEqual(list(outside.iterdir()), [])

        success = self.root / "manifest-link-success"
        success.mkdir()
        self.write_main(success)
        self.make_dir_link(success / "manifest.json", outside)
        with mock.patch("xgen.verify.pair.verify_matrix",
                        return_value=main_result()):
            code = verify_set.run(
                args(self.root / "manifest-link-work-2"), success,
                pair_mode=True)
        self.assertEqual(code, 2)
        self.assertEqual(list(outside.iterdir()), [])

    def test_compare_report_link_outside_set_is_not_overwritten(self):
        outside = self.root / "report-outside"
        outside.mkdir()
        target = self.root / "report-link"
        target.mkdir()
        self.write_main(target)
        self.make_dir_link(target / "compare.report.txt", outside)
        work = self.root / "report-link-work"

        def fake_matrix(ibcmd, designer, set_dir, work_dir, **kwargs):
            work_dir = Path(work_dir)
            work_dir.mkdir(parents=True, exist_ok=True)
            (work_dir / "compare.report.txt").write_text(
                "report", encoding="utf-8")
            return main_result()

        with mock.patch("xgen.verify.pair.verify_matrix",
                        side_effect=fake_matrix):
            code = verify_set.run(
                args(work), target, pair_mode=True)
        self.assertEqual(code, 2)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertTrue((work / "compare.report.txt").is_file())

    def test_nested_index_replaced_before_configuration_verify_is_refused(self):
        from xgen.verify import pair as pair_verify

        target = self.root / "declaration-race"
        config_root = target / "Configuration"
        self.write_configuration_index(config_root, "Case_Old", "Vendor")
        nested = json.loads(
            (config_root / "pairs.json").read_text(encoding="utf-8"))
        top = self.write_main(target, config_path="Configuration")
        top["configuration"].update({
            "objects": nested["objects"],
            "excluded": nested["excluded"],
            "cases": nested["cases"],
        })
        (target / "pairs.json").write_text(
            json.dumps(top), encoding="utf-8")

        def replace_index(*a, **k):
            self.write_configuration_index(
                config_root, "Case_New", "Comment")
            return main_result()

        with mock.patch("xgen.verify.pair.verify_matrix",
                        side_effect=replace_index), \
                mock.patch.object(pair_verify, "_sides_with_retry") as sides:
            code = verify_set.run(
                args(self.root / "declaration-race-work"), target,
                pair_mode=True, configuration_dir=config_root)
        self.assertEqual(code, 2)
        sides.assert_not_called()
        document = manifest.read(target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")
        self.assertEqual(document["configuration"]["evidence"]["status"],
                         "platform_refused")
        self.assertIn("перечень кейсов Configuration",
                      document["configuration"]["error"])

    def test_configuration_paths_outside_set_via_link_are_refused(self):
        from xgen.verify import pair as pair_verify

        target = self.root / "link-config"
        target.mkdir()
        outside = self.root / "outside-config"
        outside.mkdir()
        sentinel = outside / "keep.txt"
        sentinel.write_text("old", encoding="utf-8")
        (outside / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": "Case_1", "property": "X",
                       "expected": "changed"}],
        }), encoding="utf-8")
        self.write_main(target, config_path="Configuration")
        self.make_dir_link(target / "Configuration", outside)
        with mock.patch("xgen.verify.pair.verify_matrix") as matrix, \
                mock.patch.object(pair_verify, "_sides_with_retry") as sides:
            code = verify_set.run(
                args(self.root / "link-config-work"), target,
                pair_mode=True,
                configuration_dir=target / "Configuration")
        self.assertEqual(code, 2)
        matrix.assert_not_called()
        sides.assert_not_called()
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "old")
        document = manifest.read(target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")

        standalone = self.root / "link-standalone"
        standalone.mkdir()
        outside_case = self.root / "outside-case"
        outside_case.mkdir()
        case_sentinel = outside_case / "keep.txt"
        case_sentinel.write_text("keep", encoding="utf-8")
        (standalone / "pairs.json").write_text(json.dumps({
            "case": "configuration/pair",
            "cases": [{"name": "Case_Link", "property": "X",
                       "expected": "changed"}],
        }), encoding="utf-8")
        self.make_dir_link(standalone / "Case_Link", outside_case)
        work = self.root / "link-standalone-work"
        work.mkdir()
        work_sentinel = work / "keep.txt"
        work_sentinel.write_text("keep", encoding="utf-8")
        with mock.patch.object(pair_verify, "_sides_with_retry") as sides:
            with self.assertRaises(pair_verify.PairVerifyError):
                pair_verify.verify_configuration_pairs(
                    Path("ib"), Path("designer"), standalone, work,
                    platform_version="8.5.1.1150", xml_version="2.21",
                    report_type="Brief")
        sides.assert_not_called()
        self.assertEqual(case_sentinel.read_text(encoding="utf-8"), "keep")
        self.assertEqual(work_sentinel.read_text(encoding="utf-8"), "keep")

    def test_configuration_property_case_rejects_extra_report_property(self):
        from xgen.verify import pair as pair_verify

        cases = (
            ("declared", ["Vendor"], True),
            ("localized", ["Поставщик"], True),
            ("extra_exact", ["Vendor", "Comment"], False),
            ("extra_localized", ["Поставщик", "Комментарий"], False),
        )
        for label, names, allowed in cases:
            with self.subTest(label=label):
                target = self.root / ("property-" + label)
                config_root = target / "Configuration"
                self.write_configuration_index(
                    config_root, "Case_Prop", "Vendor")
                report = {"configuration": {
                    "state": "changed",
                    "properties": [
                        {"name": name, "state": "Изменено"}
                        for name in names
                    ],
                }}
                with mock.patch.object(
                        pair_verify, "_sides_with_retry",
                        side_effect=fake_sides(report)):
                    result = pair_verify.verify_configuration_pairs(
                        Path("ib"), Path("designer"), config_root,
                        self.root / ("property-work-" + label),
                        platform_version="8.5.1.1150",
                        xml_version="2.21", report_type="Brief")
                if allowed:
                    self.assertEqual(result["evidence"]["status"],
                                     "platform_proven")
                    self.assertEqual(result["cases"][0]["status"],
                                     "changed")
                else:
                    self.assertEqual(result["evidence"]["status"],
                                     "platform_refused")
                    self.assertEqual(result["cases"][0]["status"], "error")
                    error = result["cases"][0]["error"]
                    self.assertIn("Configuration", error)
                    self.assertTrue(
                        "посторонние" in error or "шире" in error, error)

    def test_cli_verify_manifest_requires_platform_proven_status(self):
        import contextlib
        import io

        from xgen import cli

        for status in ("platform_refused", "platform_normalized"):
            with self.subTest(status=status):
                set_dir = self.root / ("manifest-status-" + status)
                set_dir.mkdir()
                manifest.write(set_dir / "manifest.json", {
                    "schema_version": 1,
                    "evidence": {"status": status},
                    "files": [],
                })
                output = io.StringIO()
                errors = io.StringIO()
                with contextlib.redirect_stdout(output), \
                        contextlib.redirect_stderr(errors):
                    code = cli.main([
                        "verify", "manifest", "--set", str(set_dir)])
                self.assertEqual(code, 1)
                self.assertEqual(output.getvalue(), "")
                self.assertIn("манифест не подтверждён", errors.getvalue())

        proven = self.root / "manifest-status-proven"
        proven.mkdir()
        (proven / "file.xml").write_text("x", encoding="utf-8")
        manifest.write(proven / "manifest.json", {
            "schema_version": 1,
            "evidence": {"status": "platform_proven"},
            "files": manifest.collect_files(proven),
        })
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = cli.main([
                "verify", "manifest", "--set", str(proven)])
        self.assertEqual(code, 0)
        self.assertIn("манифест подтверждён", output.getvalue())

        legacy = self.root / "manifest-status-legacy"
        legacy.mkdir()
        (legacy / "file.xml").write_text("x", encoding="utf-8")
        manifest.write(legacy / "_manifest.json", {
            "files": manifest.collect_files(legacy),
        })
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = cli.main([
                "verify", "manifest", "--set", str(legacy)])
        self.assertEqual(code, 0)
        self.assertIn("манифест подтверждён", output.getvalue())

    def test_exception_in_run_replaces_stale_proven_manifest(self):
        import contextlib
        import io

        from xgen import cli

        target = self.root / "stale-proof-pair"
        target.mkdir()
        self.write_main(target)
        manifest.write(target / "manifest.json", {
            "schema_version": 1,
            "evidence": {"status": "platform_proven"},
            "files": [],
        })
        with mock.patch("xgen.verify.pair.verify_matrix",
                        side_effect=RuntimeError("сбой платформы")):
            code = verify_set.run(
                args(self.root / "stale-proof-pair-work"), target,
                pair_mode=True)
        self.assertEqual(code, 2)
        document = manifest.read(target / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")
        self.assertEqual(document["files"], [])
        self.assertIn("сбой платформы", document["evidence"]["refusal"])
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main([
                "verify", "manifest", "--set", str(target)]), 1)

        plain = self.root / "stale-proof-plain"
        plain.mkdir()
        manifest.write(plain / "manifest.json", {
            "schema_version": 1,
            "evidence": {"status": "platform_proven"},
            "files": [],
        })
        with mock.patch(
                "xgen.verify.round_trip.round_trip",
                side_effect=RuntimeError("сбой round trip")):
            code = verify_set.run(
                args(self.root / "stale-proof-plain-work"), plain)
        self.assertEqual(code, 2)
        document = manifest.read(plain / "manifest.json")
        self.assertEqual(document["evidence"]["status"], "platform_refused")
        self.assertEqual(document["files"], [])
        self.assertIn("сбой round trip",
                      document["evidence"]["refusal"])

    def test_copy_within_rejects_directory_target(self):
        from xgen.proof import manifest as proof_manifest

        base = self.root / "copy-within-base"
        base.mkdir()
        source = self.root / "source-report.txt"
        source.write_text("new", encoding="utf-8")
        target_dir = base / "compare.report.txt"
        target_dir.mkdir()
        with self.assertRaises(ValueError):
            proof_manifest.copy_within(base, source, target_dir)
        self.assertEqual(list(target_dir.iterdir()), [])
        with self.assertRaises(ValueError):
            proof_manifest.write_within(base, target_dir, {"x": 1})
        self.assertEqual(list(target_dir.iterdir()), [])

        outside = self.root / "copy-within-outside"
        outside.mkdir()
        linked_target = base / "linked-target"
        linked_target.mkdir()
        try:
            self.make_dir_link(linked_target / source.name, outside)
        except unittest.SkipTest:
            pass
        else:
            source2 = self.root / "compare.report.txt"
            source2.write_text("new", encoding="utf-8")
            with self.assertRaises(ValueError):
                proof_manifest.copy_within(base, source2, linked_target)
            self.assertEqual(list(outside.iterdir()), [])

        normal = base / "report.txt"
        proof_manifest.copy_within(base, source, normal)
        self.assertEqual(normal.read_text(encoding="utf-8"), "new")
        sub = base / "sub"
        sub.mkdir()
        nested = sub / "report.txt"
        proof_manifest.copy_within(base, source, nested)
        self.assertEqual(nested.read_text(encoding="utf-8"), "new")

    def test_configuration_case_compare_report_directory_is_refused(self):
        from xgen.verify import pair as pair_verify

        config_root = self.root / "report-dir-set"
        config_root.mkdir()
        case_dir, _, _ = self.write_configuration_index(
            config_root, "Case_Report", "X")
        (case_dir / "compare.report.txt").mkdir()
        report = {"configuration": {
            "state": "changed",
            "properties": [{"name": "X", "state": "Изменено"}],
        }}
        base_effect = fake_sides(report)

        def with_report(ibcmd, designer, left, right, work, **kwargs):
            result = base_effect(
                ibcmd, designer, left, right, work, **kwargs)
            (Path(work) / "compare.report.txt").write_text(
                "report", encoding="utf-8")
            return result

        with mock.patch.object(pair_verify, "_sides_with_retry",
                               side_effect=with_report):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), config_root,
                self.root / "report-dir-work",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_refused")
        self.assertEqual(result["cases"][0]["status"], "error")
        self.assertIn("каталог", result["cases"][0]["error"])
        self.assertEqual(list((case_dir / "compare.report.txt").iterdir()),
                         [])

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
        self.write_main(self.target, config_path="Configuration")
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
