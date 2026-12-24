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
        self.assertIn("Logo", properties)
        self.assertIn("HomePageWorkArea", properties)
        self.assertIn("ParentConfigurations", properties)
        self.assertEqual(len(properties) - 1, 74)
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

    def test_root_body_files_are_written(self):
        specs = configuration.specs(
            self.model, limit=4, bodies=True, body="Logo")
        self.assertTrue(all(item["property"] in (None, "Logo")
                            for item in specs))
        case = next(item for item in specs
                    if item.get("body", {}).get("state") == "filled")
        with tempfile.TemporaryDirectory() as directory:
            configuration.build_matrix(
                directory, self.model, limit=4, bodies=True, body="Logo")
            root = Path(directory) / case["name"]
            self.assertTrue((root / "Ext" / "Logo.xml").is_file())
            self.assertTrue((root / "Ext" / "Logo" / "Picture.png").is_file())

    def test_unknown_root_body_is_error(self):
        from xgen.pair import configuration as pair_configuration

        with self.assertRaises(configuration.ConfigurationCaseError):
            configuration.specs(
                self.model, limit=1, bodies=True, body="NoSuchBody")
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(configuration.ConfigurationCaseError):
                pair_configuration.build(
                    directory, self.model, bodies=True,
                    properties=["NoSuchBody"])

    def test_pair_root_body_files_differ(self):
        from xgen.pair import configuration as pair_configuration

        with tempfile.TemporaryDirectory() as directory:
            document = pair_configuration.build(
                directory, self.model, limit=1, properties=["Logo"])
            self.assertTrue(document["cases"])
            for item in document["cases"]:
                self.assertEqual(item["property"], "Body.Logo")
                self.assertTrue(item["files"])
                for relative in item["files"]:
                    left = Path(directory) / item["left"] / relative
                    right = Path(directory) / item["right"] / relative
                    left_bytes = (left.read_bytes()
                                  if left.is_file() else None)
                    right_bytes = (right.read_bytes()
                                   if right.is_file() else None)
                    self.assertNotEqual(left_bytes, right_bytes)

    def test_cli_forwards_configuration_body_flags(self):
        import contextlib
        import io
        from types import SimpleNamespace
        from unittest import mock

        from xgen.cases import configuration as configuration_cases
        from xgen.commands import gen
        from xgen.pair import configuration as pair_configuration

        def args(what, **options):
            data = {
                "what": what, "kind": "Configuration", "name": None,
                "dst": Path("unused"), "version": "8.3.27.2170",
                "xml_version": "2.20", "limit": 1, "compatibility": None,
                "bodies": False, "body": None, "property": None,
                "left": None, "right": None, "ram": False,
                "verify": False, "edge_values": False, "out": None,
            }
            data.update(options)
            return SimpleNamespace(**data)

        output = io.StringIO()
        with mock.patch.object(gen, "_model", return_value=self.model), \
                mock.patch.object(
                    configuration_cases, "build_matrix",
                    return_value={"objects": 1}) as matrix_build:
            with contextlib.redirect_stdout(output):
                code = gen.run(args(
                    "matrix", bodies=True, body="Logo"))
        self.assertEqual(code, 0)
        self.assertTrue(matrix_build.call_args.kwargs["bodies"])
        self.assertEqual(matrix_build.call_args.kwargs["body"], "Logo")

        with mock.patch.object(gen, "_model", return_value=self.model), \
                mock.patch.object(
                    pair_configuration, "build",
                    return_value={"objects": 1}) as pair_build:
            with contextlib.redirect_stdout(output):
                code = gen.run(args("pair", bodies=True, body="Logo"))
        self.assertEqual(code, 0)
        self.assertEqual(pair_build.call_args.kwargs["properties"], ["Logo"])
        self.assertTrue(pair_build.call_args.kwargs["bodies"])

    def test_cli_unknown_configuration_body_fails(self):
        import contextlib
        import io
        from types import SimpleNamespace
        from unittest import mock

        from xgen.commands import gen

        output = io.StringIO()
        for what in ("matrix", "pair"):
            args = SimpleNamespace(
                what=what, kind="Configuration", name=None,
                dst=Path("unused"), version="8.3.27.2170",
                xml_version="2.20", limit=1, compatibility=None,
                bodies=False, body="NoSuchBody", property=None,
                left=None, right=None, ram=False, verify=False,
                edge_values=False, out=None)
            with mock.patch.object(gen, "_model", return_value=self.model):
                with contextlib.redirect_stdout(output), \
                        contextlib.redirect_stderr(output):
                    code = gen.run(args)
            self.assertEqual(code, 2, what)
            self.assertIn("NoSuchBody", output.getvalue())


if __name__ == "__main__":
    unittest.main()
