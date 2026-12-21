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

    def test_command_block_is_created(self):
        text = forms.add_command(forms.base("Document", "Д"), "Команда1")
        self.assertIn("<Commands>", text)
        self.assertIn('<Command name="Команда1"', text)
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


if __name__ == "__main__":
    unittest.main()
