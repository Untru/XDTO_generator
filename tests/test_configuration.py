"""Корень конфигурации: 51 умолчание, 38 мобильных функций и 7 ClassId — в JSON.

`ObjectId` не сравнивается: он генерируется детерминированно, а не берётся
из донора. Всё остальное обязано совпасть с прежним литеральным шаблоном.
"""

import re
import unittest
from pathlib import Path

from xgen import defaults, lint, paths
from xgen.modelfilter import filter_model
from xgen.render import template_set

GOLDEN = Path(__file__).parent / "fixtures" / "configuration_golden.xml"
OBJECT_ID = re.compile(r"(<xr:ObjectId>)[^<]*(</xr:ObjectId>)")
EMPTY_ELEMENT = re.compile(r"<([\w:]+)((?:\s[^<>]*?)?)>\s*</\1>")
PLACEHOLDERS = (
    "{{configuration.compatibilityMode}}",
    "{{configuration.defaultLanguage}}",
    "{{{configuration.childObjects}}}",
    "{{configuration.binaryDataStorageMode}}",
    "{{configuration.binaryDataBlockStorageUseMode}}",
)
# Значения, которые приходят из пробы платформы: сравниваем структуру,
# а не конкретную версию совместимости.
DATA_ELEMENTS = ("CompatibilityMode", "ConfigurationExtensionCompatibilityMode",
                 "DefaultLanguage", "BinaryDataStorageMode",
                 "BinaryDataBlockStorageUseMode")


def normalize(text: str) -> str:
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    for token in PLACEHOLDERS:
        text = text.replace(token, "")
    for name in DATA_ELEMENTS:
        text = re.sub(r"(<%s>)[^<]*(</%s>)" % (name, name), r"\1\2", text)
    text = OBJECT_ID.sub(r"\1GUID\2", text)
    text = re.sub(r'(<Configuration uuid=")[^"]*(")', r"\1GUID\2", text)
    text = EMPTY_ELEMENT.sub(r"<\1\2/>", text)
    return re.sub(r">\s+<", "><", text).strip()


class ConfigurationTemplate(unittest.TestCase):
    def setUp(self):
        self.data = {"configuration": defaults.configuration()}
        self.text = template_set(paths.TEMPLATES).render(
            "Configuration_template.xml", self.data)

    def test_no_literals_or_guids(self):
        path = template_set(paths.TEMPLATES).origin["Configuration_template.xml"]
        row = lint.audit_file(path)
        self.assertEqual(row["literals"], 0, row["literal_samples"])
        self.assertEqual(row["guids"], 0)

    def test_matches_golden_except_object_ids(self):
        # Шаблон содержит свойства всех форматов; лишние для 2.20 удаляет
        # фильтр по XDTO-модели, как при реальной сборке.
        class Model:
            def properties(self, kind):
                if kind != "Configuration":
                    return []
                names = ["Name", "Synonym", "Comment"] + [
                    item["name"] for item in
                    defaults.object_defaults("Configuration")]
                return [type("Prop", (), {"name": name})() for name in names]

        text = filter_model(self.text, Model(), kind="Configuration")
        expected = normalize(GOLDEN.read_text(encoding="utf-8"))
        self.assertEqual(normalize(text), expected)

    def test_contained_objects_are_generated(self):
        self.assertEqual(self.text.count("<xr:ContainedObject>"), 7)
        self.assertNotIn("0ba7f428-2477-48c2-9277-538794e023c8", self.text)

    def test_same_name_gives_same_uuids(self):
        first = defaults.configuration()["uuid"]
        second = defaults.configuration()["uuid"]
        self.assertEqual(first, second)

    def test_data_driven_placeholders_render(self):
        data = {"configuration": defaults.configuration(
            compatibility_mode="CompatibilityMode8_3_27",
            default_language="ru",
            child_objects="\t\t\t<Language>Русский</Language>")}
        text = template_set(paths.TEMPLATES).render("Configuration_template.xml", data)
        self.assertIn("<CompatibilityMode>CompatibilityMode8_3_27</CompatibilityMode>", text)
        self.assertIn("<DefaultLanguage>ru</DefaultLanguage>", text)
        self.assertIn("<Language>Русский</Language>", text)

    def test_mobile_functionalities_are_data(self):
        document = defaults.object_defaults("Configuration")
        self.assertEqual(len(self.data["configuration"]["mobileFunctionalities"]), 38)
        self.assertIn("Biometrics", self.text)
        self.assertIn("<app:use>true</app:use>", self.text)
        self.assertIsInstance(document, list)


if __name__ == "__main__":
    unittest.main()
