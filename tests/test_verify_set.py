"""`--verify`: манифест внутрь набора, рабочая уборка, отказ не скрыт."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from xgen.commands import verify_set
from xgen.proof import manifest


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
        (config_root / "pairs.json").write_text("{}", encoding="utf-8")
        main = {
            "evidence": {"status": "platform_proven"},
            "objects": 1,
            "excluded": 0,
            "cf": {},
            "platform": {},
            "normalization": {},
        }
        config = {
            "evidence": {"status": "platform_refused"},
            "objects": 1,
            "excluded": 0,
            "cases": [{"name": "Case_1", "status": "error"}],
            "errors": 1,
            "normalized": 0,
        }
        with mock.patch("xgen.verify.pair.verify_matrix",
                        return_value=main), \
                mock.patch("xgen.verify.pair.verify_configuration_pairs",
                           return_value=config):
            code = verify_set.run(
                args(self.work), self.target, pair_mode=True,
                configuration_dir=config_root)
        self.assertEqual(code, 2)
        document = __import__("json").loads(
            (self.target / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(document["evidence"]["status"], "platform_proven")
        self.assertEqual(
            document["configuration"]["evidence"]["status"],
            "platform_refused")
        self.assertEqual(document["configuration"]["errors"], 1)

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
                               return_value=report):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "verify-work",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_proven")
        self.assertEqual(result["cases"][0]["status"], "changed")
        self.assertTrue((case / "compare.json").is_file())
        self.assertTrue((case / "normalization.json").is_file())
        with mock.patch.object(
                pair_verify, "_sides_with_retry",
                return_value={"configuration": {"properties": []}}):
            failed = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "verify-work-fail",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(failed["evidence"]["status"], "platform_refused")
        self.assertEqual(failed["errors"], 1)
        self.assertEqual(failed["cases"][0]["status"], "error")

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
                return_value={"configuration": {"properties": []},
                              "objects": []}):
            result = pair_verify.verify_configuration_pairs(
                Path("ib"), Path("designer"), self.target,
                self.root / "verify-body-work",
                platform_version="8.5.1.1150", xml_version="2.21",
                report_type="Brief")
        self.assertEqual(result["evidence"]["status"], "platform_proven")
        self.assertEqual(result["cases"][0]["status"], "changed")
        self.assertEqual(result["ignored"] if "ignored" in result else 0, 0)


if __name__ == "__main__":
    unittest.main()
