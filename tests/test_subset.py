"""Изоляция отказов: `subset` вырезает объекты и их объявления (CRLF/CR)."""

import tempfile
import unittest
from pathlib import Path

from xgen.verify import round_trip

OBJECT = ('<?xml version="1.0" encoding="UTF-8"?>\n'
          '<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses">'
          '<Catalog uuid="11111111-1111-1111-1111-111111111111">'
          '<Name>%s</Name></Catalog></MetaDataObject>\n')

CONFIG = ('<?xml version="1.0" encoding="UTF-8"?>\n'
          '<MetaDataObject><Configuration>'
          '<ChildObjects>\u000d\u000a'
          '\t\t\t<Catalog>A</Catalog>\u000d\u000a'
          '\t\t\t<Catalog>B</Catalog>\u000d\u000a'
          '\t\t\t<Language>Русский</Language>\u000d\u000a'
          '</ChildObjects></Configuration></MetaDataObject>\n')


def make_tree(root: Path, newline: str) -> None:
    (root / "Catalogs").mkdir(parents=True)
    for name in ("A", "B"):
        (root / "Catalogs" / ("%s.xml" % name)).write_text(
            OBJECT % name, encoding="utf-8")
    text = CONFIG.replace("\u000d\u000a", newline)
    (root / "Configuration.xml").write_text("\ufeff" + text, encoding="utf-8")


class Subset(unittest.TestCase):
    def check(self, newline):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "tree"
            source.mkdir()
            make_tree(source, newline)
            target = Path(directory) / "out"
            round_trip.subset(source, "Catalogs", {"A"}, target)
            configuration = (target / "Configuration.xml").read_text(
                encoding="utf-8-sig")
            self.assertIn("<Catalog>A</Catalog>", configuration)
            self.assertNotIn("<Catalog>B</Catalog>", configuration)
            self.assertTrue((target / "Catalogs" / "A.xml").is_file())
            self.assertFalse((target / "Catalogs" / "B.xml").exists())

    def test_crlf_declarations_are_filtered(self):
        self.check("\r\n")

    def test_lf_declarations_are_filtered(self):
        self.check("\n")

    def test_cr_declarations_are_filtered(self):
        self.check("\r")


if __name__ == "__main__":
    unittest.main()
