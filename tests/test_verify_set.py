"""`--verify`: манифест внутрь набора, рабочая уборка, отказ не скрыт."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from xgen.commands import verify_set
from xgen.proof import manifest


def args(work):
    return SimpleNamespace(
        version="8.3.27.2214", xml_version="2.20", work=Path(work),
        keep_work=False, verify_report_type="Full",
        ibcmd=None, designer=None)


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


if __name__ == "__main__":
    unittest.main()
