"""Кейсы внешних тел: состояния, пары, отсутствие тел по умолчанию."""

import json
import tempfile
import unittest
from pathlib import Path

from xgen import generate
from xgen.cases import bodies as body_cases


class Property:
    def __init__(self, name, type_name="ExternalProperty"):
        self.name = name
        self.type_name = type_name


class Model:
    def __init__(self, names=None):
        self.names = names

    def properties(self, kind):
        if self.names is not None:
            return [Property(name) for name in self.names]
        return [Property("ObjectModule"), Property("ManagerModule"),
                Property("Help"), Property("Rights")]


class MatrixSpecs(unittest.TestCase):
    def test_one_object_per_state(self):
        specs = body_cases.matrix_specs(Model(), "Catalog")
        self.assertEqual(len(specs), 2 * 5 + 4 + 4)  # 2 модуля × 5 + Help + Rights
        self.assertEqual({spec["family"] for spec in specs}, {"body"})

    def test_absent_has_no_files(self):
        specs = body_cases.matrix_specs(Model(), "Catalog")
        absent = [spec for spec in specs
                  if spec["body"]["state"] == "absent"]
        self.assertTrue(absent)
        for spec in absent:
            self.assertNotIn("extra_files", spec)

    def test_filled_has_body_file(self):
        specs = body_cases.matrix_specs(Model(), "Catalog")
        filled = next(spec for spec in specs
                      if spec["body"]["state"] == "filled"
                      and spec["body"]["property"] == "ObjectModule")
        self.assertIn("Ext/ObjectModule.bsl", filled["extra_files"])
        self.assertIn("КонецПроцедуры", filled["extra_files"]["Ext/ObjectModule.bsl"])

    def test_names_are_unique(self):
        specs = body_cases.matrix_specs(Model(), "Catalog")
        self.assertEqual(len({spec["name"] for spec in specs}), len(specs))


class FormBodies(unittest.TestCase):
    def test_common_forms_cover_ordinary_and_managed(self):
        specs = body_cases.matrix_specs(Model(["Form"]), "CommonForm")
        by_state = {spec["body"]["state"]: spec for spec in specs}
        self.assertEqual(set(by_state), {"absent", "ordinary", "managed"})
        self.assertNotIn("extra_files", by_state["absent"])
        self.assertIn("Ext/Form.bin", by_state["ordinary"]["extra_files"])
        self.assertIn("Ext/Form.xml", by_state["managed"]["extra_files"])
        self.assertEqual(
            [item["value"]["inner"]
             for item in by_state["ordinary"]["overrides"]], ["Ordinary"])
        self.assertEqual(
            [item["value"]["inner"]
             for item in by_state["managed"]["overrides"]], ["Managed"])

    def test_common_form_markers_are_recognized_in_xml(self):
        from xgen import coverage_set, generate

        specs = body_cases.matrix_specs(Model(["Form"]), "CommonForm")
        by_state = {spec["body"]["state"]: spec for spec in specs}
        for state, expected_file in (("managed", "Ext/Form.xml"),
                                     ("ordinary", "Ext/Form.bin")):
            spec = by_state[state]
            marker = json.loads(spec["marker"])
            self.assertEqual(marker["role"], "body")
            self.assertEqual(marker["property"], "Body.Form")
            self.assertEqual(marker["value"], state)
            text = generate.render_object(
                "CommonForm", spec["name"], uuid=spec["uuid"],
                synonym=[{"lang": "ru", "content": spec["marker"]}],
                marker=spec["marker"], children=spec.get("children"))
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                collection = root / "CommonForms"
                collection.mkdir()
                (collection / (spec["name"] + ".xml")).write_text(
                    text, encoding="utf-8")
                for relative, body in (
                        spec.get("extra_files") or {}).items():
                    target = collection / spec["name"] / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if isinstance(body, bytes):
                        target.write_bytes(body)
                    else:
                        target.write_text(body, encoding="utf-8")
                self.assertTrue(
                    (collection / spec["name"] / expected_file).is_file())
                facts = coverage_set.scan(root)
            self.assertIn(state,
                          facts["cases"][("CommonForm", "Form")])
            self.assertIn(("CommonForm", "Form"), facts["files"])


