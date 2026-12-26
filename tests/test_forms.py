"""Тела форм: каркас и дополнения (реквизиты, команды, параметры, элементы)."""

import unittest

from xgen.bodies import forms


class Base(unittest.TestCase):
    def test_asset_is_filled(self):
        text = forms.base("Document", "Документ1")
        self.assertIn("cfg:DocumentObject.Документ1", text)
        self.assertIn("<InputField name=\"Номер\"", text)

    def test_max_id_ignores_negative(self):
        self.assertEqual(forms.max_id('<a id="-1"/><b id="7"/><c id="3"/>'), 7)


class Add(unittest.TestCase):
    def test_attribute(self):
        text = forms.add_attribute(forms.base("Document", "Д"), "Реквизит1")
        self.assertIn('<Attribute name="Реквизит1"', text)
        self.assertIn("<v8:Type>xs:string</v8:Type>", text)
        self.assertEqual(text.count('<Attribute name="Реквизит1"'), 1)

    def test_ensure_command_idempotent_and_indented(self):
        base = forms.base("Catalog", "С")
        once = forms.ensure_command(base, "Команда1")
        twice = forms.ensure_command(once, "Команда1")
        self.assertEqual(once, twice)
        self.assertIn('\n\t\t<Command name="Команда1"', once)
        self.assertIn("\n\t</Commands>\n", once)

    def test_structural_auto_command_bar_replaces_tag(self):
        base = forms.base("Catalog", "С")
        spec = next(
            item for item in forms.settings()["structural_cases"]
            if item["element_kind"] == "FormAutoCommandBar")
        out = forms.apply_structural_case(base, spec, "Catalog", "С")
        self.assertEqual(out.count("<AutoCommandBar"), 1)
        self.assertIn('name="КнопкаКоманднаяПанель1"', out)
        self.assertIn('<Command name="Команда1"', out)

    def test_structural_auto_command_bar_missing_root_raises(self):
        spec = next(
            item for item in forms.settings()["structural_cases"]
            if item["element_kind"] == "FormAutoCommandBar")
        xml_without_root = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Form xmlns="http://v8.1c.ru/8.3/xcf/logform" version="2.20">\n'
            '\t<ChildItems>\n'
            '\t\t<Table name="Т1" id="1">\n'
            '\t\t\t<AutoCommandBar name="Т1КП" id="2"/>\n'
            '\t\t</Table>\n'
            '\t</ChildItems>\n'
            '</Form>'
        )
        with self.assertRaises(forms.FormError):
            forms.apply_structural_case(xml_without_root, spec, "Catalog", "С")

    def test_command_block_is_created(self):
        text = forms.add_command(forms.base("Document", "Д"), "Команда1")
        self.assertIn("<Commands>", text)
        self.assertIn('\n\t\t<Command name="Команда1"', text)
        self.assertIn("\n\t</Commands>\n", text)
        self.assertIn("<Action>Команда1</Action>", text)

    def test_parameter(self):
        text = forms.add_parameter(forms.base("Document", "Д"), "Параметр1",
                                   type_xml=None)
        self.assertIn("<Parameters>", text)
        self.assertIn('<Parameter name="Параметр1">', text)

    def test_element(self):
        text = forms.add_element(forms.base("Document", "Д"), "InputField",
                                 "Поле1", "Объект.Number")
        self.assertIn('<InputField name="Поле1"', text)
        self.assertIn("<DataPath>Объект.Number</DataPath>", text)
        self.assertIn('name="Поле1КонтекстноеМеню"', text)

    def test_unknown_element(self):
        with self.assertRaises(forms.FormError):
            forms.add_element(forms.base("Document", "Д"), "НетТакого", "X")


class Build(unittest.TestCase):
    def test_full_form(self):
        text = forms.build(
            "Document", "Документ1",
            attributes=[{"name": "Реквизит1"}],
            commands=[{"name": "Команда1", "title": "Сделать"}],
            parameters=[{"name": "Параметр1"}],
            elements=[{"kind": "InputField", "name": "Поле1",
                       "dataPath": "Объект.Реквизит1"}])
        for fragment in ('<Attribute name="Реквизит1"',
                         '<Command name="Команда1"',
                         '<Parameter name="Параметр1">',
                         '<InputField name="Поле1"'):
            self.assertIn(fragment, text)

    def test_ids_are_unique_within_pools(self):
        import xml.etree.ElementTree as ET

        text = forms.build(
            "Document", "Д",
            attributes=[{"name": "А"}],
            commands=[{"name": "Б"}],
            elements=[{"kind": "InputField", "name": "В", "dataPath": "Объект.А"},
                      {"kind": "Label", "name": "Г"}])
        root = ET.fromstring(text)
        for section in root:
            name = section.tag.split("}")[-1]
            if name not in ("ChildItems", "Attributes", "Commands", "Parameters"):
                continue
            ids = [node.get("id") for node in section.iter() if node.get("id")]
            ids = [value for value in ids if value != "-1"]
            self.assertEqual(len(ids), len(set(ids)), (name, ids))

    def test_deterministic(self):
        first = forms.build("Document", "Д", commands=[{"name": "К"}],
                            elements=[{"kind": "InputField", "name": "П",
                                       "dataPath": "Объект.Number"}])
        second = forms.build("Document", "Д", commands=[{"name": "К"}],
                             elements=[{"kind": "InputField", "name": "П",
                                        "dataPath": "Объект.Number"}])
        self.assertEqual(first, second)

    def test_well_formed_xml(self):
        import xml.etree.ElementTree as ET

        text = forms.build("Document", "Д",
                           attributes=[{"name": "А"}],
                           commands=[{"name": "Б"}],
                           parameters=[{"name": "В"}],
                           elements=[{"kind": "CheckBox", "name": "Г",
                                      "dataPath": "Объект.А"}])
        root = ET.fromstring(text)
        self.assertEqual(root.tag.split("}")[-1], "Form")
        tags = [child.tag.split("}")[-1] for child in root]
        self.assertEqual(tags, ["AutoTime", "UsePostingMode", "RepostOnWrite",
                                "AutoCommandBar", "ChildItems", "Attributes",
                                "Commands", "Parameters"])


