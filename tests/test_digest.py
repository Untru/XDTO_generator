"""Digest матрицы: эталон, стабильность и обнаружение изменений."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from xgen import digest, textio
from xgen.cases import variants
from xgen.model import platform, xdto

VERSION = "8.3.27.2214"
KINDS = ["Catalog", "Document", "InformationRegister",
         "AccumulationRegister", "ChartOfAccounts", "Report",
         "CommonTemplate", "HTTPService", "WebService", "Sequence",
         "DefinedType"]
FIXTURE = Path(__file__).parent / "fixtures" / "matrix_digest.json"


def load_model():
    return xdto.XDToModel.from_platform_bin(platform.find(VERSION))


class Digest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.model = load_model()
        except Exception as error:  # noqa: BLE001 - нет платформы
            raise unittest.SkipTest(str(error))
        cls.document = digest.compute(
            cls.model, KINDS, limit=1, rules=variants.load_rules(),
            platform_version=VERSION, xml_version="2.20")

    def compute(self):
        return digest.compute(
            self.model, KINDS, limit=1, rules=variants.load_rules(),
            platform_version=VERSION, xml_version="2.20")

    def test_matches_fixture(self):
        stored = json.loads(FIXTURE.read_text(encoding="utf-8"))
        report = digest.compare(stored, self.document)
        self.assertTrue(report["ok"], digest.summary_lines(report))

    def test_is_stable(self):
        self.assertEqual(self.compute(), self.document)

    def test_change_is_detected(self):
        stored = json.loads(FIXTURE.read_text(encoding="utf-8"))
        changed = copy.deepcopy(stored)
        name = next(iter(changed["kinds"]["Catalog"]["cases"]))
        changed["kinds"]["Catalog"]["cases"][name] = "0" * 64
        report = digest.compare(changed, self.document)
        self.assertFalse(report["ok"])
        self.assertIn("Catalog", report["kinds"])

    def test_encoded_bytes_match_written(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "A.xml"
            textio.write_xml(path, "<A>\n</A>\n")
            self.assertEqual(path.read_bytes(), textio.encode_xml("<A>\n</A>\n"))


if __name__ == "__main__":
    unittest.main()