class MatrixChildren(unittest.TestCase):
    def test_additional_indexes_use_minimal_resource_fields(self):
        found = body_cases.content(
            Model(["AdditionalIndexes"]), "InformationRegister", "Регистр",
            "AdditionalIndexes", "filled")
        text = found["Ext/AdditionalIndexes.xml"]
        self.assertIn("<Field>Resource1</Field>", text)
        self.assertNotIn("<Field>Period</Field>", text)

    def test_additional_indexes_fall_back_to_data_fields(self):
        found = body_cases.content(
            Model(["AdditionalIndexes"]), "Sequence", "Последовательность",
            "AdditionalIndexes", "filled")
        text = found["Ext/AdditionalIndexes.xml"]
        self.assertIn("<Field>Period</Field>", text)
    def test_information_register_body_has_minimal_resource(self):
        specs = body_cases.matrix_specs(Model(["Help"]), "InformationRegister")
        for spec in specs:
            self.assertIn("resources", spec["children"] or {})

    def test_rights_body_uses_matrix_configuration_name(self):
        specs = body_cases.matrix_specs(
            Model(["Rights"]), "Role", config_name="Матрица")
        filled = next(spec for spec in specs
                      if spec["body"]["state"] == "filled")
        varied = next(spec for spec in specs
                      if spec["body"]["state"] == "varied")
        filled_xml = filled["extra_files"]["Ext/Rights.xml"]
        varied_xml = varied["extra_files"]["Ext/Rights.xml"]
        self.assertIn("Configuration.Матрица", filled_xml)
        self.assertIn("Catalog.Справочник_UpdateDBCfg", filled_xml)
        self.assertIn("<restrictionTemplate>", filled_xml)
        self.assertIn("<restrictionByCondition>", filled_xml)
        self.assertIn("<setForNewObjects>true</setForNewObjects>", varied_xml)
        self.assertIn("<condition>ГДЕ Код &lt;&gt; \"\"</condition>", varied_xml)


class PairCases(unittest.TestCase):
    def test_transitions(self):
        cases = body_cases.pair_cases(Model(), "Catalog")
        self.assertEqual(len(cases), 2 * 4 + 3 + 3)  # 2 модуля × 4 + Help + Rights
        absent_empty = next(
            item for item in cases
            if item["body"]["property"] == "ObjectModule"
            and item["body"]["left"] == "absent"
            and item["body"]["right"] == "empty")
        self.assertEqual(absent_empty["left_files"], {})
        self.assertIn("Ext/ObjectModule.bsl", absent_empty["right_files"])

    def test_identity_shared(self):
        cases = body_cases.pair_cases(Model(), "Catalog")
        for item in cases:
            self.assertTrue(item["uuid"])
            self.assertIn("Body.", item["marker"])


class Defaults(unittest.TestCase):
    def test_build_object_has_no_bodies(self):
        directory = Path(tempfile.mkdtemp())
        written = generate.build_object("Catalog", "Catalog_Тест", directory,
                                        model=Model())
        names = [path.name for path in written]
        self.assertNotIn("Ext", [part for path in written
                                 for part in path.parts])
        self.assertTrue(any(name.endswith(".xml") for name in names))

    def test_external_writes_bodies(self):
        directory = Path(tempfile.mkdtemp())
        generate.build_object("Catalog", "Catalog_Тест", directory,
                              model=Model(), external=True)
        self.assertTrue((directory / "Catalogs" / "Catalog_Тест"
                         / "Ext" / "ObjectModule.bsl").is_file())


class NewBodies(unittest.TestCase):
    def model(self):
        return Model(["Style", "CommandInterface", "Package",
                      "Aggregates", "Flowchart"])

    def test_states_and_files(self):
        specs = body_cases.matrix_specs(self.model(), "Catalog")
        by_property = {}
        for spec in specs:
            by_property.setdefault(spec["body"]["property"], {})[
                spec["body"]["state"]] = spec.get("extra_files") or {}
        states = {"absent", "minimal", "filled", "varied"}
        for prop in ("Style", "CommandInterface", "Package",
                     "Aggregates", "Flowchart"):
            self.assertEqual(set(by_property[prop]), states)
        self.assertIn("Ext/Style.xml", by_property["Style"]["filled"])
        self.assertIn("Ext/Package.bin",
                      by_property["Package"]["filled"])
        self.assertIsInstance(by_property["Package"]["filled"]["Ext/Package.bin"],
                              bytes)
        self.assertIn("Ext/Aggregates.xml",
                      by_property["Aggregates"]["filled"])
        self.assertIn("Ext/Flowchart.xml",
                      by_property["Flowchart"]["minimal"])

    def test_command_interface_has_pairs(self):
        cases = body_cases.pair_cases(self.model(), "Catalog")
        command = [case for case in cases
                   if case["body"]["property"] == "CommandInterface"]
        self.assertEqual(len(command), 3)
        self.assertEqual(command[0]["body"], {"property": "CommandInterface",
                                               "left": "absent",
                                               "right": "minimal"})

    def test_each_transition_changes_body(self):
        cases = body_cases.pair_cases(self.model(), "Catalog")
        for case in cases:
            self.assertEqual(case["expected"], "changed")
            files = set(case["left_files"]) | set(case["right_files"])
            for relative in files:
                self.assertNotEqual(case["left_files"].get(relative),
                                    case["right_files"].get(relative))


