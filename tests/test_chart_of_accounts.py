"""Стандартная ТЧ `ExtDimensionTypes` и скалярные умолчания — в JSON.

Проверяется: шаблон без литералов и GUID; рендер + JSON воспроизводит прежний
разметочный блок и значения; стандартные реквизиты ТЧ берутся из общей схемы.
"""

import re
import unittest
from pathlib import Path

from xgen import defaults, lint, paths
from xgen.render import TemplateSet, det_uuid, template_set

GOLDEN = Path(__file__).parent / "fixtures" / "chart_of_accounts_golden.xml"
TOKEN = re.compile(r"\{\{\{?[^}]+\}?\}\}")
EMPTY_ELEMENT = re.compile(r"<([\w:]+)((?:\s[^<>]*?)?)>\s*</\1>")


def normalize(text: str, strip_tokens: bool = False) -> str:
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if strip_tokens:
        text = TOKEN.sub("", text)
    text = EMPTY_ELEMENT.sub(r"<\1\2/>", text)
    return re.sub(r">\s+<", "><", text).strip()


class ChartOfAccountsTemplate(unittest.TestCase):
    def setUp(self):
        data = {
            "chartOfAccounts": {
                **defaults.kind_properties("ChartOfAccounts"),
                "name": "ПланСчетов1",
                "uuid": det_uuid("ChartOfAccounts", "ПланСчетов1"),
                "standardTabularSections":
                    defaults.standard_tabular_sections("ChartOfAccounts"),
            }
        }
        self.text = template_set(paths.TEMPLATES).render(
            "ChartOfAccounts_template.xml", data)

    def test_no_literals_or_guids(self):
        path = template_set(paths.TEMPLATES).origin["ChartOfAccounts_template.xml"]
        row = lint.audit_file(path)
        self.assertEqual(row["literals"], 0, row["literal_samples"])
        self.assertEqual(row["guids"], 0)

    def test_standard_section_is_data(self):
        self.assertEqual(self.text.count("<xr:StandardTabularSection "), 1)
        self.assertIn('name="ExtDimensionTypes"', self.text)
        self.assertIn("Виды субконто", self.text)
        self.assertEqual(self.text.count("<xr:StandardAttribute "), 4)
        self.assertIn("<xr:FillChecking>ShowError</xr:FillChecking>", self.text)

    def test_scalar_defaults_are_applied(self):
        for fragment in ("<CodeLength>9</CodeLength>",
                         "<DescriptionLength>25</DescriptionLength>",
                         "<CheckUnique>true</CheckUnique>",
                         "<CodeSeries>WholeChartOfAccounts</CodeSeries>",
                         "<DefaultPresentation>AsCode</DefaultPresentation>",
                         "<MaxExtDimensionCount>0</MaxExtDimensionCount>"):
            self.assertIn(fragment, self.text)

    def test_matches_golden_rendered_with_same_data(self):
        # Golden — прежний шаблон с литеральным блоком ТЧ. Рендерим его тем же
        # рендерером и теми же данными: разница означала бы потерю при переносе.
        templates = TemplateSet(paths.TEMPLATES)
        templates.partials["__golden__.xml"] = GOLDEN.read_text(encoding="utf-8")
        data = {
            "chartOfAccounts": {
                **defaults.kind_properties("ChartOfAccounts"),
                "name": "ПланСчетов1",
                "uuid": det_uuid("ChartOfAccounts", "ПланСчетов1"),
                "standardTabularSections":
                    defaults.standard_tabular_sections("ChartOfAccounts"),
            }
        }
        expected = templates.render("__golden__.xml", data)
        actual = templates.render("ChartOfAccounts_template.xml", data)
        self.assertEqual(normalize(actual), normalize(expected))


class StandardSectionSchema(unittest.TestCase):
    def test_section_uses_common_defaults(self):
        section = defaults.standard_tabular_sections("ChartOfAccounts")[0]
        by_name = {attr["name"]: attr for attr in section["standardAttributes"]}
        self.assertEqual(by_name["ExtDimensionType"]["fillChecking"], "ShowError")
        self.assertEqual(by_name["TurnoversOnly"]["fillChecking"], "DontCheck")
        self.assertEqual(by_name["LineNumber"]["dataHistory"], "Use")
        self.assertEqual(by_name["Predefined"]["passwordMode"], "false")


if __name__ == "__main__":
    unittest.main()
