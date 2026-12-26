"""Домены значений и запись значения в XML (`xdto_props` → `values`)."""

import unittest

from xgen import values
from xgen.model.xdto import Property


def prop(name, type_name, prefix="d4p1", is_list=False):
    return Property(name=name, type_name=type_name, type_prefix=prefix,
                    is_list=is_list, is_xml_attribute=False,
                    lower=None, upper=-1 if is_list else 1)


class FakeModel:
    def __init__(self, enums=None, kinds=None):
        self.enums = enums or {}
        self.kinds = kinds or {}

    def enum_values(self, name):
        return self.enums.get(name, [])

    def properties(self, kind):
        return self.kinds.get(kind, [])


def context():
    return values.Context(
        objects=[{"kind": "Catalog", "name": "Спр"}], kind="Catalog",
        field_names=["Number"],
        ref_targets={"Owners": ["Catalog"]},
        ref_pool={"Catalog": ["Catalog.Спр"], "CommonForm": ["CommonForm.Форма"]},
        form_name="Форма", owns_forms=True,
    )


class Builders(unittest.TestCase):
    def test_text_escapes(self):
        self.assertEqual(values.text("a<b").get("inner"), "a&lt;b")

    def test_local(self):
        self.assertIn("<v8:lang>ru</v8:lang>", values.local("Имя")["inner"])

    def test_nil(self):
        self.assertEqual(values.nil(), {"attrs": {"xsi:nil": "true"}, "inner": ""})

    def test_describe_extracts(self):
        self.assertEqual(values.describe(values.text("A")), "A")
        self.assertEqual(values.describe(values.local("A")), "A")
        self.assertEqual(values.describe(values.item("Catalog.Спр")), "Catalog.Спр")
        self.assertEqual(values.describe({"attrs": {}, "inner": ""}), "empty")


class Domains(unittest.TestCase):
    def model(self):
        return FakeModel(enums={"ChoiceMode": ["QuickChoice", "BothWays"]})

    def test_boolean_has_two_states(self):
        result = values.domains(self.model(), prop("QuickChoice", "boolean"), context())
        self.assertEqual([item["inner"] for item in result], ["true", "false"])

    def test_color_has_union_members(self):
        result = values.domains(self.model(), prop("Color", "Color"), context())
        self.assertEqual([item["inner"] for item in result],
                         ["#000000", "#FFFFFF", "auto",
                          "style:FormBackColor", "web:AliceBlue",
                          "win:ButtonFace"])

    def test_enum_comes_from_model(self):
        result = values.domains(self.model(), prop("ChoiceMode", "ChoiceMode"), context())
        self.assertEqual([item["inner"] for item in result],
                         ["QuickChoice", "BothWays"])

    def test_numbers_use_default_when_known(self):
        ctx = context()
        ctx.defaults = {"codeLength": "9"}
        result = values.domains(self.model(), prop("CodeLength", "decimal"), ctx)
        self.assertEqual([item["inner"] for item in result], ["9", "10"])

    def test_numbers_without_default(self):
        result = values.domains(self.model(), prop("CodeLength", "decimal"), context())
        self.assertEqual([item["inner"] for item in result], ["0", "1"])

    def test_numbers_edge_values_are_optional(self):
        ctx = context()
        ctx.defaults = {"codeLength": "9"}
        with values.use_edge_numbers(True):
            result = values.domains(self.model(),
                                    prop("CodeLength", "decimal"), ctx)
        self.assertEqual([item["inner"] for item in result], ["8", "10"])

    def test_string_has_empty_and_name(self):
        result = values.domains(self.model(), prop("Mask", "string"), context())
        self.assertEqual([item["inner"] for item in result], ["", "Mask"])

    def test_localized_string(self):
        result = values.domains(self.model(), prop("Explanation", "LocalStringType"), context())
        self.assertEqual(len(result), 2)
        self.assertIn("v8:item", result[1]["inner"])

    def test_typed_value_min_max(self):
        result = values.domains(self.model(), prop("MinValue", "anyType"), context())
        self.assertEqual(result[0]["attrs"], {"xsi:nil": "true"})
        self.assertEqual(result[1]["inner"], "A")

    def test_reference_list_uses_pool(self):
        result = values.domains(self.model(), prop("Owners", "MDListType", is_list=True),
                                context())
        self.assertEqual(result[0]["inner"], "")
        self.assertIn("Catalog.Спр", result[1]["inner"])

    def test_form_reference_uses_own_form(self):
        result = values.domains(self.model(), prop("DefaultObjectForm", "MDObjectRef"),
                                context())
        self.assertEqual(result[0]["inner"], "")
        self.assertEqual(result[1]["inner"], "Catalog.Спр.Form.Форма")

    def test_type_description_has_two_types(self):
        result = values.domains(self.model(), prop("Type", "TypeDescription"), context())
        self.assertIn("xs:string", result[0]["inner"])
        self.assertIn("xs:decimal", result[1]["inner"])

    def test_type_description_has_composite_and_typeset(self):
        ctx = values.Context(
            objects=[], kind="Constant",
            ref_pool={"Catalog": ["Catalog.Спр"], "Document": ["Document.Док"]})
        inners = [item["inner"] for item in values.domains(
            self.model(), prop("Type", "TypeDescription"), ctx)]
        composite = [s for s in inners if "v8:ValueStorage" in s]
        self.assertEqual(len(composite), 3)
        self.assertIn("cfg:CatalogRef.Спр", composite[0])
        self.assertIn("cfg:DocumentRef.Док", composite[0])
        self.assertIn("<v8:TypeSet>cfg:CatalogRef</v8:TypeSet>", composite[1])
        self.assertIn("<v8:TypeSet>cfg:AnyIBRef</v8:TypeSet>", composite[2])

    def test_type_description_gates_typeset_in_defined_type(self):
        ctx = values.Context(
            objects=[], kind="DefinedType",
            ref_pool={"Catalog": ["Catalog.Спр"], "Document": ["Document.Док"]})
        inners = [item["inner"] for item in values.domains(
            self.model(), prop("Type", "TypeDescription"), ctx)]
        self.assertTrue(any("v8:ValueStorage" in s for s in inners))
        self.assertFalse(any("<v8:TypeSet>" in s for s in inners))

    def test_use_all_values_context(self):
        self.assertFalse(values.all_values())
        with values.use_all_values(True):
            self.assertTrue(values.all_values())
        self.assertFalse(values.all_values())

    def test_unsupported_returns_empty(self):
        self.assertEqual(values.domains(self.model(), prop("X", "Unknown"), context()), [])