class RootBodies(unittest.TestCase):
    NAMES = ["ClientApplicationInterface", "HomePageWorkArea",
             "StartPageWorkingArea", "MainSectionCommandInterface",
             "MainSectionPicture", "Splash", "Logo", "Interface",
             "ParentConfigurations", "MobileClientSignature",
             "MobileClientSign"]

    def test_root_body_states_and_files(self):
        specs = body_cases.matrix_specs(Model(self.NAMES), "Configuration")
        by_property = {}
        for spec in specs:
            by_property.setdefault(spec["body"]["property"], {})[
                spec["body"]["state"]] = spec.get("extra_files") or {}
        standard = {"absent", "minimal", "filled", "varied"}
        for prop in ("ClientApplicationInterface", "HomePageWorkArea",
                     "StartPageWorkingArea", "MainSectionCommandInterface",
                     "MainSectionPicture", "Splash", "Logo", "Interface"):
            self.assertEqual(set(by_property[prop]), standard)
        for prop in ("ParentConfigurations", "MobileClientSignature",
                     "MobileClientSign"):
            self.assertEqual(set(by_property[prop]), {"absent", "minimal"})
        self.assertIn("Ext/HomePageWorkArea.xml",
                      by_property["StartPageWorkingArea"]["filled"])
        self.assertIn("Ext/MobileClientSignature.bin",
                      by_property["MobileClientSign"]["minimal"])
        self.assertIn("Ext/Interface.bin",
                      by_property["Interface"]["varied"])
        self.assertIn("Ext/Logo/Picture.png",
                      by_property["Logo"]["varied"])
        self.assertEqual(len({
            by_property["Logo"][state]["Ext/Logo/Picture.png"]
            for state in ("minimal", "filled", "varied")}), 3)

    def test_root_body_transitions_change_files(self):
        cases = body_cases.pair_cases(Model(self.NAMES), "Configuration")
        for case in cases:
            self.assertEqual(case["expected"], "changed")
            files = set(case["left_files"]) | set(case["right_files"])
            self.assertTrue(any(case["left_files"].get(relative)
                                != case["right_files"].get(relative)
                                for relative in files), case["body"])

    def test_application_module_is_excluded_with_reason(self):
        model = Model(["ApplicationModule", "Logo"])
        self.assertNotIn("ApplicationModule",
                         body_cases.properties(model, "Configuration"))
        self.assertIn("Logo", body_cases.properties(model, "Configuration"))
        skipped = body_cases.excluded(model, "Configuration")
        self.assertEqual([item["property"] for item in skipped],
                         ["ApplicationModule"])
        self.assertIn("ApplicationModule", skipped[0]["reason"])


class StageOneBodies(unittest.TestCase):
    def model(self):
        return Model(["Rights", "Picture", "Template", "Schedule",
                      "Content", "WSDefinition"])

    def test_states_and_files(self):
        specs = body_cases.matrix_specs(self.model(), "Catalog")
        by_property = {}
        for spec in specs:
            by_property.setdefault(spec["body"]["property"], {})[
                spec["body"]["state"]] = spec.get("extra_files") or {}
        states = {"absent", "minimal", "filled", "varied"}
        for prop in ("Rights", "Picture", "Template", "Schedule",
                     "Content", "WSDefinition"):
            self.assertEqual(set(by_property[prop]), states)
        self.assertEqual(set(by_property["Picture"]["filled"]),
                         {"Ext/Picture.xml", "Ext/Picture/Picture.zip"})
        self.assertIsInstance(by_property["Picture"]["filled"]
                              ["Ext/Picture.xml"], bytes)
        self.assertIsInstance(by_property["Template"]["filled"]
                              ["Ext/Template.xml"], bytes)
        self.assertIsInstance(by_property["Schedule"]["filled"]
                              ["Ext/Schedule.xml"], bytes)

    def test_pairs_have_changed_files(self):
        cases = body_cases.pair_cases(self.model(), "Catalog")
        for prop in ("Rights", "Picture", "Template", "Schedule",
                     "Content", "WSDefinition"):
            transitions = [case for case in cases
                           if case["body"]["property"] == prop]
            self.assertEqual(len(transitions), 3)
            for case in transitions:
                self.assertEqual(case["expected"], "changed")
                files = set(case["left_files"]) | set(case["right_files"])
                self.assertTrue(any(case["left_files"].get(relative)
                                    != case["right_files"].get(relative)
                                    for relative in files))


if __name__ == "__main__":
    unittest.main()
