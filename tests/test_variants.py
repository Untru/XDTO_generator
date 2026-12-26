"""Матрица вариантов: свойство → пары, детерминированные имена, лимиты."""

import unittest

from xgen.cases import variants
from xgen.model.xdto import Property


def prop(name, type_name, prefix="d4p1", is_list=False):
    return Property(name=name, type_name=type_name, type_prefix=prefix,
                    is_list=is_list, is_xml_attribute=False,
                    lower=None, upper=-1 if is_list else 1)


class FakeModel:
    def __init__(self, kinds, enums=None):
        self.kinds = kinds
        self.enums = enums or {}

    def enum_values(self, name):
        return self.enums.get(name, [])

    def properties(self, kind):
        return self.kinds.get(kind, [])


def rules(**overrides):
    base = {
        "excludedProperties": ["Name", "Synonym", "Comment"],
        "maxValuesPerProperty": 6,
        "maxValuesByKind": {},
        "maxValuesByProperty": {},
        "refTargets": {},
        "refPool": {},
        "fieldNames": ["Number"],
        "excludedByKind": {},
    }
    base.update(overrides)
    return base


class Specification(unittest.TestCase):
    def model(self):
        return FakeModel(
            kinds={"Catalog": [
                prop("Name", "string"),
                prop("Hierarchical", "boolean"),
                prop("ChoiceMode", "ChoiceMode"),
                prop("CodeLength", "decimal"),
                prop("DefaultPresentation", "string"),
                prop("Ghost", "string"),
                prop("Owners", "MDListType", is_list=True),
                prop("ObjectModule", "ExternalProperty"),
            ]},
            enums={"ChoiceMode": ["QuickChoice", "BothWays"]},
        )

    def test_base_object_first(self):
        result = variants.specs(self.model(), "Catalog", "Cov", rules())
        self.assertEqual(result[0]["name"], "Cov")
        self.assertIsNone(result[0]["property"])

    def test_one_variant_per_domain_value(self):
        result = variants.specs(self.model(), "Catalog", "Cov", rules())
        by_property = {}
        for item in result[1:]:
            by_property.setdefault(item["property"], []).append(item)
        self.assertEqual(len(by_property["Hierarchical"]), 2)
        self.assertEqual(len(by_property["ChoiceMode"]), 2)
        self.assertEqual(len(by_property["CodeLength"]), 2)
        # `Ghost` — проба правила `_present`: домен есть, а слота в шаблоне
        # справочника нет. Правку некуда писать, поэтому варианта нет
        # (иначе `write_in_properties` упадёт на реальной сборке).
        self.assertNotIn("Ghost", by_property)

    def test_excluded_and_unsupported_are_skipped(self):
        result = variants.specs(self.model(), "Catalog", "Cov", rules())
        properties = {item["property"] for item in result[1:]}
        self.assertNotIn("Name", properties)
        self.assertNotIn("Owners", properties)
        self.assertNotIn("ObjectModule", properties)

    def test_names_are_unique_and_stable(self):
        first = variants.specs(self.model(), "Catalog", "Cov", rules())
        second = variants.specs(self.model(), "Catalog", "Cov", rules())
        names = [item["name"] for item in first]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(names, [item["name"] for item in second])

    def test_synonym_marks_property_and_value(self):
        result = variants.specs(self.model(), "Catalog", "Cov", rules())
        variant = next(item for item in result[1:]
                       if item["property"] == "Hierarchical")
        self.assertEqual(variant["synonym"]["kind"], "Catalog")
        self.assertEqual(variant["synonym"]["property"], "Hierarchical")
        self.assertIn(variant["synonym"]["value"], ("true", "false"))
        self.assertEqual(variant["synonym"]["role"], "variant")

    def test_property_limit(self):
        result = variants.specs(self.model(), "Catalog", "Cov", rules(), limit=1)
        by_property = {}
        for item in result[1:]:
            by_property.setdefault(item["property"], []).append(item)
        self.assertEqual(len(by_property["ChoiceMode"]), 1)

    def test_kind_limit_from_rules(self):
        result = variants.specs(self.model(), "Catalog", "Cov",
                                rules(maxValuesByKind={"Catalog": 1}))
        self.assertEqual(len([item for item in result[1:]
                              if item["property"] == "ChoiceMode"]), 1)

    def test_manifest(self):
        result = variants.specs(self.model(), "Catalog", "Cov", rules())
        summary = variants.manifest(result)
        self.assertEqual(summary["objects"], len(result))
        self.assertEqual(summary["count"], len(result) - 1)
        self.assertEqual(len(summary["variants"]), len(result) - 1)
        self.assertIn("property", summary["variants"][0])
        self.assertEqual(summary["properties"], 4)
        self.assertEqual(summary["by_property"]["DefaultPresentation"], 2)

    def test_companions_are_applied(self):
        result = variants.specs(
            self.model(), "Catalog", "Cov",
            rules(propertyCompanions={"Hierarchical": {"FoldersOnTop": "true"}}))
        variant = next(item for item in result[1:]
                       if item["property"] == "Hierarchical")
        self.assertEqual(variant["companions"], {"FoldersOnTop": "true"})
        overrides = {name: value for name, value in variant["overrides"]}
        self.assertIn("FoldersOnTop", overrides)
        self.assertEqual(overrides["FoldersOnTop"]["inner"], "true")
        self.assertIn('"companions":{"FoldersOnTop":"true"}', variant["marker"])

    def test_companions_by_kind_and_value(self):
        result = variants.specs(
            self.model(), "Catalog", "Cov",
            rules(propertyDependencies={"Catalog": {"ChoiceMode": {
                "BothWays": {"Hierarchical": "true"}}}}))
        both = next(item for item in result[1:]
                    if item["property"] == "ChoiceMode"
                    and item["synonym"]["value"] == "BothWays")
        quick = next(item for item in result[1:]
                     if item["property"] == "ChoiceMode"
                     and item["synonym"]["value"] == "QuickChoice")
        self.assertEqual(both["companions"], {"Hierarchical": "true"})
        self.assertEqual(quick["companions"], {})

    def test_same_as_default_flag(self):
        result = variants.specs(self.model(), "Catalog", "Cov", rules())
        hierarchical = [item for item in result[1:]
                        if item["property"] == "Hierarchical"]
        flags = {item["synonym"]["value"]: item["same_as_default"]
                 for item in hierarchical}
        self.assertTrue(flags["false"])
        self.assertFalse(flags["true"])

    def test_explicit_values_override_domain(self):
        result = variants.specs(self.model(), "Catalog", "Cov",
                                rules(propertyValues={"DefaultPresentation": ["CovPresentation"]}))
        masks = [item for item in result[1:] if item["property"] == "DefaultPresentation"]
        self.assertEqual(len(masks), 1)
        self.assertEqual(masks[0]["synonym"]["value"], "CovPresentation")

    def test_required_values_drop_empty(self):
        result = variants.specs(self.model(), "Catalog", "Cov",
                                rules(requiredValues=["DefaultPresentation"]))
        masks = [item for item in result[1:] if item["property"] == "DefaultPresentation"]
        self.assertEqual([item["synonym"]["value"] for item in masks], ["DefaultPresentation"])

    def test_all_values_removes_all_caps(self):
        many = ["V%d" % i for i in range(15)]
        model = FakeModel(
            kinds={"Catalog": [prop("ChoiceMode", "BigEnum")]},
            enums={"BigEnum": many},
        )
        cfg = rules(maxValuesPerProperty=6, maxValuesByKind={"Catalog": 3},
                    maxValuesByProperty={"ChoiceMode": 4})
        default = [item for item in variants.specs(model, "Catalog", "Cov", cfg)[1:]
                   if item["property"] == "ChoiceMode"]
        self.assertEqual(len(default), 4)
        full = [item for item in variants.specs(
            model, "Catalog", "Cov", cfg, all_values=True)[1:]
            if item["property"] == "ChoiceMode"]
        self.assertEqual(len(full), 15)
        explicit = [item for item in variants.specs(
            model, "Catalog", "Cov", cfg, limit=2, all_values=True)[1:]
            if item["property"] == "ChoiceMode"]
        self.assertEqual(len(explicit), 2)


class RealRules(unittest.TestCase):
    def test_rules_load(self):
        data = variants.load_rules()
        self.assertIn("Name", data["excludedProperties"])
        self.assertGreater(data["maxValuesPerProperty"], 0)


if __name__ == "__main__":
    unittest.main()
