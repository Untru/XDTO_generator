"""Корень конфигурации: отдельная конфигурация на каждое свойство."""

import tempfile
import unittest
from pathlib import Path

from xgen.cases import configuration
from xgen.model import platform, xdto


@unittest.skipUnless(platform.candidates(), "платформа 1С не установлена")
class ConfigurationMatrix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = xdto.XDToModel.from_platform_bin(platform.find())

    def test_root_enum_has_newer_compatibility(self):
        from xgen import values
        from xgen.cases import variants

        prop = next(item for item in self.model.properties("Configuration")
                    if item.name == "CompatibilityMode")
        ctx = variants.context("Configuration", "Конфигурация",
                               variants.load_rules())
        domain = [values.describe(value)
                  for value in values.domains(self.model, prop, ctx)]
        self.assertIn("Version8_3_27", domain)
        self.assertIn("Version8_1", domain)

    def test_expected_and_root_field_metadata(self):
        specs = configuration.specs(self.model, limit=1)
        self.assertFalse([item for item in specs
                          if item["property"] ==
                          "RequiredMobileApplicationPermissions"])
        content = next(item for item in specs
                       if item["property"] == "Content")
        self.assertEqual(content["expected"], "stored_external")
        self.assertEqual(content["root_field"], 27)

    def test_content_body_is_external(self):
        specs = configuration.specs(self.model, limit=4)
        content = next(item for item in specs
                       if item["property"] == "Content"
                       and item["described"] == "filled")
        self.assertEqual(content["expected"], "stored_external")
        self.assertIn("Ext/StandaloneConfigurationContent.bin",
                      content["root_files"])
        with tempfile.TemporaryDirectory() as directory:
            configuration.build_matrix(directory, self.model, limit=4)
            body = (Path(directory) / content["name"] / "Ext"
                    / "StandaloneConfigurationContent.bin")
            self.assertTrue(body.is_file())
            self.assertIn("StandaloneContent",
                          body.read_text(encoding="utf-8-sig"))

    def test_base_and_new_properties_are_present(self):
        specs = configuration.specs(self.model, limit=3)
        properties = {item["property"] for item in specs}
        self.assertIn(None, properties)
        self.assertIn("ConfigurationExtensionPurpose", properties)
        self.assertIn("KeepMappingToExtendedConfigurationObjectsByIDs",
                      properties)
        self.assertIn("SynchronousExtensionAndAddInCallUseMode", properties)
        self.assertIn("DefaultConstantForm", properties)
        self.assertEqual(len(properties) - 1, 57)
        self.assertEqual(
            sum(1 for item in specs
                if item["property"] == "MobileApplicationURLs"), 3)
        self.assertEqual(
            sum(1 for item in specs
                if item["property"] == "AllowedIncomingShareRequestTypes"), 3)
        self.assertEqual(
            sum(1 for item in specs
                if item["property"] == "UsedMobileApplicationFunctionalities"),
            3)
        self.assertFalse(
            [item for item in specs
             if item["property"] == "RequiredMobileApplicationPermissions"])
        self.assertEqual(
            sum(1 for item in specs if item["property"] == "Content"), 3)
        self.assertEqual(
            sum(1 for item in specs if item["property"] == "DefaultRoles"), 3)
        self.assertEqual(
            sum(1 for item in specs
                if item["property"] == "DefaultReportForm"), 3)
        self.assertEqual(
            sum(1 for item in specs
                if item["property"] == "CommonSettingsStorage"), 2)

    def test_each_case_is_a_complete_minimal_configuration(self):
        specs = configuration.specs(self.model, limit=1)
        with tempfile.TemporaryDirectory() as directory:
            document = configuration.build_matrix(directory, self.model,
                                                   limit=1)
            root = Path(directory)
            self.assertTrue((root / "_manifest.json").is_file())
            for item in specs:
                case = root / item["name"]
                self.assertTrue((case / "Configuration.xml").is_file())
                self.assertTrue((case / "Languages" / "Русский.xml").is_file())
            self.assertEqual(document["objects"], len(specs))
            new = next(item for item in specs
                       if item["property"] == "ConfigurationExtensionPurpose")
            text = (root / new["name"] / "Configuration.xml").read_text(
                encoding="utf-8-sig")
            self.assertNotIn("<ConfigurationExtensionPurpose>", text)

    def test_functionality_variants_are_distinct_and_names_unique(self):
        specs = configuration.specs(self.model, limit=None)
        names = [item["name"] for item in specs]
        self.assertEqual(len(names), len(set(names)))
        cases = [item for item in specs
                 if item["property"] == "UsedMobileApplicationFunctionalities"]
        self.assertEqual(len(cases), 3)
        markups = [item["overrides"][0]["value"]["inner"]
                   for item in cases]
        self.assertEqual(len(markups), len(set(markups)))

    def test_reference_helpers_are_written(self):
        specs = configuration.specs(self.model, limit=3)
        with tempfile.TemporaryDirectory() as directory:
            configuration.build_matrix(directory, self.model, limit=3)
            root = Path(directory)
            checks = {
                "Content": "CommonForms",
                "DefaultReportForm": "CommonForms",
                "DefaultRoles": "Roles",
                "CommonSettingsStorage": "SettingsStorages",
                "DefaultStyle": "Styles",
                "DefaultInterface": "Interfaces",
                "AdditionalFullTextSearchDictionaries": "Constants",
                "DefaultReportAppearanceTemplate": "CommonTemplates",
            }
            for prop, collection in checks.items():
                case = next(item for item in specs
                            if item["property"] == prop
                            and item["described"] != "empty")
                objects = list((root / case["name"] / collection).glob("*.xml"))
                self.assertTrue(objects, "%s: нет %s" % (prop, collection))


if __name__ == "__main__":
    unittest.main()
