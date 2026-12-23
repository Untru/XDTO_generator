"""Покрытие по набору: статусы тел из фактических файлов и манифеста."""

import json
import tempfile
import unittest
from pathlib import Path

from xgen import coverage_set
from xgen.bodies import files as body_files
from xgen.proof import manifest


class Property:
    def __init__(self, name, type_name="ExternalProperty"):
        self.name = name
        self.type_name = type_name


class Model:
    def properties(self, kind):
        rows = [Property(name) for name in
                ("ObjectModule", "ManagerModule", "Help", "Rights",
                 "Aggregates", "HomePageWorkArea", "Logo")]
        # Не внешнее свойство: в отчёт попадать не должно.
        rows.append(Property("Name", "String"))
        return rows


def object_xml(marker: dict) -> str:
    content = json.dumps(marker, ensure_ascii=False, separators=(",", ":"))
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
            "<MetaDataObject><Catalog uuid=\"1\"><Synonym><v8:item>"
            "<v8:lang>ru</v8:lang><v8:content>%s</v8:content>"
            "</v8:item></Synonym></Catalog></MetaDataObject>\n" % content)


def marker(prop, state):
    return {"kind": "Catalog", "property": "Body." + prop,
            "value": state, "role": "body"}


class SetReport(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root, True))
        self.catalogs = self.root / "Catalogs"
        self.catalogs.mkdir()

    def write_object(self, name, prop, state, body=True, relative=None):
        (self.catalogs / (name + ".xml")).write_text(
            object_xml(marker(prop, state)), encoding="utf-8")
        if body and relative:
            target = self.catalogs / name / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("x", encoding="utf-8")

    def prove(self, status="platform_proven"):
        document = manifest.build("set", "Catalogs",
                                  platform_version="8.3.27.2214",
                                  xml_version="2.20", ibcmd_sha256="x",
                                  inputs_sha256="y", files=[], cf=None,
                                  variants=[], status=status)
        (self.root / "manifest.json").write_text(
            json.dumps(document, ensure_ascii=False), encoding="utf-8")

    def test_statuses(self):
        self.write_object("Cat_Proven", "ObjectModule", "filled",
                          relative="Ext/ObjectModule.bsl")
        self.write_object("Cat_Absent", "ManagerModule", "absent")
        self.write_object("Cat_Missing", "Help", "filled", body=False)
        self.prove()
        document = coverage_set.report(Model(), self.root)
        row = document["rows"][0]
        self.assertEqual(row["external"]["ObjectModule"]["status"], "proven")
        self.assertEqual(row["external"]["ManagerModule"]["status"], "absent")
        self.assertEqual(row["external"]["Help"]["status"], "case_without_file")
        self.assertEqual(row["external"]["Rights"]["status"], "producer")
        self.assertEqual(row["external"]["Aggregates"]["status"], "producer")
        self.assertEqual(row["external"]["HomePageWorkArea"]["status"],
                         "producer")
        self.assertEqual(row["external"]["Logo"]["status"], "producer")
        self.assertNotIn("Name", row["external"])
        self.assertTrue(document["proven"])

    def test_without_manifest_is_generated(self):
        self.write_object("Cat_Proven", "ObjectModule", "filled",
                          relative="Ext/ObjectModule.bsl")
        document = coverage_set.report(Model(), self.root)
        self.assertFalse(document["proven"])
        self.assertEqual(document["rows"][0]["external"]["ObjectModule"]["status"],
                         "generated")

    def test_broken_manifest_is_not_proven(self):
        self.write_object("Cat_Proven", "ObjectModule", "filled",
                          relative="Ext/ObjectModule.bsl")
        self.prove()
        document = manifest.read(self.root / "manifest.json")
        document["files"] = [{"path": "нет.xml", "size": 0, "sha256": "x"}]
        (self.root / "manifest.json").write_text(
            json.dumps(document), encoding="utf-8")
        report = coverage_set.report(Model(), self.root)
        self.assertFalse(report["proven"])

    def test_optional_property(self):
        optional = (body_files.settings().get("optional") or [])
        if not optional:
            self.skipTest("нет optional в данных тел")
        name = optional[0]

        class WithOptional(Model):
            def properties(self, kind):
                return [Property(name)]

        self.write_object("Cat_Absent", "ObjectModule", "absent")
        document = coverage_set.report(WithOptional(), self.root)
        self.assertEqual(document["rows"][0]["external"][name]["status"],
                         "optional")


if __name__ == "__main__":
    unittest.main()
