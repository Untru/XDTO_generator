"""Быстрый verifier: импорт и один экспорт без второго круга."""

import tempfile
import unittest
from pathlib import Path

from xgen import generate
from xgen.model import platform, xdto
from xgen.verify import quick


@unittest.skipUnless(platform.candidates(), "платформа 1С не установлена")
class QuickVerify(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = xdto.XDToModel.from_platform_bin(platform.find())

    def test_minimal_configuration_is_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "set"
            generate.build_configuration(root, [], model=self.model)
            document = quick.verify(
                platform.ibcmd(), root, Path(directory) / "work",
                set_name="set", platform_version="test",
                xml_version="2.20", designer_exe=platform.designer())
            self.assertEqual(document["evidence"]["status"],
                             "platform_accepted")
            self.assertEqual(len(document["files"]), 2)
            self.assertIn("single round", document["evidence"]["rounds"])


if __name__ == "__main__":
    unittest.main()
