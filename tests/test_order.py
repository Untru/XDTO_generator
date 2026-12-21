"""Порядок свойств: истина — выгрузка платформы, а не XSD.

Регресс на реальном расхождении: для `Subsystem`, `WebSocketClient` и
`ChartOfAccounts` XSD даёт другой порядок, чем выгрузка. Если правило
«истина — XSD» вернуть, эти тесты упадут.
"""

import json
import unittest
from pathlib import Path

from xgen import paths, schema
from xgen.render import TemplateSet

FIXTURES = Path(__file__).parent / "fixtures" / "order"


def exported_order(kind: str) -> list[str]:
    document = json.loads((FIXTURES / (kind + ".json")).read_text(encoding="utf-8"))
    return [item["name"] for item in document["properties"]]


def template_order(kind: str) -> list[str]:
    partials = TemplateSet(paths.TEMPLATES).partials
    path = next(paths.TEMPLATES.rglob("%s_template.xml" % kind))
    return schema.template_property_order(
        schema.expand(path.read_text(encoding="utf-8"), partials))


class ExportIsTruth(unittest.TestCase):
    def test_templates_follow_export_order(self):
        for kind in ("Catalog", "Subsystem", "WebSocketClient", "ChartOfAccounts"):
            with self.subTest(kind=kind):
                exported = exported_order(kind)
                actual = template_order(kind)
                known = [name for name in actual if name in set(exported)]
                expected = [name for name in exported if name in set(actual)]
                self.assertEqual(known, expected,
                                 "%s: шаблон должен повторять порядок выгрузки" % kind)

    def test_xsd_disagrees_for_known_kinds(self):
        document = schema.load(paths.DATA / "schema" / "2.20.json")
        for kind in ("Subsystem", "WebSocketClient", "ChartOfAccounts"):
            with self.subTest(kind=kind):
                exported = exported_order(kind)
                xsd = [item["name"] for item in
                       schema.required_property_order(document, kind)]
                common_export = [name for name in exported if name in set(xsd)]
                common_xsd = [name for name in xsd if name in set(exported)]
                self.assertNotEqual(common_export, common_xsd,
                                    "%s: ожидалось расхождение XSD и выгрузки" % kind)

    def test_checker_uses_platform_when_probe_exists(self):
        document = schema.load(paths.DATA / "schema" / "2.20.json")
        problems = schema.compare_templates(document, paths.TEMPLATES, FIXTURES)
        for item in problems:
            self.assertEqual(item["level"], "hint",
                             "с пробой XSD не должен давать ошибок: %s" % item)


class SubsystemRegression(unittest.TestCase):
    def test_include_in_command_interface_before_use_one_command(self):
        order = template_order("Subsystem")
        self.assertLess(order.index("IncludeInCommandInterface"),
                        order.index("UseOneCommand"))

    def test_websocket_auto_connect_after_predefined(self):
        order = template_order("WebSocketClient")
        self.assertLess(order.index("Predefined"), order.index("AutoConnect"))
        self.assertLess(order.index("AutoConnect"), order.index("ServerURL"))

    def test_chart_of_accounts_history_flags_after_data_history(self):
        order = template_order("ChartOfAccounts")
        self.assertLess(order.index("DataHistory"),
                        order.index("UpdateDataHistoryImmediatelyAfterWrite"))
        self.assertLess(order.index("UpdateDataHistoryImmediatelyAfterWrite"),
                        order.index("ObjectPresentation"))


if __name__ == "__main__":
    unittest.main()
