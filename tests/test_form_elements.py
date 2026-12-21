"""Свойства элементов формы и события."""

import unittest

from xgen.bodies import forms
from xgen.cases import form_elements


class Properties(unittest.TestCase):
    def test_replace_existing(self):
        text = forms.build("Document", "Д",
                           elements=[{"kind": "InputField", "name": "П",
                                      "dataPath": "Объект.Number"}])
        changed = forms.set_property(text, "InputField", "П", "EditMode",
                                     "NoEnter")
        start = changed.index('<InputField name="П"')
        block = changed[start:changed.index("</InputField>", start)]
        self.assertIn("<EditMode>NoEnter</EditMode>", block)
        self.assertEqual(changed.count("<EditMode>EnterOnInput</EditMode>"), 2)

    def test_add_missing(self):
        text = forms.build("Document", "Д",
                           elements=[{"kind": "CheckBox", "name": "Ф",
                                      "dataPath": "Объект.А"}])
        changed = forms.set_property(text, "CheckBox", "Ф", "Visible", "false")
        self.assertIn("<Visible>false</Visible>", changed)

    def test_self_closing_element_opens(self):
        text = "<Form><ChildItems>\n\t\t<CheckBox name=\"Ф\" id=\"1\"/>\n\t</ChildItems></Form>"
        changed = forms.set_property(text, "CheckBox", "Ф", "Visible", "false")
        self.assertIn("<CheckBox name=\"Ф\" id=\"1\">", changed)
        self.assertIn("</CheckBox>", changed)

    def test_missing_element(self):
        with self.assertRaises(forms.FormError):
            forms.set_property("<Form/>", "InputField", "Нет", "Visible", "true")

    def test_only_property_changes(self):
        cases = form_elements.specs("InputField")
        base = form_elements.render("Document", "Д", cases[0])
        variant = next(case for case in cases[1:]
                       if case["property"] == "Visible"
                       and case["value"] == "false")
        text = form_elements.render("Document", "Д", variant)
        base_lines = base.splitlines()
        variant_lines = text.splitlines()
        self.assertEqual(len(variant_lines), len(base_lines) + 1)
        added = [line for line in variant_lines if "Visible" in line]
        self.assertEqual(len(added), 1, added)
        self.assertIn("<Visible>false</Visible>", added[0])
        variant_lines.remove(added[0])
        self.assertEqual(variant_lines, base_lines)

    def test_specs_are_deterministic(self):
        first = form_elements.specs("Label", limit=1)
        second = form_elements.specs("Label", limit=1)
        self.assertEqual([item["uuid"] for item in first],
                         [item["uuid"] for item in second])

    def test_default_value_is_skipped(self):
        cases = form_elements.specs("InputField", include_default=False)
        visible = [case for case in cases if case["property"] == "Visible"]
        self.assertEqual([case["value"] for case in visible], ["false"])

    def test_default_value_can_be_requested(self):
        cases = form_elements.specs("InputField", include_default=True)
        visible = [case for case in cases if case["property"] == "Visible"]
        self.assertEqual({case["value"] for case in visible}, {"true", "false"})
        same = [case for case in visible if case["same_as_default"]]
        self.assertEqual([case["value"] for case in same], ["true"])


class Events(unittest.TestCase):
    def test_events_block_is_created(self):
        text = forms.add_event(forms.base("Document", "Д"),
                               "ПриСозданииНаСервере")
        self.assertIn("<Events>", text)
        self.assertIn('<Event name="ПриСозданииНаСервере" callType="Before">', text)
        self.assertIn("</Events>", text)

    def test_module_text(self):
        self.assertEqual(forms.module_text("Форма"), "// FormModule - Форма\n")

    def test_well_formed_after_event(self):
        import xml.etree.ElementTree as ET

        root = ET.fromstring(forms.add_event(forms.base("Document", "Д"),
                                             "ПриОткрытии"))
        tags = [child.tag.split("}")[-1] for child in root]
        self.assertIn("Events", tags)
        self.assertLess(tags.index("AutoCommandBar"), tags.index("Events"))


if __name__ == "__main__":
    unittest.main()