class Version221(unittest.TestCase):
    class Model:
        form_model = {
            "kinds": [{
                "element": "LabelField",
                "properties": [
                    {"name": "DataPath", "type": "LFEDataPath",
                     "form": "path", "default": ""},
                    {"name": "CellHyperlink", "type": "boolean",
                     "form": "boolean", "default": "false"},
                    {"name": "CellHyperlinkRepresentation",
                     "type": "CellHyperlinkRepresentation",
                     "form": "enum", "default": "Auto"},
                    {"name": "CellHyperlinkDisplayVariant",
                     "type": "CellHyperlinkDisplayVariant",
                     "form": "enum", "default": "Auto"},
                ],
            }],
        }

    BASE = "<Form><ChildItems>\n\t</ChildItems>\n</Form>"

    def render(self, prop, value, version="2.21"):
        from xgen import versioning

        with versioning.use(version), versioning.use_model(self.Model()):
            return forms.add_model_element(
                self.BASE, "LabelField", "Элемент1", prop, value)

    def test_checkbox_type_auto_only_before_2_21(self):
        from xgen import versioning

        with versioning.use("2.20"):
            old = forms.add_model_element(
                self.BASE, "CheckBoxField", "Элемент1", None, "")
        self.assertIn("<CheckBoxType>Auto</CheckBoxType>", old)
        with versioning.use("2.22"):
            new = forms.add_model_element(
                self.BASE, "CheckBoxField", "Элемент1", None, "")
        self.assertNotIn("<CheckBoxType>", new)

    def test_cell_hyperlink_companions(self):
        text = self.render("CellHyperlink", "true")
        self.assertLess(text.index("<CellHyperlink>true</CellHyperlink>"),
                        text.index("<CellHyperlinkRepresentation>Show"))
        self.assertIn("<CellHyperlinkDisplayVariant>Always", text)
        show = self.render("CellHyperlinkRepresentation", "Show")
        self.assertIn("<CellHyperlink>true</CellHyperlink>", show)
        self.assertIn("<CellHyperlinkDisplayVariant>Always", show)
        hide = self.render("CellHyperlinkRepresentation", "DontShow")
        self.assertNotIn("<CellHyperlink>", hide)
        self.assertIn("<CellHyperlinkDisplayVariant>Always", hide)


class ModelElements(unittest.TestCase):
    BASE = "<Form><ChildItems>\n\t</ChildItems>\n</Form>"

    def test_in_empty_form_without_child_items(self):
        import xml.etree.ElementTree as ET

        text = forms.add_model_element(
            forms.base("Document", "Д", "empty"), "InputField", "Поле")
        ET.fromstring(text.encode("utf-8"))
        self.assertIn("<ChildItems>", text)
        self.assertIn("<InputField", text)

    def test_unindented_closing_tags(self):
        import xml.etree.ElementTree as ET

        source = "<Form>\n<ChildItems>\n</ChildItems>\n</Form>"
        text = forms.add_model_element(source, "InputField", "Поле")
        ET.fromstring(text.encode("utf-8"))
        self.assertIn("\n\t<InputField ", text)

    def test_usual_group_picture_is_not_rewritten(self):
        from xgen import versioning

        with versioning.use("2.21"):
            text = forms.add_model_element(
                self.BASE, "UsualGroup", "Элемент1",
                "ControlRepresentation", "Picture")
        self.assertIn(
            "<ControlRepresentation>Picture</ControlRepresentation>", text)
        self.assertNotIn("<ControlRepresentation>Button", text)


class VersionLegacy(unittest.TestCase):
    BASE = "<Form><ChildItems>\n\t</ChildItems>\n</Form>"

    def test_button_parameter_on_2_0(self):
        from xgen import versioning

        with versioning.use("2.0"):
            old = forms.add_model_element(
                self.BASE, "Button", "Элемент1", None, "")
        self.assertLess(old.index("<CommandName>0</CommandName>"),
                        old.index('<Parameter xsi:nil="true"/>'))
        self.assertLess(old.index('<Parameter xsi:nil="true"/>'),
                        old.index("<DataPath>"))
        with versioning.use("2.1"):
            new = forms.add_model_element(
                self.BASE, "Button", "Элемент1", None, "")
        self.assertNotIn("<Parameter", new)

    def test_table_additions_source_on_2_0(self):
        from xgen import versioning

        with versioning.use("2.0"):
            old = forms.add_model_element(
                self.BASE, "Table", "Элемент1", None, "")
        self.assertIn("<lf:elementId>1</lf:elementId>", old)
        self.assertIn("<lf:additionId>0</lf:additionId>", old)
        self.assertIn("<lf:additionId>2</lf:additionId>", old)
        self.assertNotIn("<AdditionSource>", old)
        with versioning.use("2.1"):
            new = forms.add_model_element(
                self.BASE, "Table", "Элемент1", None, "")
        self.assertIn("<AdditionSource>", new)
        self.assertNotIn("<lf:additionId>", new)


if __name__ == "__main__":
    unittest.main()
