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

    def test_dynamic_platform_form_model_has_enums(self):
        from xgen.model import platform, xdto

        binary = platform.find()
        model = xdto.XDToModel.from_platform_bin(binary)
        self.assertIsNotNone(model.form_model)
        self.assertIn("CheckBoxType", model.form_model["enums"])
        kinds = {item["element"]: item for item in model.form_model["kinds"]}
        self.assertIn("Table", kinds)
        self.assertIn("RowActionsShowType",
                      {prop["name"] for prop in kinds["Table"]["properties"]})

    def test_properties_have_defaults_and_types(self):
        props = form_model.properties("InputField")
        visible = next(item for item in props if item["name"] == "Visible")
        self.assertEqual(visible["form"], "boolean")
        self.assertEqual(visible["default"], "true")


class Version221(unittest.TestCase):
    def test_platform_normalised_values_are_skipped(self):
        from xgen import versioning

        with versioning.use("2.21"):
            self.assertTrue(form_fields._skipped_value(
                "Table", "RowActionsShowType", "ShowAlways"))
            self.assertFalse(form_fields._skipped_value(
                "Table", "RowActionsShowType", "DontShow"))
            self.assertTrue(form_fields._skipped_value(
                "InputField", "QuickChoice", "auto"))
            self.assertTrue(form_fields._skipped_value(
                "ViewStatusAddition", "HorizontalLocation", "Auto"))
            self.assertFalse(form_fields._skipped_value(
                "CommandBar", "HorizontalLocation", "Auto"))
        with versioning.use("2.20"):
            self.assertFalse(form_fields._skipped_value(
                "Table", "RowActionsShowType", "ShowAlways"))
        with versioning.use("2.5"):
            self.assertTrue(form_fields._skipped_value(
                "Table", "RefreshRequest", "PullFromTop"))
        with versioning.use("2.6"):
            self.assertFalse(form_fields._skipped_value(
                "Table", "RefreshRequest", "PullFromTop"))
        with versioning.use("2.1"):
            self.assertTrue(form_fields._skipped_value(
                "FormattedDocumentField", "AutoMaxHeight", "false"))
        with versioning.use("2.2"):
            self.assertFalse(form_fields._skipped_value(
                "FormattedDocumentField", "AutoMaxHeight", "false"))
        with versioning.use("2.3"):
            self.assertTrue(form_fields._skipped_value(
                "Table", "HeightControlVariant", "UseHeightInFormRows"))
        with versioning.use("2.4"):
            self.assertFalse(form_fields._skipped_value(
                "Table", "HeightControlVariant", "UseHeightInFormRows"))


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
