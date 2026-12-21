"""Поддержка всех форматов XDTO из установленных платформ."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from xgen import defaults, generate, values, versioning
from xgen.modelfilter import filter_model
from xgen.model import versions
from xgen.model.xdto import Property


INSTALLED_XML = {
    "8.3.8.1652": "2.1",
    "8.3.12.1714": "2.6",
    "8.3.15.1830": "2.9",
    "8.3.17.1989": "2.10",
    "8.3.18.1741": "2.11",
    "8.3.19.1723": "2.12",
    "8.3.20.1590": "2.13",
    "8.3.21.1622": "2.14",
    "8.3.22.2239": "2.15",
    "8.3.23.2157": "2.16",
    "8.3.24.1667": "2.17",
    "8.3.25.1633": "2.18",
    "8.3.27.2170": "2.20",
    "8.5.4.2072": "2.22",
}


class VersionTable(unittest.TestCase):
    def test_installed_platforms_map_to_their_xml_formats(self):
        for platform_version, xml in INSTALLED_XML.items():
            with self.subTest(platform=platform_version):
                self.assertEqual(versions.xml_version(platform_version), xml)

    def test_old_compatibility_modes(self):
        self.assertEqual(versions.compatibility("2.9"),
                         ("Version8_3_15", "Version8_3_15"))
        self.assertEqual(versions.compatibility("2.18"),
                         ("Version8_3_25", "Version8_3_25"))
        self.assertEqual(versions.compatibility("2.10"),
                         ("Version8_3_17", "Version8_3_17"))

    def test_numeric_version_compare(self):
        self.assertTrue(versioning.at_least("2.10", "2.9"))
        self.assertFalse(versioning.at_least("2.9", "2.21"))
        self.assertTrue(versioning.at_least("2.21", "2.21"))
        self.assertTrue(versioning.at_least("2.22", "2.21"))


class FakeModel:
    def properties(self, kind):
        props = {
            "Configuration": [
                "Name", "Synonym", "Comment", "DefaultRunMode",
                "CompatibilityMode", "ConfigurationExtensionCompatibilityMode",
            ],
            "Catalog": ["Name", "Synonym", "Comment", "Hierarchical",
                        "StandardAttributes"],
            "TabularSection": ["Name", "Synonym", "Comment"],
            "StandardAttributeDescription": ["name", "FillChecking", "Synonym"],
        }.get(kind, [])
        return [Property(name, "string", "", False, False, None, None)
                for name in props]

    def enum_values(self, name):
        if name == "MobileApplicationFunctionalities":
            return ["Biometrics", "Location"]
        return []

    def child_object_order(self, kind):
        return ["Language", "Catalog", "Document"] if kind == "Configuration" else []


class FilterModel(unittest.TestCase):
    def test_extra_properties_and_standard_attributes_are_removed(self):
        text = (
            "\t<Catalog>\n"
            "\t\t<Properties>\n"
            "\t\t\t<Name>A</Name>\n"
            "\t\t\t<Hierarchical>false</Hierarchical>\n"
            "\t\t\t<DataHistory>Use</DataHistory>\n"
            "\t\t\t<StandardAttributes>\n"
            "\t\t\t\t<xr:StandardAttribute name=\"Code\">\n"
            "\t\t\t\t\t<xr:FillChecking>DontCheck</xr:FillChecking>\n"
            "\t\t\t\t\t<xr:TypeReductionMode>TransformValues</xr:TypeReductionMode>\n"
            "\t\t\t\t\t<xr:DataHistory>Use</xr:DataHistory>\n"
            "\t\t\t\t</xr:StandardAttribute>\n"
            "\t\t\t</StandardAttributes>\n"
            "\t\t</Properties>\n"
            "\t\t<ChildObjects>\n"
            "\t\t\t<TabularSection>\n"
            "\t\t\t\t<Properties>\n"
            "\t\t\t\t\t<Name>T</Name>\n"
            "\t\t\t\t\t<LineNumberLength>5</LineNumberLength>\n"
            "\t\t\t\t</Properties>\n"
            "\t\t\t</TabularSection>\n"
            "\t\t</ChildObjects>\n"
            "\t</Catalog>\n"
        )
        result = filter_model(text, FakeModel())
        self.assertIn("<Hierarchical>false</Hierarchical>", result)
        self.assertIn("<Name>T</Name>", result)
        self.assertIn("<xr:FillChecking>DontCheck</xr:FillChecking>", result)
        self.assertNotIn("DataHistory", result)
        self.assertNotIn("TypeReductionMode", result)
        self.assertNotIn("LineNumberLength", result)
        self.assertNotIn("\t\t\t<DataHistory>", result)

    def test_partial_fake_model_does_not_filter(self):
        class Sparse(FakeModel):
            def properties(self, kind):
                return [Property("Hierarchical", "boolean", "", False, False, None, 1)]
        text = "<Catalog>\n<Properties>\n<Name>A</Name>\n<Hierarchical>false</Hierarchical>\n</Properties>\n</Catalog>\n"
        self.assertEqual(filter_model(text, Sparse()), text)


class VersionDefaults(unittest.TestCase):
    def test_contained_objects_depend_on_format(self):
        with versioning.use("2.9"):
            old = defaults.configuration()
        with versioning.use("2.10"):
            new = defaults.configuration()
        self.assertEqual(len(old["containedObjects"]), 6)
        self.assertEqual(len(new["containedObjects"]), 7)

    def test_mobile_functionalities_are_filtered_by_model_enum(self):
        with versioning.use("2.13"):
            data = defaults.configuration(model=FakeModel())
        self.assertEqual([item["name"] for item in data["mobileFunctionalities"]],
                         ["Biometrics", "Location"])

    def test_root_compatibility_enums_are_filtered_for_old_format(self):
        with versioning.use("2.9"):
            old = values.root_enums()["CompatibilityMode"]
        with versioning.use("2.20"):
            new = values.root_enums()["CompatibilityMode"]
        self.assertIn("Version8_3_15", old)
        self.assertIn("Version8_3_8", old)
        self.assertNotIn("Version8_3_16", old)
        self.assertNotIn("Version8_3_27", old)
        self.assertIn("Version8_3_27", new)

    def test_child_order_falls_back_to_canonical_for_old_format(self):
        self.assertEqual(generate._child_order("2.9", FakeModel()),
                         ["Language", "Catalog", "Document"])


class OldFormatGeneration(unittest.TestCase):
    def test_configuration_has_old_version_and_no_new_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            written = generate.build_configuration(
                directory, [("Catalog", "А")], name="Старая",
                model=FakeModel(), version="8.3.15.1830",
                xml_version="2.9")
            root = Path(directory)
            self.assertEqual(len(written), 3)
            text = (root / "Configuration.xml").read_text(encoding="utf-8-sig")
            self.assertIn('version="2.9"', text)
            self.assertIn("<CompatibilityMode>Version8_3_15</CompatibilityMode>",
                          text)
            self.assertIn("<ConfigurationExtensionCompatibilityMode>"
                          "Version8_3_15</ConfigurationExtensionCompatibilityMode>",
                          text)
            self.assertNotIn("<Caption/>", text)
            self.assertNotIn("<DynamicDataRestructuringUseMode>", text)
            self.assertEqual(text.count("<xr:ContainedObject>"), 6)
            catalog = (root / "Catalogs" / "А.xml").read_text(encoding="utf-8-sig")
            self.assertIn('version="2.9"', catalog)
            self.assertNotIn("DataHistory", catalog)


if __name__ == "__main__":
    unittest.main()
