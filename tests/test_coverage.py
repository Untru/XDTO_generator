"""Карта покрытия: свойства без домена и тела без продюсера видны явно."""

import unittest

from xgen import coverage
from xgen.model.xdto import Property


def prop(name, type_name, prefix="d4p1", is_list=False):
    return Property(name, type_name, prefix, is_list, False, None,
                    -1 if is_list else 1)


class FakeModel:
    def __init__(self, kinds, enums=None):
        self.kinds = kinds
        self.enums = enums or {}

    def properties(self, kind):
        return self.kinds.get(kind, [])

    def enum_values(self, name):
        return self.enums.get(name, [])


class KindReport(unittest.TestCase):
    def model(self):
        return FakeModel({"Catalog": [
            prop("Name", "string"),
            prop("Hierarchical", "boolean"),
            prop("ChoiceMode", "ChoiceMode"),
            prop("Weird", "UnknownType"),
            prop("Owners", "MDListType", is_list=True),
            prop("ObjectModule", "ExternalProperty"),
        ]}, enums={"ChoiceMode": ["BothWays"]})

    def test_unknown_property_is_reported(self):
        report = coverage.kind_report(self.model(), "Catalog")
        names = [item["name"] for item in report["unknown"]]
        self.assertIn("Weird", names)
        self.assertNotIn("Hierarchical", names)
        self.assertEqual(report["unknown"][0]["reason"], "нет провайдера типа")

    def test_lists_and_external_are_not_unknown(self):
        report = coverage.kind_report(self.model(), "Catalog")
        names = [item["name"] for item in report["unknown"]]
        self.assertNotIn("Owners", names)
        self.assertIn("ObjectModule", report["external"])

    def test_external_body_without_producer(self):
        report = coverage.kind_report(self.model(), "Catalog")
        self.assertIn("ObjectModule", report["external_covered"])

    def test_inline_producers_are_kind_specific(self):
        self.assertIn("Predefined", coverage.body_producers("Catalog"))
        self.assertNotIn("Predefined", coverage.body_producers("Document"))
        self.assertIn("Template", coverage.body_producers("Template"))
        self.assertIn("Template", coverage.body_producers("CommonTemplate"))

    def test_excluded_854_extension_and_legacy_properties(self):
        model = FakeModel({
            "CommonModule": [
                prop("Client", "boolean"),
                prop("ActionOnConfigurationObjectMissing",
                     "ActionOnExtensionCheckFailure"),
            ],
            "Configuration": [
                prop("ActionOnExtendedConfigurationObjectsMissing",
                     "CorrespondenceMissingActions"),
                prop("DefaultExtensionPropertyCheckAction",
                     "ActionOnExtensionCheckFailure"),
                prop("TypeReductionByConfigurationExtensionMode",
                     "TypeReductionMode"),
            ],
        })
        self.assertEqual(coverage.report(model)["gaps"], {})

    def test_report_totals(self):
        document = coverage.report(self.model())
        self.assertEqual(document["kinds"], 1)
        self.assertEqual(len(document["gaps"]["Catalog"]), 1)

    def test_summary_mentions_unknown(self):
        lines = coverage.summary_lines(coverage.report(self.model()))
        self.assertTrue(any("Weird" in line for line in lines))

    def test_excluded_external_body_is_not_covered_or_unknown(self):
        model = FakeModel({"Configuration": [
            prop("ApplicationModule", "ExternalProperty"),
            prop("Logo", "ExternalProperty"),
        ]})
        report = coverage.kind_report(model, "Configuration")
        self.assertEqual(report["external_covered"], ["Logo"])
        self.assertEqual(report["external_unknown"], [])
        self.assertEqual([item["name"] for item in
                          report["external_excluded"]],
                         ["ApplicationModule"])
        self.assertIn("ApplicationModule",
                      report["external_excluded"][0]["reason"])

    def test_property_with_only_refused_values_is_not_unknown(self):
        """Свойство, где платформа отвергла все значения, — не пробел."""
        from unittest import mock

        model = FakeModel({"Catalog": [prop("Weird", "UnknownType")]})
        table = {("Catalog", "Weird"): {"x": "платформа не принимает"}}
        with mock.patch.object(coverage.values, "domains",
                               return_value=["x"]), \
                mock.patch.object(coverage.values, "describe",
                                  return_value="x"), \
                mock.patch.object(coverage, "refused_values",
                                  return_value=table):
            report = coverage.kind_report(model, "Catalog")
        self.assertEqual(report["unknown"], [])
        self.assertEqual(report["refused"], [{
            "property": "Weird", "value": "x",
            "reason": "платформа не принимает"}])


class RealModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from xgen.model import platform, xdto
        cls.model = xdto.XDToModel.from_platform_bin(platform.find())

    def test_report_builds(self):
        document = coverage.report(self.model)
        self.assertGreaterEqual(document["kinds"], 50)
        self.assertGreater(document["properties"], 500)
        self.assertGreater(document["properties_with_domain"], 600)


if __name__ == "__main__":
    unittest.main()
