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

    def prove(self, status="platform_proven", files=None):
        if files is None:
            import hashlib

            files = [
                {"path": path.relative_to(self.root).as_posix(),
                 "size": path.stat().st_size,
                 "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                for path in sorted(self.root.rglob("*"))
                if path.is_file() and path.name != "manifest.json"
            ]
        document = manifest.build("set", "Catalogs",
                                  platform_version="8.3.27.2214",
                                  xml_version="2.20", ibcmd_sha256="x",
                                  inputs_sha256="y", files=files, cf=None,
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

    def test_composite_logo_requires_all_parts(self):
        self.write_object("Cat_Logo", "Logo", "filled", relative=None)
        logo_dir = self.catalogs / "Cat_Logo" / "Ext" / "Logo"
        logo_dir.mkdir(parents=True)
        (self.catalogs / "Cat_Logo" / "Ext" / "Logo.xml").write_text(
            "<Logo/>", encoding="utf-8")
        document = coverage_set.report(Model(), self.root)
        item = document["rows"][0]["external"]["Logo"]
        self.assertEqual(item["status"], "incomplete")
        self.assertIn("Ext/Logo/Picture.png", item["missing"])
        self.assertIn("Ext/Logo/Picture.png",
                      item["missing_cases"][0]["missing"])
        (logo_dir / "Picture.png").write_bytes(b"png")
        document = coverage_set.report(Model(), self.root)
        item = document["rows"][0]["external"]["Logo"]
        self.assertEqual(item["status"], "generated")
        self.assertEqual(item["missing"], [])
        self.prove()
        document = coverage_set.report(Model(), self.root)
        self.assertEqual(document["rows"][0]["external"]["Logo"]["status"],
                         "proven")

    def test_new_case_is_not_proven_by_old_manifest(self):
        class WithInterface(Model):
            def properties(self, kind):
                return [Property("ObjectModule"),
                        Property("Interface")]

        self.write_object("Cat_Proven", "ObjectModule", "filled",
                          relative="Ext/ObjectModule.bsl")
        self.prove()
        self.write_object("Cat_New", "Interface", "filled",
                          relative="Ext/Interface.bin")
        document = coverage_set.report(WithInterface(), self.root)
        self.assertFalse(document["proven"])
        self.assertTrue(any("не покрывает" in note
                            for note in document["notes"]))
        row = document["rows"][0]
        self.assertEqual(row["external"]["ObjectModule"]["status"], "proven")
        self.assertEqual(row["external"]["Interface"]["status"], "generated")

    def test_composite_groups_require_every_part(self):
        class WithComposite(Model):
            def properties(self, kind):
                return [Property("Splash"), Property("MainSectionPicture")]

        items = (("Cat_Splash", "Splash"),
                 ("Cat_Main", "MainSectionPicture"))
        for name, prop in items:
            self.write_object(name, prop, "filled", relative=None)
            ext = self.catalogs / name / "Ext"
            ext.mkdir(parents=True)
            (ext / (prop + ".xml")).write_text(
                "<Picture/>", encoding="utf-8")
        document = coverage_set.report(WithComposite(), self.root)
        row = document["rows"][0]
        for _, prop in items:
            self.assertEqual(row["external"][prop]["status"], "incomplete")
            self.assertEqual(row["external"][prop]["missing"],
                             ["Ext/%s/Picture.png" % prop])
        for name, prop in items:
            target = self.catalogs / name / "Ext" / prop / "Picture.png"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"png")
        document = coverage_set.report(WithComposite(), self.root)
        row = document["rows"][0]
        for _, prop in items:
            self.assertEqual(row["external"][prop]["status"], "generated")
            self.assertEqual(row["external"][prop]["missing"], [])

    def test_form_formats_are_each_complete(self):
        class WithForm(Model):
            def properties(self, kind):
                return [Property("Form")]

        self.write_object("Cat_Xml", "Form", "filled",
                          relative="Ext/Form.xml")
        self.write_object("Cat_Bin", "Form", "filled",
                          relative="Ext/Form.bin")
        document = coverage_set.report(WithForm(), self.root)
        item = document["rows"][0]["external"]["Form"]
        self.assertEqual(item["status"], "generated")
        self.assertEqual(item["missing"], [])

    def test_report_inside_set_and_dump_info_keep_proven(self):
        import contextlib
        import io
        from unittest import mock

        from xgen import cli

        self.write_object("Cat_Proven", "ObjectModule", "filled",
                          relative="Ext/ObjectModule.bsl")
        (self.root / "ConfigDumpInfo.xml").write_text(
            "<ConfigDumpInfo/>", encoding="utf-8")
        self.prove()
        report_path = self.root / "coverage.json"
        output = io.StringIO()
        with mock.patch("xgen.model.xdto.XDToModel.from_source",
                        return_value=Model()):
            with contextlib.redirect_stdout(output):
                first = cli.main([
                    "coverage", "--set", str(self.root),
                    "--json", str(report_path)])
                second = cli.main([
                    "coverage", "--set", str(self.root),
                    "--json", str(report_path)])
        self.assertEqual((first, second), (0, 0))
        self.assertTrue(report_path.is_file())
        document = coverage_set.report(Model(), self.root)
        self.assertTrue(document["proven"])
        self.assertEqual(document["notes"], [])

    def test_report_without_extension_can_be_rewritten(self):
        import contextlib
        import io
        from unittest import mock

        from xgen import cli

        self.write_object("Cat_Proven", "ObjectModule", "filled",
                          relative="Ext/ObjectModule.bsl")
        self.prove()
        report_path = self.root / "coverage"
        output = io.StringIO()
        with mock.patch("xgen.model.xdto.XDToModel.from_source",
                        return_value=Model()):
            with contextlib.redirect_stdout(output):
                first = cli.main([
                    "coverage", "--set", str(self.root),
                    "--json", str(report_path)])
                second = cli.main([
                    "coverage", "--set", str(self.root),
                    "--json", str(report_path)])
        self.assertEqual((first, second), (0, 0))
        self.assertTrue(report_path.is_file())
        document = coverage_set.report(Model(), self.root)
        self.assertTrue(document["proven"])
        self.assertEqual(document["notes"], [])

    def test_reverify_excludes_report_and_allows_report_update(self):
        import contextlib
        import io
        import tempfile
        from types import SimpleNamespace
        from unittest import mock

        from xgen import cli, coverage
        from xgen.commands import verify_set
        from xgen.proof import manifest as proof_manifest

        self.write_object("Cat_Proven", "ObjectModule", "filled",
                          relative="Ext/ObjectModule.bsl")
        report_path = self.root / "coverage.json"
        coverage.write(coverage_set.report(Model(), self.root), report_path)
        document = proof_manifest.build(
            "set", "Catalogs", platform_version="8.3.27.2214",
            xml_version="2.20", ibcmd_sha256="x", inputs_sha256="y",
            files=[], cf=None, variants=[], status="platform_proven")
        with tempfile.TemporaryDirectory() as directory:
            args = SimpleNamespace(
                version="8.3.27.2214", xml_version="2.20",
                work=Path(directory) / "work", keep_work=False,
                ibcmd=Path("ib"), designer=Path("designer"))
            with mock.patch("xgen.verify.round_trip.round_trip",
                            return_value=document):
                with contextlib.redirect_stdout(io.StringIO()), \
                        contextlib.redirect_stderr(io.StringIO()):
                    code = verify_set.run(args, self.root,
                                          collection="Catalogs")
        self.assertEqual(code, 0)
        stored = proof_manifest.read(self.root / "manifest.json")
        paths = {item["path"] for item in stored["files"]}
        self.assertNotIn("coverage.json", paths)
        self.assertIn("Catalogs/Cat_Proven.xml", paths)
        proof_manifest.verify_files(self.root, stored)
        output = io.StringIO()
        with mock.patch("xgen.model.xdto.XDToModel.from_source",
                        return_value=Model()):
            with contextlib.redirect_stdout(output):
                code = cli.main([
                    "coverage", "--set", str(self.root),
                    "--json", str(report_path)])
        self.assertEqual(code, 0)
        report = coverage_set.report(Model(), self.root)
        self.assertTrue(report["proven"])
        self.assertEqual(report["notes"], [])

    def test_report_cannot_overwrite_tracked_file(self):
        import contextlib
        import io
        from unittest import mock

        from xgen import cli, coverage

        self.write_object("Cat_Proven", "ObjectModule", "filled",
                          relative="Ext/ObjectModule.bsl")
        tracked = self.root / "coverage.json"
        coverage.write(coverage_set.report(Model(), self.root), tracked)
        self.prove()
        before = tracked.read_bytes()
        output = io.StringIO()
        with mock.patch("xgen.model.xdto.XDToModel.from_source",
                        return_value=Model()):
            with contextlib.redirect_stdout(output), \
                    contextlib.redirect_stderr(output):
                code = cli.main([
                    "coverage", "--set", str(self.root),
                    "--json", str(tracked)])
        self.assertEqual(code, 2)
        self.assertEqual(tracked.read_bytes(), before)
        self.assertIn("не может перезаписывать", output.getvalue())
        self.assertTrue(coverage_set.report(Model(), self.root)["proven"])

    def test_report_inside_case_does_not_break_proven(self):
        from xgen import coverage

        self.write_object("Cat_Proven", "ObjectModule", "filled",
                          relative="Ext/ObjectModule.bsl")
        self.prove()
        report_path = (self.catalogs / "Cat_Proven" / "coverage.json")
        coverage.write(coverage_set.report(Model(), self.root), report_path)
        facts = coverage_set.scan(self.root)
        record = next(item for item in facts["records"]
                      if item["property"] == "ObjectModule")
        self.assertNotIn("coverage.json", record["present"])
        self.assertNotIn("coverage.json", record["required"])
        document = coverage_set.report(Model(), self.root)
        self.assertTrue(document["proven"])
        row = document["rows"][0]
        self.assertEqual(row["external"]["ObjectModule"]["status"], "proven")


if __name__ == "__main__":
    unittest.main()
