"""Богатые тела общих макетов по значениям `TemplateType`."""

import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from xgen import versioning
from xgen.bodies import templates as template_bodies
from xgen.cases import templates as template_cases
from xgen.cli import main as cli_main

EXPECTED_TYPES = (
    "DataCompositionSchema",
    "DataCompositionAppearanceTemplate",
    "HTMLDocument",
    "TextDocument",
    "BinaryData",
    "GraphicalSchema",
    "GeographicalSchema",
)


class Registry(unittest.TestCase):
    def test_all_major_types_registered(self):
        types = template_bodies.template_types()
        for tpl_type in EXPECTED_TYPES:
            self.assertIn(tpl_type, types)
        self.assertEqual(template_bodies.states(),
                         ["minimal", "filled", "varied"])

    def test_unknown_type_and_state_fail(self):
        with self.assertRaises(template_bodies.BodyError):
            template_bodies.template_files("UnknownType", "filled")
        with self.assertRaises(template_bodies.BodyError):
            template_bodies.template_files("TextDocument", "broken")

    def test_spreadsheet_reuses_existing_producer(self):
        files = template_bodies.template_files("SpreadsheetDocument", "filled")
        self.assertEqual(list(files), ["Ext/Template.xml"])
        self.assertIn(b"<width>197</width>", files["Ext/Template.xml"])


class Bodies(unittest.TestCase):
    def test_xml_bodies_are_well_formed_and_bom_crlf(self):
        xml_types = (
            "DataCompositionSchema",
            "DataCompositionAppearanceTemplate",
            "GraphicalSchema",
            "GeographicalSchema",
        )
        for tpl_type in xml_types:
            for state in ("minimal", "filled", "varied"):
                with self.subTest(tpl_type=tpl_type, state=state):
                    files = template_bodies.template_files(
                        tpl_type, state, name="Tpl_%s_%s" % (tpl_type, state))
                    data = files["Ext/Template.xml"]
                    self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
                    self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
                    self.assertFalse(data.endswith(b"\n"))
                    root = ET.fromstring(data.decode("utf-8-sig"))
                    self.assertTrue(root.tag)

    def test_dcs_filled_has_rich_schema(self):
        data = template_bodies.template_files(
            "DataCompositionSchema", "filled")["Ext/Template.xml"]
        text = data.decode("utf-8-sig")
        for tag in ("<dataSource>", 'xsi:type="DataSetQuery"', "<query>",
                    "<field ", "<totalField>", "<parameter>",
                    "<dcsset:selection>", "<dcsset:order>",
                    "<dcsset:conditionalAppearance>"):
            self.assertIn(tag, text)

    def test_dcsat_filled_has_style_items(self):
        data = template_bodies.template_files(
            "DataCompositionAppearanceTemplate", "filled")["Ext/Template.xml"]
        text = data.decode("utf-8-sig")
        self.assertIn("<AppearanceTemplate ", text)
        self.assertIn("ЗаголовокГруппировки", text)
        self.assertIn("ЦветФона", text)

    def test_html_document_has_meta_and_page(self):
        files = template_bodies.template_files("HTMLDocument", "filled")
        self.assertEqual(sorted(files),
                         ["Ext/Template.xml", "Ext/Template/ru.html"])
        self.assertIn("<Page>ru</Page>",
                      files["Ext/Template.xml"].decode("utf-8-sig"))
        html = files["Ext/Template/ru.html"].decode("utf-8-sig")
        self.assertIn("<h1>Заголовок</h1>", html)

    def test_text_and_binary_states_differ(self):
        for tpl_type, rel in (("TextDocument", "Ext/Template.txt"),
                              ("BinaryData", "Ext/Template.bin")):
            payloads = [
                template_bodies.template_files(tpl_type, state)[rel]
                for state in ("minimal", "filled", "varied")
            ]
            self.assertEqual(len(set(payloads)), 3)
            self.assertTrue(all(payloads))
            if tpl_type == "TextDocument":
                self.assertTrue(all(p.startswith(b"\xef\xbb\xbf")
                                    for p in payloads))

    def test_versioning_adds_palette_namespace(self):
        with versioning.use("2.21"):
            dcs = template_bodies.template_files(
                "DataCompositionSchema", "filled")["Ext/Template.xml"]
            dcsat = template_bodies.template_files(
                "DataCompositionAppearanceTemplate",
                "filled")["Ext/Template.xml"]
            graph = template_bodies.template_files(
                "GraphicalSchema", "filled", name="G")["Ext/Template.xml"]
        self.assertIn(b'xmlns:pal="http://v8.1c.ru/8.1/data/ui/colors/palette"',
                      dcs)
        self.assertIn(b'xmlns:pal="http://v8.1c.ru/8.1/data/ui/colors/palette"',
                      dcsat)
        self.assertIn(b'xmlns:pal="http://v8.1c.ru/8.1/data/ui/colors/palette"',
                      graph)
        self.assertIn(b'version="2.21"', graph)


class CasesAndCli(unittest.TestCase):
    def test_cases_are_unique_and_deterministic(self):
        items = template_cases.cases()
        self.assertEqual(len(items), len(EXPECTED_TYPES) * 3)
        first = [template_cases.spec(item) for item in items]
        second = [template_cases.spec(item) for item in items]
        self.assertEqual(first, second)
        self.assertEqual(len({s["name"] for s in first}), len(first))
        self.assertTrue(all(s["name"].startswith("CommonTemplate_")
                            for s in first))

    def test_metadata_sets_template_type(self):
        case = next(item for item in template_cases.cases()
                    if item["template_type"] == "GeographicalSchema"
                    and item["state"] == "filled")
        xml = template_cases.render_metadata(case, xml_version="2.20")
        self.assertIn("<TemplateType>GeographicalSchema</TemplateType>", xml)

    def test_cli_gen_templates(self):
        with tempfile.TemporaryDirectory() as directory:
            code = cli_main(["gen", "templates", "--dst", directory])
            self.assertEqual(code, 0)
            root = Path(directory) / "CommonTemplates"
            self.assertEqual(len(list(root.glob("*.xml"))),
                             len(EXPECTED_TYPES) * 3)


if __name__ == "__main__":
    unittest.main()
