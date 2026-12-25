"""Внешние обработки (EPF) и внешние отчёты (ERF): шаблоны, сборка, CLI."""

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from xgen import coverage, external, generate, lint, paths
from xgen.commands import gen as gen_cmd
from xgen.errors import GenerateError
from xgen.model import platform, versions, xdto


class ExternalDescriptorsAndLint(unittest.TestCase):
    def test_external_kinds_discovered_from_descriptors(self):
        self.assertEqual(
            external.external_kinds(),
            ["ExternalDataProcessor", "ExternalReport"])

    def test_resolve_kinds(self):
        self.assertEqual(
            external.resolve_kinds("all"),
            ["ExternalDataProcessor", "ExternalReport"])
        self.assertEqual(
            external.resolve_kinds(None),
            ["ExternalDataProcessor", "ExternalReport"])
        self.assertEqual(
            external.resolve_kinds("ExternalDataProcessor"),
            ["ExternalDataProcessor"])
        with self.assertRaises(GenerateError):
            external.resolve_kinds("Catalog")

    def test_extensions_from_descriptors(self):
        self.assertEqual(external.extension_of("ExternalDataProcessor"), ".epf")
        self.assertEqual(external.extension_of("ExternalReport"), ".erf")

    def test_not_in_configuration_child_order(self):
        for xml_version in ("2.20", "2.21", "2.22"):
            order = generate.resolve_kinds("all", xml_version=xml_version)
            self.assertNotIn("ExternalDataProcessor", order)
            self.assertNotIn("ExternalReport", order)

    def test_templates_have_zero_literals_and_guids(self):
        for rel in (
            "ExternalDataProcessors/ExternalDataProcessor_template.xml",
            "ExternalReports/ExternalReport_template.xml",
        ):
            with self.subTest(template=rel):
                row = lint.audit_file(paths.TEMPLATES / rel)
                self.assertEqual(row["literals"], 0, row["literal_samples"])
                self.assertEqual(row["guids"], 0)


class ExternalBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = {}
        for ver in ("8.3.27.2214", "8.5.1.1529", "8.5.4.2072"):
            try:
                cls.models[ver] = (
                    versions.xml_version(ver),
                    xdto.XDToModel.from_platform_bin(platform.find(ver)),
                )
            except platform.PlatformError:
                continue
        if not cls.models:
            raise unittest.SkipTest("нет установленной платформы 1С")

    def test_full_build_structure_and_versions(self):
        for ver, (xml_ver, model) in sorted(self.models.items()):
            for kind, expected_ts_prefix, expected_class_id in (
                ("ExternalDataProcessor", "DataProcessorTabularSection",
                 "c3831ec8-d8d5-4f93-8a22-f9bfae07327f"),
                ("ExternalReport", "ReportTabularSection",
                 "e41aff26-25cf-4bb6-b6c1-3f478a75f374"),
            ):
                with self.subTest(version=ver, kind=kind):
                    with tempfile.TemporaryDirectory() as tmp:
                        name = "Test" + kind
                        written = external.build(
                            kind, name, tmp, model=model, version=ver,
                            xml_version=xml_ver)
                        root = Path(tmp)
                        rels = {p.relative_to(root).as_posix() for p in written}
                        root_xml = (root / (name + ".xml")).read_text(
                            encoding="utf-8-sig")
                        self.assertIn(
                            "<xr:ClassId>%s</xr:ClassId>" % expected_class_id,
                            root_xml)
                        self.assertIn(
                            'name="%sObject.%s"' % (kind, name), root_xml)
                        self.assertNotIn('category="Manager"', root_xml)
                        self.assertIn(
                            'name="%s.%s.%s"' % (
                                expected_ts_prefix, name,
                                external.DEFAULT_TABULAR_SECTION),
                            root_xml)
                        self.assertIn(
                            'name="%sRow.%s.%s"' % (
                                expected_ts_prefix, name,
                                external.DEFAULT_TABULAR_SECTION),
                            root_xml)
                        self.assertIn(
                            '<xr:StandardAttribute name="LineNumber">',
                            root_xml)
                        self.assertIn(
                            "<DefaultForm>%s.%s.Form.%s</DefaultForm>"
                            % (kind, name, external.DEFAULT_FORM_NAME),
                            root_xml)
                        self.assertRegex(
                            root_xml,
                            r'<MetaDataObject\b[^>]*\bversion="%s"'
                            % re.escape(xml_ver))
                        if xml_ver == "2.20":
                            self.assertNotIn("xmlns:pal=", root_xml)
                        else:
                            self.assertIn("xmlns:pal=", root_xml)
                        if kind == "ExternalReport":
                            self.assertIn(
                                "<MainDataCompositionSchema>"
                                "ExternalReport.%s.Template.%s"
                                "</MainDataCompositionSchema>"
                                % (name, external.DCS_TEMPLATE_NAME),
                                root_xml)
                            if xml_ver == "2.20":
                                self.assertNotIn(
                                    "AuxiliaryVariantForm", root_xml)
                            else:
                                self.assertIn(
                                    "<AuxiliaryVariantForm/>", root_xml)
                        self.assertIn(name + "/Ext/ObjectModule.bsl", rels)
                        self.assertIn(name + "/Ext/Help.xml", rels)
                        self.assertIn(name + "/Ext/Help/ru.html", rels)
                        self.assertIn(
                            name + "/Forms/%s/Ext/Form.xml"
                            % external.DEFAULT_FORM_NAME, rels)
                        self.assertIn(
                            name + "/Forms/%s/Ext/Form/Module.bsl"
                            % external.DEFAULT_FORM_NAME, rels)
                        tpl_name = (external.DCS_TEMPLATE_NAME
                                    if kind == "ExternalReport"
                                    else external.SHEET_TEMPLATE_NAME)
                        self.assertIn(
                            name + "/Templates/%s.xml" % tpl_name, rels)
                        self.assertIn(
                            name + "/Templates/%s/Ext/Template.xml" % tpl_name,
                            rels)

    def test_minimal_build_has_only_root_xml(self):
        ver, (xml_ver, model) = sorted(self.models.items())[0]
        with tempfile.TemporaryDirectory() as tmp:
            written = external.build(
                "ExternalDataProcessor", "MinProc", tmp, model=model,
                version=ver, xml_version=xml_ver, minimal=True)
            self.assertEqual(len(written), 1)
            text = written[0].read_text(encoding="utf-8-sig")
            self.assertIn("<ChildObjects/>", text)

    def test_deterministic_bytes(self):
        ver, (xml_ver, model) = sorted(self.models.items())[0]
        with tempfile.TemporaryDirectory() as a, \
                tempfile.TemporaryDirectory() as b:
            wa = external.build("ExternalReport", "DetRep", a, model=model,
                                version=ver, xml_version=xml_ver)
            wb = external.build("ExternalReport", "DetRep", b, model=model,
                                version=ver, xml_version=xml_ver)
            da = {p.relative_to(a).as_posix(): p.read_bytes() for p in wa}
            db = {p.relative_to(b).as_posix(): p.read_bytes() for p in wb}
            self.assertEqual(da, db)

    def test_coverage_has_no_gaps_or_unknown_bodies(self):
        for ver, (_, model) in sorted(self.models.items()):
            with self.subTest(version=ver):
                doc = coverage.report(
                    model, kinds=["ExternalDataProcessor", "ExternalReport"])
                self.assertEqual(doc["gaps"], {})
                self.assertEqual(doc["unknown_bodies"], {})

    def test_cli_external_all(self):
        ver, (xml_ver, _) = sorted(self.models.items())[0]
        with tempfile.TemporaryDirectory() as tmp:
            buf = io.StringIO()
            args = SimpleNamespace(
                what="external", kind="all", name=None, dst=Path(tmp),
                version=ver, xml_version=xml_ver, bin=None,
                xdto_source="platform", edt_dir=None, verify=False,
                edge_values=False, designer=None, work=None)
            with contextlib.redirect_stdout(buf):
                code = gen_cmd.run(args)
            self.assertEqual(code, 0)
            self.assertTrue((Path(tmp) / "ExternalDataProcessors"
                             / "ExternalDataProcessor.xml").is_file())
            self.assertTrue((Path(tmp) / "ExternalReports"
                             / "ExternalReport.xml").is_file())

    def test_cli_external_rejects_name_with_all(self):
        buf = io.StringIO()
        args = SimpleNamespace(
            what="external", kind="all", name="CustomName",
            dst=Path("out/external"), version=None, xml_version="2.20",
            bin=None, xdto_source="platform", edt_dir=None, verify=False,
            edge_values=False, designer=None, work=None)
        with contextlib.redirect_stderr(buf):
            code = gen_cmd.run(args)
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
