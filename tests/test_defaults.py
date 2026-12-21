"""Стандартные ТЧ: JSON-дефолты воспроизводят прежний литеральный блок.

Тест доказывает перенос без потерь: рендер пустышки + JSON даёт ту же
структуру и значения, что и сканированный литеральный блок (golden).
Сравнение нормализовано по пробелам между тегами: форматирование платформа
всё равно переписывает, значимы структура и значения.
"""

import re
import unittest
from pathlib import Path

from xgen import defaults, lint, paths
from xgen.render import template_set

GOLDEN = Path(__file__).parent / "fixtures" / "standard_ts_golden.xml"


def normalize(text: str) -> str:
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r">\s+<", "><", text).strip()


class ChartOfCalculationTypesStandardTabularSections(unittest.TestCase):
    def setUp(self):
        self.data = {
            "chartOfCalculationTypes": {
                "standardTabularSections":
                    defaults.standard_tabular_sections("ChartOfCalculationTypes"),
            }
        }
        self.text = template_set(paths.TEMPLATES).render(
            "ChartOfCalculationTypesStandardTabularSections_template.xml",
            self.data,
        )

    def test_three_sections(self):
        self.assertEqual(self.text.count("<xr:StandardTabularSection "), 3)

    def test_common_defaults_come_from_schema(self):
        # 3 ТЧ × 3 реквизита: у CalculationType заполнение ShowError,
        # у остальных — DontCheck из общей схемы.
        self.assertEqual(self.text.count("<xr:FillChecking>ShowError</xr:FillChecking>"), 3)
        self.assertEqual(self.text.count("<xr:FillChecking>DontCheck</xr:FillChecking>"), 9)
        self.assertEqual(self.text.count("<xr:DataHistory>Use</xr:DataHistory>"), 9)
        self.assertEqual(self.text.count("<xr:MaxValue xsi:nil=\"true\"/>"), 9)

    def test_synonyms_are_data(self):
        self.assertIn("Ведущие виды расчета", self.text)
        self.assertIn("Вытесняющие виды расчета", self.text)
        self.assertIn("Базовые виды расчета", self.text)
        self.assertIn("<v8:lang/>", self.text)

    def test_matches_literal_golden(self):
        expected = normalize(GOLDEN.read_text(encoding="utf-8"))
        self.assertEqual(normalize(self.text), expected)

    def test_templates_have_no_literals(self):
        for name in ("ChartOfCalculationTypesStandardTabularSections_template.xml",
                     "StandardTabularSection_template.xml",
                     "StandardAttribute_template.xml"):
            path = template_set(paths.TEMPLATES).origin[name]
            row = lint.audit_file(path)
            self.assertEqual(row["literals"], 0, (name, row["literal_samples"]))
            self.assertEqual(row["guids"], 0, name)


class SchemaDeltas(unittest.TestCase):
    def test_kind_document_holds_only_deviations(self):
        document = defaults.kind_document("ChartOfCalculationTypes")
        for section in document["standardTabularSections"]:
            for attribute in section["standardAttributes"]:
                # Deviation only: CalculationType = ShowError.
                if attribute["name"] == "CalculationType":
                    self.assertEqual(attribute.get("FillChecking"), "ShowError")
                else:
                    self.assertNotIn("FillChecking", attribute)

    def test_unknown_kind_is_empty_not_fake(self):
        self.assertEqual(defaults.standard_tabular_sections("Nope"), [])


if __name__ == "__main__":
    unittest.main()
