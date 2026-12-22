"""Минимально загружаемые без контроля (`DESIGNER -NoCheck`)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from xgen import generate, minimal
from xgen.model import platform, xdto
from xgen.verify import minimal as verify_minimal

KINDS = ["Language", "Catalog", "Bot", "ExchangePlan", "FunctionalOption",
         "Queue", "PaletteColor"]
CHILDREN = {
    "Catalog": ["Attribute"],
    "ExchangePlan": ["Attribute"],
    "Queue": ["Dimension", "Attribute"],
}


class FakeModel:
    def properties(self, kind):
        return []

    def enum_values(self, name):
        return []

    def child_object_order(self, kind):
        if kind == "Configuration":
            return KINDS
        return CHILDREN.get(kind, [])


class Requirements(unittest.TestCase):
    def test_catalog_needs_generated_types_and_children(self):
        req = minimal.requirements("Catalog")
        self.assertTrue(req["children"])
        self.assertEqual(len(req["roles"]), 5)
        self.assertIsNone(req["this_node"])

    def test_bot_is_minimal_without_children_or_internal_info(self):
        req = minimal.requirements("Bot")
        self.assertFalse(req["children"])
        self.assertEqual(req["roles"], [])
        self.assertIsNone(req["this_node"])

    def test_exchange_plan_needs_this_node(self):
        req = minimal.requirements("ExchangePlan")
        self.assertTrue(req["children"])
        self.assertTrue(req["roles"])
        self.assertTrue(req["this_node"])

    def test_new_8_5_4_kinds_come_from_model(self):
        model = FakeModel()
        self.assertTrue(minimal.requirements("Queue", model)["children"])
        self.assertFalse(
            minimal.requirements("PaletteColor", model)["children"])

    def test_no_check_floor_is_8_3_20(self):
        self.assertFalse(minimal.supports_no_check(None))
        self.assertFalse(minimal.supports_no_check("8.3.15.1830"))
        self.assertFalse(minimal.supports_no_check("8.3.19.1723"))
        self.assertTrue(minimal.supports_no_check("8.3.20"))
        self.assertTrue(minimal.supports_no_check("8.3.20.1590"))
        self.assertTrue(minimal.supports_no_check("8.3.27.2170"))
        self.assertTrue(minimal.supports_no_check("8.5.4.2072"))


class Build(unittest.TestCase):
    def build(self, directory, kinds):
        return minimal.build(
            directory, kinds, model=FakeModel(), version="8.3.27.2170",
            xml_version="2.20")

    def test_catalog_contains_only_required_xml(self):
        with tempfile.TemporaryDirectory() as directory:
            document = self.build(directory, ["Catalog"])
            root = Path(directory)
            catalog = (root / "Catalogs" / "Catalog.xml").read_text(
                encoding="utf-8-sig")
            self.assertIn('<Catalog uuid="', catalog)
            self.assertIn("<Name>Catalog</Name>", catalog)
            self.assertIn('<xr:GeneratedType name="CatalogObject.Catalog"',
                          catalog)
            self.assertIn("<ChildObjects/>", catalog)
            self.assertNotIn("<Synonym", catalog)
            self.assertNotIn("<Comment", catalog)
            self.assertNotIn("CodeLength", catalog)
            configuration = (root / "Configuration.xml").read_text(
                encoding="utf-8-sig")
            self.assertIn("<Catalog>Catalog</Catalog>", configuration)
            self.assertEqual(document["objects"], 1)
            self.assertEqual(document["entries"][0]["kind"], "Catalog")

    def test_bot_has_no_internal_info_or_children(self):
        with tempfile.TemporaryDirectory() as directory:
            self.build(directory, ["Bot"])
            bot = (Path(directory) / "Bots" / "Bot.xml").read_text(
                encoding="utf-8-sig")
            self.assertIn("<Name>Bot</Name>", bot)
            self.assertNotIn("<InternalInfo>", bot)
            self.assertNotIn("<ChildObjects/>", bot)
            self.assertNotIn("GeneratedType", bot)

    def test_exchange_plan_has_this_node(self):
        with tempfile.TemporaryDirectory() as directory:
            self.build(directory, ["ExchangePlan"])
            plan = (Path(directory) / "ExchangePlans"
                    / "ExchangePlan.xml").read_text(encoding="utf-8-sig")
            self.assertIn("<xr:ThisNode>", plan)
            self.assertIn("<ChildObjects/>", plan)
            self.assertIn('<xr:GeneratedType name="ExchangePlanObject.',
                          plan)

    def test_deterministic(self):
        with tempfile.TemporaryDirectory() as directory:
            first = self.build(Path(directory) / "one", ["Catalog"])
            second = self.build(Path(directory) / "two", ["Catalog"])
            self.assertEqual(first["entries"], second["entries"])
            one = (Path(directory) / "one" / "Catalogs"
                   / "Catalog.xml").read_bytes()
            two = (Path(directory) / "two" / "Catalogs"
                   / "Catalog.xml").read_bytes()
            self.assertEqual(one, two)

    def test_configuration_only_root(self):
        with tempfile.TemporaryDirectory() as directory:
            document = self.build(directory, ["Configuration"])
            self.assertEqual(document["objects"], 0)
            self.assertTrue((Path(directory) / "Configuration.xml").is_file())


@unittest.skipUnless(platform.candidates(), "платформа 1С не установлена")
class PlatformCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.version = platform.version_for_xml("2.20")
            cls.designer = platform.designer(cls.version)
            cls.model = xdto.XDToModel.from_platform_bin(
                platform.find(cls.version))
        except Exception as error:  # noqa: BLE001 - skip без нужной платформы
            raise unittest.SkipTest(str(error))
        if not minimal.supports_no_check(cls.version):
            raise unittest.SkipTest("нет -NoCheck до 8.3.20")

    def test_all_kinds_load_and_dump_without_check(self):
        kinds = generate.resolve_kinds("all", self.model, "2.20")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "set"
            document = minimal.build(
                root, kinds, model=self.model, version=self.version,
                xml_version="2.20")
            self.assertEqual(document["objects"], len(kinds))
            result = verify_minimal.verify(
                self.designer, root, Path(directory) / "work",
                set_name="minimal-unchecked", platform_version=self.version,
                xml_version="2.20")
            self.assertEqual(result["evidence"]["status"],
                             "platform_accepted")
            self.assertEqual(result["evidence"]["tool"], "DESIGNER")
            exported = {item["path"] for item in result["export_files"]}
            self.assertIn("Catalogs/Catalog.xml", exported)
            self.assertIn("ExchangePlans/ExchangePlan.xml", exported)


if __name__ == "__main__":
    unittest.main()
