"""Формы: модель из XDTO платформы, кейсы по свойствам элементов."""

import unittest
import xml.etree.ElementTree as ET

from xgen import form_model
from xgen.cases import form_fields


class Model(unittest.TestCase):
    def test_kinds_from_platform_model(self):
        self.assertGreaterEqual(len(form_model.kinds()), 30)
        self.assertIn("InputField", form_model.kinds())
        self.assertIn("Table", form_model.kinds())

    def test_properties_have_defaults_and_types(self):
        props = form_model.properties("InputField")
        visible = next(item for item in props if item["name"] == "Visible")
        self.assertEqual(visible["form"], "boolean")
        self.assertEqual(visible["default"], "true")


class Cases(unittest.TestCase):
    def test_thousands_of_cases(self):
        counts = form_fields.count()
        self.assertGreaterEqual(counts["kinds"], 30)
        self.assertGreater(counts["cases"], 2000)

    def test_variant_changes_one_property(self):
        cases = form_fields.specs("InputField", limit=2)
        base, variant = cases[0], cases[1]
        self.assertIsNone(base["property"])
        self.assertIsNotNone(variant["property"])
        self.assertNotEqual(variant["marker"], base["marker"])

    def test_render_is_well_formed(self):
        case = next(item for item in form_fields.specs("InputField", limit=2)
                    if item["property"] == "Visible")
        text = form_fields.render("Catalog", "Catalog_1", case)
        root = ET.fromstring(text.encode("utf-8"))
        self.assertTrue(root.tag.endswith("Form"))
        self.assertIn("<Visible>", text)
        self.assertIn("Элемент1", text)


if __name__ == "__main__":
    unittest.main()
