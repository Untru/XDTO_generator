"""Юнит-тесты генератора расширений конфигурации (CFE) и свойств 8.5.4."""

from __future__ import annotations

import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from xgen import children as child_mod
from xgen import cli, generate, lint, paths, versioning
from xgen.cases import extensions
from xgen.errors import GenerateError


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def _read_xml(path: Path) -> ET.Element:
    return ET.fromstring(path.read_text(encoding="utf-8-sig"))


def _find_text(root: ET.Element, name: str) -> str | None:
    for el in root.iter():
        if _local(el.tag) == name:
            return el.text or ""
    return None


class ExtensionTemplates(unittest.TestCase):
    def test_templates_are_clean_of_guids_and_literals(self):
        folder = paths.TEMPLATES / "Extensions"
        self.assertTrue(folder.is_dir())
        files = sorted(folder.glob("*.xml"))
        self.assertGreaterEqual(len(files), 5)
        for path in files:
            with self.subTest(template=path.name):
                row = lint.audit_file(path)
                self.assertEqual(row["guids"], 0)
                self.assertEqual(row["literals"], 0, row["literal_samples"])

    def test_profile_loads_all_expected_keys(self):
        profile = extensions.load_profile()
        self.assertEqual(profile["purposes"], ["Patch", "Customization", "AddOn"])
        self.assertEqual(
            profile["enums"]["ActionOnExtensionCheckFailure"],
            ["Error", "Warning", "Ignore", "Auto"])
        self.assertEqual(
            profile["enums"]["TypeReductionMode"],
            ["TransformValues", "DeleteData", "Deny"])


