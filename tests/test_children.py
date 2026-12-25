"""Дочерние объекты: реквизиты, ТЧ, формы, макеты, команды."""

import unittest

from xgen.cases import children
from xgen.model import platform, xdto


class FakeModel:
    def properties(self, kind):
        return []

    def enum_values(self, name):
        return []


class Base(unittest.TestCase):
    def test_attribute_base(self):
        spec = children.specs(FakeModel(), "Document", "Attribute")[0]
        text = children.render("Document", "Документ1", spec)
        self.assertIn("<Attribute uuid=", text)
        self.assertIn("<Name>Атрибут1</Name>", text)
        self.assertIn("<Type>", text)

    def test_tabular_section_has_generated_types(self):
        spec = children.specs(FakeModel(), "Document", "TabularSection")[0]
        text = children.render("Document", "Документ1", spec)
        self.assertIn("<TabularSection uuid=", text)
        self.assertIn('category="TabularSection"', text)
        self.assertIn('category="TabularSectionRow"', text)

    def test_form_declaration_and_file(self):
        spec = children.specs(FakeModel(), "Document", "Form")[0]
        text = children.render("Document", "Документ1", spec)
        self.assertIn("<Form>Форма1</Form>", text)
        child = children.child_file("Document", "Документ1", spec)
        self.assertIn("<Form uuid=", child)
        self.assertIn("<Name>Форма1</Name>", child)

    def test_command_is_inline(self):
        spec = children.specs(FakeModel(), "Document", "Command")[0]
        text = children.render("Document", "Документ1", spec)
        self.assertIn("<Command uuid=", text)
        self.assertIn("<Name>Команда1</Name>", text)

    def test_only_one_child_of_each_kind(self):
        spec = children.specs(FakeModel(), "Document", "Attribute")[0]
        text = children.render("Document", "Документ1", spec)
        self.assertEqual(text.count("<Attribute uuid="), 1)

    def test_cube_dimension_fill_fields_follow_xml_version(self):
        from xgen import versioning
        from xgen.model.xdto import Property

        class CubeDimModel(FakeModel):
            def properties(self, kind):
                if kind == "Dimension":
                    return [
                        Property("FillFromFillingValue", "boolean",
                                 "d4p1", False, False, None, 1),
                        Property("FillValue", "string", "d4p1",
                                 False, False, None, 1),
                    ]
                return []

        properties = {"FillFromFillingValue", "FillValue"}
        with versioning.use("2.17"):
            specs = children.specs(CubeDimModel(), "Cube", "Dimension",
                                   limit=1)
            self.assertTrue(properties <= {
                spec["property"] for spec in specs if spec["property"]})
            base = children.render("Cube", "Куб1", specs[0])
            self.assertIn("<FillFromFillingValue>", base)
            self.assertIn("<FillValue", base)
        with versioning.use("2.16"):
            specs = children.specs(CubeDimModel(), "Cube", "Dimension",
                                   limit=1)
            self.assertFalse(properties & {
                spec["property"] for spec in specs if spec["property"]})
            base = children.render("Cube", "Куб1", specs[0])
            self.assertNotIn("<FillFromFillingValue>", base)
            self.assertNotIn("<FillValue", base)


class RealModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = xdto.XDToModel.from_platform_bin(platform.find())

    def test_attribute_variants(self):
        cases = children.specs(self.model, "Document", "Attribute",
                               "Документ1", limit=1)
        self.assertGreater(len(cases), 10)
        properties = {case["property"] for case in cases[1:]}
        self.assertIn("FillChecking", properties)
        self.assertIn("PasswordMode", properties)

    def test_variant_changes_only_child_property(self):
        cases = children.specs(self.model, "Document", "Attribute",
                               "Документ1", limit=6)
        base = children.render("Document", "Документ1", cases[0])
        variant = next(case for case in cases[1:]
                       if case["property"] == "FillChecking"
                       and "ShowError" in case["value"]["inner"])
        text = children.render("Document", "Документ1", variant)
        self.assertIn("<FillChecking>ShowError</FillChecking>", text)
        base_lines = [line for line in base.splitlines() if 'uuid="' not in line]
        variant_lines = [line for line in text.splitlines() if 'uuid="' not in line]
        different = [pair for pair in zip(base_lines, variant_lines)
                     if pair[0] != pair[1]]
        self.assertEqual(len(different), 1, different)

    def test_names_and_markers_are_stable(self):
        first = children.specs(self.model, "Document", "Attribute", limit=1)
        second = children.specs(self.model, "Document", "Attribute", limit=1)
        self.assertEqual([case["uuid"] for case in first],
                         [case["uuid"] for case in second])


if __name__ == "__main__":
    unittest.main()
