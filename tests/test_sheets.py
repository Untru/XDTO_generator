"""Макеты: случаи словаря и табличный документ."""

import unittest
import xml.etree.ElementTree as ET

from xgen.bodies import sheets
from xgen.cases import sheets as cases


class Cases(unittest.TestCase):
    def test_cases_are_unique(self):
        names = [case["name"] for case in cases.cases()]
        self.assertEqual(len(names), len(set(names)))
        self.assertGreater(len(names), 150)

    def test_kinds_are_covered(self):
        names = {case["name"] for case in cases.cases()}
        for expected in ("Sheet_LineCellSolid", "Sheet_LineDrawingDashed",
                         "Sheet_ColWeb_AliceBlue", "Sheet_ColWin_ActiveBorder",
                         "Sheet_ColRgb_12AB34", "Sheet_Pattern1", "Sheet_FontAuto",
                         "Sheet_FontWindows", "Sheet_FontAbsolute",
                         "Sheet_FontStyleNormal", "Sheet_ColBackColorAuto"):
            self.assertIn(expected, names)
        self.assertNotIn("Sheet_Font_StyleItem", names)


class Render(unittest.TestCase):
    def test_one_case_has_one_format(self):
        case = next(item for item in cases.cases()
                    if item["name"] == "Sheet_LineCellSolid")
        text = sheets.render([case])
        self.assertEqual(text.count("<format>"), 1)
        self.assertIn("SpreadsheetDocumentCellLineType", text)

    def test_all_cases(self):
        all_cases = cases.cases()
        text = sheets.render(all_cases)
        self.assertEqual(text.count("<format>"), len(all_cases))
        self.assertEqual(text.count("<rowsItem>"), len(all_cases))

    def test_well_formed(self):
        root = ET.fromstring(sheets.render(cases.cases()))
        self.assertEqual(root.tag.split("}")[-1], "document")

    def test_deterministic(self):
        self.assertEqual(sheets.render(cases.cases()),
                         sheets.render(cases.cases()))

    def test_identity_is_stable(self):
        first = [cases.spec(case) for case in cases.cases()[:5]]
        second = [cases.spec(case) for case in cases.cases()[:5]]
        self.assertEqual(first, second)
        self.assertTrue(all(spec["name"].startswith("CommonTemplate_")
                            for spec in first))


if __name__ == "__main__":
    unittest.main()
