"""«Голый» объект и разбор выгрузки: чистые части пробы дефолтов."""

import os
import tempfile
import unittest
from pathlib import Path

from xgen import defaults_probe as probe
from xgen.model import platform

EXPORTED = """<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses"
                xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
\t<Catalog uuid="11111111-1111-1111-1111-111111111111">
\t\t<Properties>
\t\t\t<Name>CovDefaults</Name>
\t\t\t<Synonym/>
\t\t\t<Comment/>
\t\t\t<Hierarchical>false</Hierarchical>
\t\t\t<Owners/>
\t\t\t<MaxValue xsi:nil="true"/>
\t\t</Properties>
\t\t<ChildObjects>
\t\t\t<Form>Форма</Form>
\t\t\t<Attribute>Реквизит</Attribute>
\t\t\t<Form>Ещё</Form>
\t\t</ChildObjects>
\t</Catalog>
</MetaDataObject>
"""


class BareObject(unittest.TestCase):
    HEADER = ('<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses" '
              'xmlns:xr="http://v8.1c.ru/8.3/xcf/readable" version="2.20">')

    def test_without_roles_has_no_internal_info(self):
        text = probe.bare_object("Role", self.HEADER, "Cov", "uuid-1",
                                 with_synonym=True, with_children=True)
        self.assertNotIn("<InternalInfo>", text)
        self.assertIn('<Role uuid="uuid-1">', text)
        self.assertIn("<ChildObjects/>", text)

    def test_with_roles_has_deterministic_types(self):
        roles = [["CatalogObject", "Object"], ["CatalogRef", "Ref"]]
        first = probe.bare_object("Catalog", self.HEADER, "Cov", "uuid-1",
                                  with_synonym=False, with_children=True,
                                  roles=roles)
        second = probe.bare_object("Catalog", self.HEADER, "Cov", "uuid-1",
                                   with_synonym=False, with_children=True,
                                   roles=roles)
        self.assertEqual(first, second)
        self.assertIn('<xr:GeneratedType name="CatalogObject.Cov" category="Object">', first)
        self.assertEqual(first.count("<xr:TypeId>"), 2)
        self.assertNotEqual(
            first.split("<xr:TypeId>")[1].split("</")[0],
            first.split("<xr:TypeId>")[2].split("</")[0])

    def test_synonym_and_comment(self):
        text = probe.bare_object("Catalog", self.HEADER, "Cov", "u",
                                 with_synonym=True, with_children=True)
        self.assertIn("<Synonym/>", text)
        self.assertIn("<Comment/>", text)

    def test_declaration(self):
        configuration = "<Configuration><ChildObjects>\n\t\t</ChildObjects></Configuration>"
        result = probe.insert_declaration(configuration, "Catalog", "Cov")
        self.assertIn("<Catalog>Cov</Catalog>", result)
        with self.assertRaises(probe.ProbeError):
            probe.insert_declaration("<Configuration/>", "Catalog", "Cov")

    def test_header_and_version(self):
        text = '<MetaDataObject xmlns:x="y" version="2.20">'
        self.assertEqual(probe.header_of(text), text)
        self.assertEqual(probe.xml_version(text), "2.20")


class ParseExport(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "Cov.xml"
        self.path.write_text(EXPORTED, encoding="utf-8")

    def tearDown(self):
        self.directory.cleanup()

    def test_properties_forms(self):
        parsed = probe.parse_export(self.path)
        names = {item["name"]: item for item in parsed["properties"]}
        self.assertNotIn("Name", names)
        self.assertNotIn("Synonym", names)
        self.assertEqual(names["Hierarchical"],
                         {"name": "Hierarchical", "form": "text", "value": "false"})
        self.assertEqual(names["Owners"]["form"], "empty")
        self.assertEqual(names["MaxValue"]["form"], "nil")

    def test_children_are_unique_in_order(self):
        parsed = probe.parse_export(self.path)
        self.assertEqual(parsed["children"], ["Form", "Attribute"])

    def test_kind(self):
        self.assertEqual(probe.parse_export(self.path)["kind"], "Catalog")


class Errors(unittest.TestCase):
    def test_last_error_line_wins(self):
        output = "[INFO] старт\n[ERROR] первая\n[ERROR] вторая\n"
        self.assertEqual(probe.first_error(output), "вторая")

    def test_form_artifact_is_not_a_reason(self):
        self.assertTrue(probe.FORM_ARTIFACT.search(
            "читаемое свойство не соответствует ожидаемому. Текущее X, ожидаемое ChildObjects"))
        self.assertTrue(probe.FORM_ARTIFACT.search(
            "Отсутствует внутренняя информация (узел InternalInfo)"))


@unittest.skipUnless(os.environ.get("XGEN_PROBE_TEST") and platform.candidates(),
                     "дорогой прогон: задайте XGEN_PROBE_TEST=1")
class RealProbe(unittest.TestCase):
    def test_role_probe(self):
        with tempfile.TemporaryDirectory() as work:
            document = probe.probe(platform.ibcmd(), "Role", "Roles",
                                   "CovDefaults", Path(work) / "probe")
        self.assertIsNone(document["refused"])
        self.assertTrue(document["minimal_form"])


if __name__ == "__main__":
    unittest.main()