class ExtensionGeneration(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="xgen-ext-test-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_purposes_and_root_properties(self):
        for purpose in ("Patch", "Customization", "AddOn"):
            with self.subTest(purpose=purpose):
                out = self.tmp / purpose
                written = extensions.build_extension(
                    out, name="ТестРасш", prefix="ТР_",
                    purpose=purpose, xml_version="2.20",
                    keep_mapping_by_ids=False)
                self.assertTrue(written)
                cfg = _read_xml(out / "Configuration.xml")
                self.assertEqual(_find_text(cfg, "ObjectBelonging"), "Adopted")
                self.assertEqual(_find_text(cfg, "ConfigurationExtensionPurpose"), purpose)
                self.assertEqual(_find_text(cfg, "NamePrefix"), "ТР_")
                self.assertEqual(
                    _find_text(cfg, "KeepMappingToExtendedConfigurationObjectsByIDs"),
                    "false")
                self.assertEqual(
                    _find_text(cfg, "ConfigurationExtensionCompatibilityMode"),
                    "Version8_3_27")
                self.assertIn("Role.ОсновнаяРоль",
                              (out / "Configuration.xml").read_text(encoding="utf-8-sig"))
                # В 2.20 не должно быть свойств устойчивости 8.5.4 и Caption.
                self.assertIsNone(_find_text(cfg, "Caption"))
                self.assertIsNone(_find_text(cfg, "ActionOnConfigurationObjectMissing"))

    def test_version_221_has_caption_without_resilience(self):
        out = self.tmp / "v221"
        extensions.build_extension(out, name="ТестРасш", prefix="ТР_",
                                   xml_version="2.21")
        text = (out / "Configuration.xml").read_text(encoding="utf-8-sig")
        cfg = _read_xml(out / "Configuration.xml")
        self.assertIn('xmlns:pal="http://v8.1c.ru/8.1/data/ui/colors/palette"', text)
        self.assertIn('version="2.21"', text)
        self.assertIsNotNone(_find_text(cfg, "Caption"))
        self.assertIsNotNone(_find_text(cfg, "ShortCaption"))
        self.assertIsNone(_find_text(cfg, "ActionOnConfigurationObjectMissing"))

    def test_version_222_includes_all_five_resilience_properties(self):
        out = self.tmp / "v222"
        custom = {
            "actionOnConfigurationObjectMissing": "Ignore",
            "actionOnConfigurationExtensionChangeError": "Error",
            "defaultExtensionPropertyCheckAction": "Auto",
            "typeReductionByConfigurationExtensionMode": "DeleteData",
            "actionOnExtendedConfigurationObjectsMissing": {
                "adoptedObject": "Ignore",
                "notifiedObject": "Auto",
                "checkedObject": "Warning",
                "extendedObject": "Error",
            },
        }
        extensions.build_extension(
            out, name="ТестРасш", prefix="ТР_", purpose="AddOn",
            xml_version="2.22", resilience=custom)
        cfg = _read_xml(out / "Configuration.xml")
        self.assertEqual(_find_text(cfg, "ActionOnConfigurationObjectMissing"), "Ignore")
        self.assertEqual(_find_text(cfg, "DefaultExtensionPropertyCheckAction"), "Auto")
        self.assertEqual(
            _find_text(cfg, "TypeReductionByConfigurationExtensionMode"), "DeleteData")
        self.assertEqual(_find_text(cfg, "AdoptedObject"), "Ignore")
        self.assertEqual(_find_text(cfg, "NotifiedObject"), "Auto")
        self.assertEqual(_find_text(cfg, "CheckedObject"), "Warning")
        self.assertEqual(_find_text(cfg, "ExtendedObject"), "Error")

        form_meta = _read_xml(
            out / "Catalogs" / "БазовыйСправочник" / "Forms" / "ФормаЭлемента.xml")
        self.assertEqual(
            _find_text(form_meta, "ActionOnConfigurationObjectMissing"), "Ignore")
        self.assertEqual(
            _find_text(form_meta, "ActionOnConfigurationExtensionChangeError"), "Error")

    def test_adopted_objects_children_baseform_and_own_objects(self):
        out = self.tmp / "full"
        extensions.build_extension(
            out, name="ТестРасш", prefix="ТР_", xml_version="2.22")
        cat = _read_xml(out / "Catalogs" / "БазовыйСправочник.xml")
        self.assertEqual(_find_text(cat, "ObjectBelonging"), "Adopted")
        self.assertTrue(_find_text(cat, "ExtendedConfigurationObject"))
        child_tags = {_local(el.tag) for el in cat.iter()}
        self.assertTrue({"Attribute", "TabularSection", "Form", "Command"} <= child_tags)
        self.assertIn("ТР_Реквизит", (out / "Catalogs" / "БазовыйСправочник.xml").read_text(encoding="utf-8-sig"))
        self.assertIn("ТР_ТабличнаяЧасть", (out / "Catalogs" / "БазовыйСправочник.xml").read_text(encoding="utf-8-sig"))
        self.assertIn("ТР_Команда", (out / "Catalogs" / "БазовыйСправочник.xml").read_text(encoding="utf-8-sig"))

        doc = _read_xml(out / "Documents" / "БазовыйДокумент.xml")
        self.assertEqual(_find_text(doc, "ObjectBelonging"), "Adopted")
        self.assertIn("ТР_РеквизитДокумента", (out / "Documents" / "БазовыйДокумент.xml").read_text(encoding="utf-8-sig"))

        mod = _read_xml(out / "CommonModules" / "БазовыйМодуль.xml")
        self.assertEqual(_find_text(mod, "ObjectBelonging"), "Adopted")

        enum = _read_xml(out / "Enums" / "БазовоеПеречисление.xml")
        self.assertEqual(_find_text(enum, "ObjectBelonging"), "Adopted")
        ev = next(el for el in enum.iter() if _local(el.tag) == "EnumValue")
        self.assertEqual(_find_text(ev, "ObjectBelonging"), "Adopted")
        self.assertEqual(_find_text(ev, "Name"), "Значение1")

        role = _read_xml(out / "Roles" / "БазоваяРоль.xml")
        self.assertEqual(_find_text(role, "ObjectBelonging"), "Adopted")
        self.assertEqual(_find_text(role, "Property"), "Rights")
        self.assertEqual(_find_text(role, "State"), "Extended")

        form_body = _read_xml(
            out / "Catalogs" / "БазовыйСправочник" / "Forms"
            / "ФормаЭлемента" / "Ext" / "Form.xml")
        self.assertIsNotNone(next(
            (el for el in form_body.iter() if _local(el.tag) == "BaseForm"), None))
        label = next(el for el in form_body.iter() if _local(el.tag) == "LabelDecoration")
        self.assertGreaterEqual(int(label.attrib["id"]), 1000000)
        self.assertEqual(label.attrib["name"], "ТР_Надпись")

        own_mod = _read_xml(out / "CommonModules" / "ТР_СвойМодуль.xml")
        self.assertIsNone(_find_text(own_mod, "ObjectBelonging"))
        own_cat = _read_xml(out / "Catalogs" / "ТР_СвойСправочник.xml")
        self.assertIsNone(_find_text(own_cat, "ObjectBelonging"))

    def test_base_dir_uuids_are_extracted(self):
        base_dir = self.tmp / "base"
        ext_dir = self.tmp / "ext"
        objects = [
            ("CommonModule", "БазовыйМодуль"),
            ("Catalog", "БазовыйСправочник"),
            ("Document", "БазовыйДокумент"),
            ("Enum", "БазовоеПеречисление"),
            ("Role", "БазоваяРоль"),
        ]
        custom_children = {
            ("Catalog", "БазовыйСправочник"): {
                "forms": [child_mod.child_data(
                    "Form", "ФормаЭлемента", "Catalog", "БазовыйСправочник")]
            },
            ("Enum", "БазовоеПеречисление"): {
                "enumValues": [child_mod.child_data(
                    "EnumValue", "Значение1", "Enum", "БазовоеПеречисление")]
            },
        }
        with versioning.use("2.20"):
            generate.build_configuration(
                base_dir, objects, name="База", xml_version="2.20",
                object_children=custom_children)
        extensions.build_extension(
            ext_dir, name="ТестРасш", prefix="ТР_",
            base_dir=base_dir, xml_version="2.20")
        base_cat_uuid = _read_xml(
            base_dir / "Catalogs" / "БазовыйСправочник.xml").find(
            ".//{*}Catalog").attrib["uuid"]
        ext_cat = _read_xml(ext_dir / "Catalogs" / "БазовыйСправочник.xml")
        self.assertEqual(
            _find_text(ext_cat, "ExtendedConfigurationObject"), base_cat_uuid)

    def test_deterministic_bytes_on_rebuild(self):
        first = self.tmp / "det1"
        second = self.tmp / "det2"
        extensions.build_extension(first, name="ТестРасш", prefix="ТР_", xml_version="2.22")
        extensions.build_extension(second, name="ТестРасш", prefix="ТР_", xml_version="2.22")
        map1 = {p.relative_to(first): p.read_bytes()
                for p in first.rglob("*") if p.is_file()}
        map2 = {p.relative_to(second): p.read_bytes()
                for p in second.rglob("*") if p.is_file()}
        self.assertEqual(map1, map2)

    def test_invalid_purpose_and_resilience_rejected(self):
        with self.assertRaises(GenerateError):
            extensions.build_extension(self.tmp / "bad1", purpose="Invalid")
        with self.assertRaises(GenerateError):
            extensions.build_extension(
                self.tmp / "bad2", xml_version="2.22",
                resilience={"actionOnConfigurationObjectMissing": "Nope"})

    def test_cli_gen_extension(self):
        out = self.tmp / "cli_ext"
        rc = cli.main([
            "gen", "extension", "--name", "КлиРасш", "--prefix", "КР_",
            "--purpose", "Patch", "--xml-version", "2.22",
            "--dst", str(out),
        ])
        self.assertEqual(rc, 0)
        cfg = _read_xml(out / "Configuration.xml")
        self.assertEqual(_find_text(cfg, "Name"), "КлиРасш")
        self.assertEqual(_find_text(cfg, "ConfigurationExtensionPurpose"), "Patch")
        self.assertEqual(_find_text(cfg, "NamePrefix"), "КР_")


if __name__ == "__main__":
    unittest.main()
