"""Слои покрытия: стандартные части, ТЧ-реквизиты, EDS, predefined, блоки."""

import unittest

from xgen.cases import (blocks, children as child_cases, eds, nested,
                        predefined, standard, variants)
from xgen.model import platform, xdto
from xgen import generate, values


class Model(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = xdto.XDToModel.from_platform_bin(platform.find())
        cls.rules = variants.load_rules()

    def test_choice_parameter_links(self):
        cases = child_cases.specs(
            self.model, "Catalog", "Attribute", parent_name="Catalog_1",
            rules=self.rules, limit=3)
        links = [item for item in cases
                 if item["property"] == "ChoiceParameterLinks"]
        texts = [child_cases.render("Catalog", "Catalog_1", item)
                 for item in links]
        joined = "\n".join(texts)
        self.assertIn("Catalog.Catalog_1.StandardAttribute.Ref", joined)
        self.assertIn("<xr:Name>Отбор.Владелец</xr:Name>", joined)
        self.assertIn("<xr:ValueChange>Clear</xr:ValueChange>", joined)
        self.assertIn("<xr:ValueChange>DontChange</xr:ValueChange>", joined)
        self.assertIn("Catalog.Catalog_1.Attribute.Атрибут1", joined)
        self.assertIn("ПользовательскийПараметр", joined)
        self.assertNotIn("@OWNER@", joined)

    def test_link_by_type(self):
        cases = child_cases.specs(
            self.model, "Catalog", "Attribute", parent_name="Catalog_1",
            rules=self.rules, limit=4)
        links = [item for item in cases
                 if item["property"] == "LinkByType"]
        items = [child_cases.render("Catalog", "Catalog_1", item)
                 for item in links]
        joined = "\n".join(items)
        for item in ("0", "1", "2", "3"):
            self.assertIn("<xr:LinkItem>%s</xr:LinkItem>" % item, joined)

    def test_standard_attributes(self):
        cases = standard.attribute_variants(self.model, "Catalog", "C", self.rules)
        self.assertGreater(len(cases), 100)
        self.assertTrue(all(item["property"].startswith("StandardAttributes.")
                            for item in cases))
        props = {item["property"].split(".")[-1] for item in cases}
        self.assertIn("Synonym", props)
        self.assertIn("Comment", props)

    def test_standard_tabular_section_own_props_version_gated(self):
        import re
        from xgen import versioning

        with versioning.use("2.20"):
            old = standard.tabular_section_variants(
                self.model, "ChartOfAccounts", "CA", self.rules)
        with versioning.use("2.21"):
            new = standard.tabular_section_variants(
                self.model, "ChartOfAccounts", "CA", self.rules)
            base_xml = generate.render_object("ChartOfAccounts", "CA")
        old_own = [c for c in old if "StandardAttributes" not in c["property"]]
        new_own = [c for c in new if "StandardAttributes" not in c["property"]]
        self.assertEqual(old_own, [])
        self.assertEqual(
            {c["property"].split(".")[-1] for c in new_own},
            {"Synonym", "Comment", "ToolTip", "FillChecking"})
        for prop_name, needle in (
                ("Synonym", "<v8:content>Synonym</v8:content>"),
                ("Comment", "<xr:Comment>Comment</xr:Comment>"),
                ("ToolTip", "<v8:content>ToolTip</v8:content>"),
                ("FillChecking", "<xr:FillChecking>ShowError</xr:FillChecking>")):
            case = next(
                c for c in new_own
                if c["property"].endswith("." + prop_name)
                and c["synonym"]["value"] not in ("", "empty")
                and (prop_name != "FillChecking"
                     or c["synonym"]["value"] == "ShowError"))
            rendered = values.apply_overrides(base_xml, case["overrides"])
            match = re.search(
                r"<xr:StandardTabularSection[^>]*>(.*?)<xr:StandardAttributes>",
                rendered, re.S)
            self.assertIsNotNone(match, prop_name)
            self.assertIn(needle, match.group(1))

    def test_default_mode_covers_composite_and_typeset(self):
        for kind in ("Constant", "SessionParameter"):
            cases = variants.specs(self.model, kind, kind + "_1", self.rules)
            inners = [c["value"]["inner"] for c in cases
                      if c.get("property") == "Type"]
            self.assertTrue(any("v8:ValueStorage" in s for s in inners), kind)
            self.assertTrue(
                any("<v8:TypeSet>cfg:CatalogRef</v8:TypeSet>" in s
                    for s in inners), kind)
            self.assertTrue(
                any("<v8:TypeSet>cfg:AnyIBRef</v8:TypeSet>" in s
                    for s in inners), kind)
            limited = [c for c in variants.specs(
                self.model, kind, kind + "_1", self.rules, limit=1)
                if c.get("property") == "Type"]
            self.assertEqual(len(limited), 1)
            self.assertIn("<v8:Type>xs:string</v8:Type>",
                          limited[0]["value"]["inner"])
        for parent_kind in ("Catalog", "Document"):
            cases = child_cases.specs(
                self.model, parent_kind, "Attribute",
                parent_name=parent_kind + "_1", rules=self.rules)
            inners = [c["value"]["inner"] for c in cases
                      if c.get("property") == "Type"]
            self.assertTrue(any("v8:ValueStorage" in s for s in inners),
                            parent_kind)
            self.assertTrue(
                any("<v8:TypeSet>cfg:CatalogRef</v8:TypeSet>" in s
                    for s in inners), parent_kind)
            self.assertTrue(
                any("<v8:TypeSet>cfg:AnyIBRef</v8:TypeSet>" in s
                    for s in inners), parent_kind)
            limited = [c for c in child_cases.specs(
                self.model, parent_kind, "Attribute",
                parent_name=parent_kind + "_1", rules=self.rules, limit=1)
                if c.get("property") == "Type"]
            self.assertEqual(len(limited), 1)
            self.assertIn("<v8:Type>xs:string</v8:Type>",
                          limited[0]["value"]["inner"])
        defined = variants.specs(self.model, "DefinedType", "DT_1", self.rules)
        dt_inners = [c["value"]["inner"] for c in defined
                     if c.get("property") == "Type"]
        self.assertTrue(any("v8:ValueStorage" in s for s in dt_inners))
        self.assertFalse(any("<v8:TypeSet>" in s for s in dt_inners))
        dt_limited = [c for c in variants.specs(
            self.model, "DefinedType", "DT_1", self.rules, limit=1)
            if c.get("property") == "Type"]
        self.assertIn("<v8:Type>xs:string</v8:Type>",
                      dt_limited[0]["value"]["inner"])

    def test_all_values_nested_and_eds(self):
        default_tab = [c for c in nested.tabular_attribute_specs(
            self.model, "Document", self.rules)
            if c["property"].endswith(".Type")]
        with values.use_all_values(True):
            full_tab = [c for c in nested.tabular_attribute_specs(
                self.model, "Document", self.rules)
                if c["property"].endswith(".Type")]
        self.assertGreater(len(full_tab), len(default_tab))
        tight_rules = dict(self.rules, maxValuesPerProperty=2,
                           maxValuesByProperty={})
        default_chain = [c for c in nested.nested_chain_specs(
            self.model, "HTTPService", tight_rules)
            if c["property"] == "URLTemplate.Method.HTTPMethod"]
        with values.use_all_values(True):
            full_chain = [c for c in nested.nested_chain_specs(
                self.model, "HTTPService", tight_rules)
                if c["property"] == "URLTemplate.Method.HTTPMethod"]
        self.assertEqual(len(default_chain), 2)
        self.assertGreater(len(full_chain), len(default_chain))
        default_eds = [c for c in eds.specs(self.model, self.rules)
                       if c["property"] == "Table.Field.Type"]
        with values.use_all_values(True):
            full_eds = [c for c in eds.specs(self.model, self.rules)
                        if c["property"] == "Table.Field.Type"]
        self.assertGreater(len(full_eds), len(default_eds))

    def test_queue_excludes_composite_and_typeset_types(self):
        with values.use_all_values(True):
            cases = child_cases.specs(
                self.model, "Queue", "Attribute", parent_name="Q",
                rules=self.rules)
        types = [c for c in cases if c.get("property") == "Type"]
        self.assertTrue(types)
        for item in types:
            inner = item["value"]["inner"]
            self.assertNotIn("cfg:", inner)
            self.assertNotIn("ValueStorage", inner)
            self.assertNotIn("TypeSet", inner)

    def test_tabular_attributes(self):
        cases = nested.tabular_attribute_specs(self.model, "Document",
                                               self.rules)
        self.assertGreater(len(cases), 10)
        self.assertTrue(all(item["property"].startswith(
            "TabularSection.") and ".Attribute." in item["property"]
            for item in cases))

    def test_eds_paths_are_field_paths(self):
        cases = eds.specs(self.model, self.rules)
        self.assertGreater(len(cases), 50)
        key = next(item for item in cases
                   if item["eds_property"] == "KeyFields"
                   and values.describe(item["value"]) != "empty")
        parent = "ExternalDataSource_1"
        _, files = eds.render(parent, key)
        text = files["Tables/Table_1.xml"]
        self.assertIn("ExternalDataSource.%s.Table.Table_1.Field.Field_1"
                      % parent, text)

    def test_eds_excludes_unsupported(self):
        cases = eds.specs(self.model, self.rules)
        names = {item["eds_property"] for item in cases}
        self.assertIn("TableDataType", names)
        self.assertNotIn("AllowNull", names)

    def test_eds_explicit_empty(self):
        cases = eds.specs(self.model, self.rules)
        empty = next(item for item in cases
                     if item["eds_property"] == "KeyFields"
                     and values.describe(item["value"]) == "empty")
        _, files = eds.render("ExternalDataSource_1", empty)
        text = files["Tables/Table_1.xml"]
        self.assertIn("<KeyFields/>", text)

    def test_eds_cube_has_dimension_tables(self):
        cases = eds.specs(self.model, self.rules)
        cube = next(item for item in cases
                    if item["eds_target"] == "Cube.DimensionTable")
        _, files = eds.render("EDS", cube)
        self.assertIn("Cubes/Cube_1/DimensionTables/DimensionTable_1.xml",
                      files)

    def test_build_object_writes_extra_files(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            written = generate.build_object(
                "ExternalDataSource", "EDS", directory,
                extra_files={"Tables/Table_1.xml": "<Table/>"},
                model=self.model)
            target = (Path(directory) / "ExternalDataSources" / "EDS"
                      / "Tables" / "Table_1.xml")
            self.assertTrue(target.is_file())
            self.assertIn(target, written)

    def test_predefined(self):
        cases = predefined.specs("Catalog", "Catalog_1", self.rules)
        self.assertEqual(len(cases), 8)
        self.assertTrue(all(item["property"].startswith("Predefined.")
                            for item in cases))

    def test_form_sets_attach_own_form(self):
        cases = variants.specs(self.model, "Catalog", "Catalog_1",
                               self.rules, limit=2)
        case = next(item for item in cases
                    if item.get("property") == "DefaultObjectForm"
                    and item["value"]["inner"])
        self.assertTrue(case["form_name"])
        self.assertTrue(case["children"]["forms"])
        self.assertTrue(case["value"]["inner"].startswith("Catalog.Catalog_"))
        self.assertIn(".Form.", case["value"]["inner"])

    def test_short_service_spec_expands(self):
        from xgen.cases import expand

        data = expand.child_data("HTTPService", {
            "name": "S",
            "urlTemplates": [{"name": "U", "template": "/u", "methods": [
                {"name": "M", "httpMethod": "GET", "handler": "H"}]}],
        }, "Configuration", "C")
        method = data["urlTemplates"][0]["methods"][0]
        self.assertEqual(method["httpMethod"], "GET")
        self.assertEqual(method["handler"], "H")
        text = generate.render_object(
            "HTTPService", "S",
            children={"urlTemplates": data["urlTemplates"]})
        self.assertIn("<Template>/u</Template>", text)
        self.assertIn("<HTTPMethod>GET</HTTPMethod>", text)

    def test_extended_presentation_flag(self):
        from xgen import children

        self.assertTrue(children.child_data(
            "Form", "F", "Report", "R")["extendedPresentation"])
        self.assertFalse(children.child_data(
            "Form", "F", "Catalog", "C")["extendedPresentation"])

    def test_flag_blocks(self):
        cases = blocks.specs("ChartOfCalculationTypes", "C", self.rules)
        self.assertEqual(len(cases), 2)
        self.assertEqual({item["synonym"]["value"] for item in cases},
                         {"true", "false"})


if __name__ == "__main__":
    unittest.main()