class Testable(unittest.TestCase):
    def test_filters_external_and_lists(self):
        model = FakeModel(kinds={"Catalog": [
            prop("Name", "string"),
            prop("ObjectModule", "ExternalProperty"),
            prop("Owners", "MDListType", is_list=True),
        ]})
        result = [item.name for item in values.testable(model, "Catalog", {})]
        self.assertEqual(result, ["Name"])

    def test_rules_exclude(self):
        model = FakeModel(kinds={"Catalog": [prop("Name", "string"),
                                             prop("Code", "string")]})
        result = [item.name for item in
                  values.testable(model, "Catalog", {"excludedProperties": ["Code"]})]
        self.assertEqual(result, ["Name"])


class WriteInXml(unittest.TestCase):
    TEMPLATE = ("<Catalog>\n\t<Properties>\n\t\t<CodeLength>9</CodeLength>\n"
                "\t</Properties>\n</Catalog>")

    def test_replace_existing(self):
        result = values.write_in_properties(self.TEMPLATE, "CodeLength",
                                            values.text("12"))
        self.assertIn("<CodeLength>12</CodeLength>", result)

    def test_missing_property_raises(self):
        # Правило матрицы: правка обязана лечь в XML, иначе это ошибка,
        # а не «тихое» добавление свойства.
        with self.assertRaises(values.ValuesError):
            values.write_in_properties(self.TEMPLATE, "DescriptionLength",
                                       values.text("25"))

    def test_nil_value(self):
        template = "<X><Properties><MinValue/></Properties></X>"
        result = values.write_in_properties(template, "MinValue", values.nil())
        self.assertIn('<MinValue xsi:nil="true"/>', result)

    def test_apply_overrides(self):
        result = values.apply_overrides(self.TEMPLATE, [
            {"property": "CodeLength", "value": values.text("11")},
        ])
        self.assertIn("<CodeLength>11</CodeLength>", result)


if __name__ == "__main__":
    unittest.main()
