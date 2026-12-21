"""Второй уровень: свойства реквизита табличной части.

Проверяется не только рендер: набор свойств обязан совпадать со слотами
шаблона `TabularSectionAttribute`, иначе «покрыто 53 из 54» снова станет
непроверяемым утверждением (G2-024).
"""

import unittest

from xgen import generate, paths, values
from xgen.cases import nested, variants
from xgen.model import platform, xdto
from xgen.render import template_set

# Свойства со слотом, для которых нет домена. Сейчас таких нет: связи
# выбора и связь по типу получили провайдеры (G2-024).
NO_DOMAIN = set()


class Model:
    @classmethod
    def load(cls):
        return xdto.XDToModel.from_platform_bin(platform.find("8.3.27.2214"))


class TabularAttribute(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = Model.load()
        cls.rules = variants.load_rules()

    def slotted(self):
        name = generate.child_template("Document", "TabularSectionAttribute")
        text = template_set(paths.TEMPLATES).partials[name]
        return [prop for prop in values.testable(
            self.model, "Attribute", self.rules) if nested._present(text, prop)]

    def test_slots_are_known(self):
        self.assertGreater(len(self.slotted()), 20)
        # Провайдеры есть у всех свойств со слотом; список — страховка от
        # молчаливого возврата пробела.
        self.assertEqual(NO_DOMAIN, set())

    def test_every_slotted_property_has_a_variant(self):
        specs = nested.tabular_attribute_specs(
            self.model, "Document", self.rules, limit=1)
        produced = {spec["property"].split(".")[-1] for spec in specs}
        expected = {prop.name for prop in self.slotted()}
        self.assertEqual(produced, expected)

    def test_override_targets_the_attribute(self):
        specs = nested.tabular_attribute_specs(
            self.model, "Document", self.rules, limit=2)
        spec = next(item for item in specs
                    if item["property"].endswith(".PasswordMode")
                    and values.describe(item["value"]) == "true")
        self.assertEqual(spec["overrides"][0]["owner"],
                         [{"tag": "TabularSection", "name": nested.TS_NAME},
                          {"tag": "Attribute", "name": nested.ATTR_NAME}])
        text = nested.render("Document", "Document_nested", spec, self.rules)
        self.assertEqual(text.count("<PasswordMode>true</PasswordMode>"), 1)
        self.assertIn("<TabularSection uuid=", text)
        self.assertIn("<Attribute uuid=", text)

    def test_marker_mentions_second_level(self):
        specs = nested.tabular_attribute_specs(
            self.model, "Document", self.rules, limit=1)
        self.assertIn("TabularSection.TabularSection_1.Attribute.",
                      specs[0]["marker"])
        self.assertEqual(specs[0]["synonym"]["role"], "child")


if __name__ == "__main__":
    unittest.main()
