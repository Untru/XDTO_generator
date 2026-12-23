"""Формы: модель из XDTO платформы, кейсы по свойствам элементов."""

import unittest
import xml.etree.ElementTree as ET

from xgen import form_model
from xgen.cases import form_fields
from xgen.model import platform


class Model(unittest.TestCase):
    def test_kinds_from_platform_model(self):
        self.assertGreaterEqual(len(form_model.kinds()), 30)
        self.assertIn("InputField", form_model.kinds())
        self.assertIn("Table", form_model.kinds())

    @unittest.skipUnless(platform.candidates(), "платформа 1С не установлена")
    def test_dynamic_platform_form_model_has_enums(self):
        from xgen.model import xdto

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
            self.assertTrue(form_fields._skipped_value(
                "UsualGroup", "ControlRepresentation", "Picture"))
        with versioning.use("2.20"):
            self.assertFalse(form_fields._skipped_value(
                "Table", "RowActionsShowType", "ShowAlways"))
            self.assertFalse(form_fields._skipped_value(
                "UsualGroup", "ControlRepresentation", "Picture"))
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

    def test_usual_group_picture_excluded_before_marker(self):
        from xgen import versioning

        def values():
            return [item["value"]["described"]
                    for item in form_fields.specs("UsualGroup")
                    if item.get("property") == "ControlRepresentation"]

        with versioning.use("2.21"):
            self.assertNotIn("Picture", values())
        with versioning.use("2.20"):
            self.assertIn("Picture", values())


class Profile(unittest.TestCase):
    def test_rules_come_from_data_with_provenance(self):
        document = form_model.profile()
        self.assertTrue(document.get("source"))
        self.assertTrue(document.get("provenance"))
        base = form_model._ignored_props(document["model"], [])
        extra = form_model._ignored_props(
            document["model"], ["SelectedItemsActionsPanel"])
        self.assertIn("DisplayImportance", base["*"])
        self.assertIn("Representation", extra["UsualGroup"])

    def test_incomplete_platform_form_model_fails_closed(self):
        from pathlib import Path
        from unittest import mock

        ns = "http://v8.1c.ru/8.1/xdto"
        logform = "http://v8.1c.ru/8.3/xcf/logform"
        payloads = (
            ('<package xmlns="%s"/>' % ns).encode("utf-8"),
            ('<package xmlns="%s"><package targetNamespace="%s">'
             '<objectType name="LabelField"><property name="Width" '
             'type="xs:decimal"/></objectType></package></package>'
             % (ns, logform)).encode("utf-8"),
        )
        for payload in payloads:
            with mock.patch.object(
                    form_model, "_read_form_xdto",
                    return_value=(Path("mngbase_root.res"), payload)):
                with self.assertRaises(form_model.FormModelError):
                    form_model.from_platform_bin("bin")

    def test_specs_reject_incomplete_active_model(self):
        from xgen import versioning

        class Partial:
            form_model = {"kinds": [
                {"element": "LabelField", "properties": []}]}

        with versioning.use_model(Partial()):
            with self.assertRaises(form_model.FormModelError):
                form_fields.specs()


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

    def test_render_empty_form_without_child_items(self):
        case = next(item for item in form_fields.specs("InputField", limit=2)
                    if item["property"] == "Visible")
        text = form_fields.render("Catalog", "Catalog_1", case,
                                  form_kind="empty")
        root = ET.fromstring(text.encode("utf-8"))
        self.assertTrue(root.tag.endswith("Form"))
        self.assertIn("<ChildItems>", text)
        self.assertIn("<Visible>", text)


if __name__ == "__main__":
    unittest.main()
