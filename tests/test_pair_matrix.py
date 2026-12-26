"""Парная матрица: группировка состояний и сверка отчёта платформы."""

import json
import tempfile
import unittest
from pathlib import Path

from xgen import errors
from xgen.pair import matrix
from xgen.verify import pair as verify_pair


def spec(prop, value, described=None, style=None):
    return {
        "kind": "Catalog",
        "name": "Catalog_%s_%s" % (prop, value),
        "property": prop,
        "type": style,
        "value": {"text": value},
        "synonym": {"kind": "Catalog", "property": prop,
                    "value": described if described is not None else value,
                    "role": "variant"},
    }


def document(cases):
    return {
        "schema_version": 1,
        "case": "matrix/pair",
        "kind": "Catalog",
        "collection": "Catalogs",
        "objects": len(cases),
        "cases": [{"name": name, "property": prop}
                  for name, prop in cases],
        "excluded": [],
    }


def report(changed):
    return {
        "objects": [
            {"full_name": "Справочник.%s" % name, "name": name,
             "state": "changed",
             "properties": [{"name": "Свойство%d" % (index + 1),
                             "state": "Изменено"}
                            for index in range(count)]}
            for name, count in changed
        ],
        "summary": {},
    }


class GroupStates(unittest.TestCase):
    def test_boolean_gives_one_pair(self):
        pairs = matrix.group_states([
            spec("Hierarchical", "false"),
            spec("Hierarchical", "true"),
        ])
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0]["property"], "Hierarchical")
        self.assertEqual(pairs[0]["left_text"], "false")
        self.assertEqual(pairs[0]["right_text"], "true")

    def test_enum_gives_adjacent_pairs(self):
        pairs = matrix.group_states([
            spec("Kind", "A"), spec("Kind", "B"), spec("Kind", "C"),
        ])
        self.assertEqual([(item["left_text"], item["right_text"])
                          for item in pairs],
                         [("A", "B"), ("B", "C")])

    def test_duplicates_are_collapsed(self):
        pairs = matrix.group_states([
            spec("Kind", "A", described="same"),
            spec("Kind", "B", described="same"),
            spec("Kind", "C", described="other"),
        ])
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0]["right_text"], "other")

    def test_base_spec_is_skipped(self):
        base = {"kind": "Catalog", "name": "Catalog_Base",
                "property": None, "value": None, "synonym": {}}
        pairs = matrix.group_states([base, spec("A", "1"), spec("A", "2")])
        self.assertEqual(len(pairs), 1)

    def test_skipped_properties_are_absent(self):
        pairs = matrix.group_states(
            [spec("Type", "String"), spec("Type", "Number")],
            skip={"Type": "значение-ссылка"})
        self.assertEqual(pairs, [])

    def test_styles_are_separate_groups(self):
        pairs = matrix.group_states([
            spec("Value", "red", style="Color"),
            spec("Value", "blue", style="Color"),
            spec("Value", "large", style="Font"),
            spec("Value", "small", style="Font"),
        ])
        self.assertEqual(len(pairs), 2)


class CheckMatrix(unittest.TestCase):
    def test_matching_report_passes(self):
        checked = verify_pair.check_matrix(
            document([("A", "P"), ("B", "Q")]),
            report([("A", 1), ("B", 1)]))
        self.assertEqual(checked["objects"], 2)
        self.assertEqual(len(checked["properties"]), 2)

    def test_missing_object_is_error(self):
        with self.assertRaises(verify_pair.PairVerifyError):
            verify_pair.check_matrix(document([("A", "P"), ("B", "Q")]),
                                     report([("A", 1)]))

    def test_extra_object_is_error(self):
        with self.assertRaises(verify_pair.PairVerifyError):
            verify_pair.check_matrix(document([("A", "P")]),
                                     report([("A", 1), ("B", 1)]))

    def test_two_properties_are_error(self):
        with self.assertRaises(verify_pair.PairVerifyError):
            verify_pair.check_matrix(document([("A", "P")]),
                                     report([("A", 2)]))

    def test_unchanged_case_is_error(self):
        wrong = report([("A", 1)])
        wrong["objects"][0]["state"] = "unchanged"
        with self.assertRaises(verify_pair.PairVerifyError):
            verify_pair.check_matrix(document([("A", "P")]), wrong)

    def test_derived_type_without_properties_is_ignored(self):
        parsed = report([("A", 1)])
        parsed["objects"].append({
            "full_name": "СправочникОбъект.Справочник_UpdateDBCfg",
            "name": "Справочник_UpdateDBCfg", "state": "changed",
            "properties": []})
        checked = verify_pair.check_matrix(document([("A", "P")]), parsed)
        self.assertEqual(checked["objects"], 1)
        self.assertEqual(checked["ignored"],
                         ["СправочникОбъект.Справочник_UpdateDBCfg"])

    def test_expected_case_without_properties_is_error(self):
        with self.assertRaises(verify_pair.PairVerifyError):
            verify_pair.check_matrix(document([("A", "P")]),
                                     report([("A", 0)]))

    def test_body_case_needs_no_property(self):
        doc = document([("A", "Body.Flowchart")])
        doc["cases"][0]["family"] = "body"
        checked = verify_pair.check_matrix(doc, report([("A", 0)]))
        self.assertEqual(checked["objects"], 1)
        self.assertEqual(checked["properties"], [])

    def test_body_case_confirmed_by_platform_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            left = root / "left"
            right = root / "right"
            relative = "Interfaces/A/Ext/Interface.bin"
            for side, data in ((left, b"left"), (right, b"right")):
                target = side / relative
                target.parent.mkdir(parents=True)
                target.write_bytes(data)
            doc = document([("A", "Body.Interface")])
            doc["cases"][0].update({
                "family": "body",
                "expected": "changed",
                "files": [relative],
                "left_files": [relative],
                "right_files": [relative],
            })
            checked = verify_pair.check_matrix(
                doc, {"objects": [], "summary": {}},
                platform={"left": left, "right": right})
        self.assertEqual(checked["objects"], 1)
        self.assertEqual(checked["platform_body"], ["A"])

    def test_body_case_one_sided_delta_uses_declared_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            left = root / "left"
            right = root / "right"
            left.mkdir()
            relative = "Interfaces/A/Ext/Interface.bin"
            target = right / relative
            target.parent.mkdir(parents=True)
            target.write_bytes(b"right")
            doc = document([("A", "Body.Interface")])
            doc["cases"][0].update({
                "family": "body",
                "expected": "changed",
                "files": [relative],
                "left_files": [],
                "right_files": [relative],
            })
            checked = verify_pair.check_matrix(
                doc, {"objects": [], "summary": {}},
                platform={"left": left, "right": right})
        self.assertEqual(checked["platform_body"], ["A"])

    def test_body_case_missing_declared_export_is_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            left = root / "left"
            right = root / "right"
            left.mkdir()
            right.mkdir()
            relative = "Interfaces/A/Ext/Interface.bin"
            doc = document([("A", "Body.Interface")])
            doc["cases"][0].update({
                "family": "body",
                "expected": "changed",
                "files": [relative],
                "left_files": [],
                "right_files": [relative],
            })
            with self.assertRaises(verify_pair.PairVerifyError):
                verify_pair.check_matrix(
                    doc, {"objects": [], "summary": {}},
                    platform={"left": left, "right": right})

    def test_body_case_without_report_or_export_delta_is_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            left = root / "left"
            right = root / "right"
            relative = "Interfaces/A/Ext/Interface.bin"
            for side in (left, right):
                target = side / relative
                target.parent.mkdir(parents=True)
                target.write_bytes(b"same")
            doc = document([("A", "Body.Interface")])
            doc["cases"][0].update({
                "family": "body",
                "expected": "changed",
                "files": [relative],
                "left_files": [relative],
                "right_files": [relative],
            })
            with self.assertRaises(verify_pair.PairVerifyError):
                verify_pair.check_matrix(
                    doc, {"objects": [], "summary": {}},
                    platform={"left": left, "right": right})

    def test_repeated_same_property_is_one_delta(self):
        parsed = report([("A", 1)])
        parsed["objects"][0]["properties"] = [
            {"name": "Событие", "state": "Различаются значения", "depth": 3},
            {"name": "Событие", "state": "Различаются значения", "depth": 3},
        ]
        checked = verify_pair.check_matrix(document([("A", "Event")]), parsed)
        self.assertEqual(checked["properties"][0]["property"], "Событие")

    def test_allowed_platform_delta(self):
        doc = document([("A", "Type")])
        doc["kind"] = "CommonAttribute"
        parsed = report([("A", 2)])
        parsed["objects"][0]["properties"] = [
            {"name": "Тип", "state": "changed", "depth": 3},
            {"name": "Значение заполнения", "state": "Различия", "depth": 3},
        ]
        checked = verify_pair.check_matrix(doc, parsed)
        self.assertEqual(checked["platform_delta"][0]["extra"],
                         ["Значение заполнения"])

    def test_unallowed_extra_property_is_error(self):
        doc = document([("A", "Type")])
        doc["kind"] = "CommonAttribute"
        parsed = report([("A", 2)])
        parsed["objects"][0]["properties"] = [
            {"name": "Тип", "state": "changed", "depth": 3},
            {"name": "Комментарий", "state": "changed", "depth": 3},
        ]
        with self.assertRaises(verify_pair.PairVerifyError):
            verify_pair.check_matrix(doc, parsed)


class CheckChildMatrix(unittest.TestCase):
    def child_document(self, mode=None):
        child = {"kind": "Attribute", "name": "Атрибут1",
                 "property": "Comment"}
        if mode:
            child.update({"mode": mode, "added_name": "Атрибут1"})
        return {
            "schema_version": 1, "case": "matrix/pair", "kind": "Catalog",
            "collection": "Catalogs", "objects": 1,
            "cases": [{"name": "A", "property": "Attribute.Comment",
                       "family": "child", "child": child}],
            "excluded": [],
        }

    def root(self):
        return {"full_name": "Справочник.A", "name": "A",
                "state": "changed", "properties": []}

    def test_property_child(self):
        parsed = {"objects": [
            self.root(),
            {"full_name": "Справочник.A.Реквизит.Атрибут1",
             "name": "Атрибут1", "state": "changed",
             "properties": [{"name": "Комментарий", "state": "changed",
                             "depth": 4}]},
        ], "summary": {}}
        checked = verify_pair.check_matrix(self.child_document(), parsed)
        self.assertEqual(checked["objects"], 2)
        self.assertEqual(checked["properties"][0]["child"]["kind"],
                         "Attribute")

    def test_missing_child_is_error(self):
        parsed = {"objects": [self.root()], "summary": {}}
        with self.assertRaises(verify_pair.PairVerifyError):
            verify_pair.check_matrix(self.child_document(), parsed)

    def test_added_child(self):
        parsed = {"objects": [
            self.root(),
            {"full_name": "Справочник.A.Реквизит.Атрибут1",
             "name": "Атрибут1", "state": "only_in_second",
             "properties": []},
        ], "summary": {}}
        checked = verify_pair.check_matrix(
            self.child_document("absent-present"), parsed)
        self.assertEqual(checked["objects"], 2)

    def test_child_confirmed_by_raw_report_line(self):
        parsed = {"objects": [self.root()], "summary": {},
                  "raw": "\t\t- ***Справочник.A\n"
                         "\t\t\t- ***Справочник.A.Реквизит.Атрибут1\n"}
        checked = verify_pair.check_matrix(self.child_document(), parsed)
        self.assertEqual(checked["objects"], 2)
        self.assertEqual(checked["properties"][0]["property"], "Comment")

    def test_added_child_confirmed_by_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            left = root / "left"
            right = root / "right"
            (right / "Catalogs").mkdir(parents=True)
            left.mkdir()
            (right / "Catalogs" / "A.xml").write_text(
                "<Attribute><Name>Атрибут1</Name></Attribute>",
                encoding="utf-8")
            parsed = {"objects": [self.root()], "summary": {}}
            checked = verify_pair.check_matrix(
                self.child_document("absent-present"), parsed,
                platform={"left": left, "right": right})  # parent A
        self.assertEqual(checked["objects"], 2)

    def test_added_child_state_is_checked(self):
        parsed = {"objects": [
            self.root(),
            {"full_name": "Справочник.A.Реквизит.Атрибут1",
             "name": "Атрибут1", "state": "changed",
             "properties": []},
        ], "summary": {}}
        with self.assertRaises(verify_pair.PairVerifyError):
            verify_pair.check_matrix(
                self.child_document("absent-present"), parsed)


class ChildPairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from xgen.model import platform, xdto

        try:
            cls.model = xdto.XDToModel.from_platform_bin(
                platform.find("8.3.27.2214"))
        except Exception as error:  # noqa: BLE001 - нет платформы
            raise unittest.SkipTest(str(error))

    def cases(self, kind):
        return matrix.child_pairs(self.model, kind, limit=2)

    def test_catalog_has_attribute_and_form_pairs(self):
        items = self.cases("Catalog")
        properties = {item["property"] for item in items}
        self.assertIn("Attribute.PasswordMode", properties)
        self.assertIn("Attribute.absent-present", properties)
        self.assertIn("Attribute.1-2", properties)
        self.assertIn("Form.absent-present", properties)
        self.assertIn("Template.1-2", properties)
        self.assertTrue(any(item["child"]["kind"] == "Form"
                            for item in items))

    def test_document_has_tabular_section_attribute(self):
        items = self.cases("Document")
        properties = {item["property"] for item in items}
        self.assertTrue(any(prop.startswith("TabularSection.")
                            and ".Attribute." in prop
                            for prop in properties))
        self.assertIn("TabularSection.Attribute.absent-present", properties)
        self.assertIn("TabularSection.Attribute.1-2", properties)

    def test_external_source_has_tables_and_cubes(self):
        items = self.cases("ExternalDataSource")
        properties = {item["property"] for item in items}
        self.assertTrue(any(prop.startswith("Table.") for prop in properties))
        self.assertTrue(any(prop.startswith("Cube.") for prop in properties))
        self.assertIn("EDS.Table.absent-present", properties)
        self.assertIn("EDS.Table.1-2", properties)
        self.assertIn("EDS.Cube.absent-present", properties)
        self.assertIn("EDS.Cube.DimensionTable.absent-present", properties)

    def test_enum_value_presence_and_count(self):
        excluded = []
        items = matrix.child_pairs(self.model, "Enum", limit=2,
                                   excluded=excluded)
        modes = {(item["child"]["kind"], item["child"].get("mode"))
                 for item in items if item["child"].get("mode")}
        self.assertIn(("EnumValue", "absent-present"), modes)
        self.assertIn(("EnumValue", "1-2"), modes)
        self.assertFalse(any("EnumValue.absent-present" in item["property"]
                             for item in excluded))


class NewValuePairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from xgen.model import platform, versions, xdto

        if not platform.candidates():
            raise unittest.SkipTest("платформа 1С не установлена")
        binary = platform.find()
        cls.model = xdto.XDToModel.from_platform_bin(binary)
        cls.xml_version = (versions.xml_version(binary.parent.name)
                           or "2.20")

    def test_palette_color_color_pairs(self):
        from xgen import versioning

        if "PaletteColor" not in self.model.kinds:
            self.skipTest("нет вида PaletteColor")
        color_prop = next((prop for prop in self.model.properties("PaletteColor")
                           if prop.name == "Color"), None)
        if color_prop is None:
            self.skipTest("нет PaletteColor.Color")
        with versioning.use(self.xml_version), \
                versioning.use_model(self.model):
            items, excluded = matrix.cases(
                self.model, "PaletteColor", limit=6)
        cases = [item for item in items if item["property"] == "Color"]
        self.assertEqual(len(cases), 5)
        self.assertFalse([item for item in excluded
                          if item.get("property") == "Color"])
        self.assertEqual(
            {(item["left_text"], item["right_text"]) for item in cases},
            {("#000000", "#FFFFFF"), ("#FFFFFF", "auto"),
             ("auto", "style:FormBackColor"),
             ("style:FormBackColor", "web:AliceBlue"),
             ("web:AliceBlue", "win:ButtonFace")})

    def test_enum_value_color_pairs(self):
        from xgen import versioning

        color_prop = next((prop
                           for prop in self.model.properties("EnumValue")
                           if prop.name == "Color"), None)
        if color_prop is None:
            self.skipTest("нет EnumValue.Color")
        with versioning.use(self.xml_version), \
                versioning.use_model(self.model):
            items = matrix.child_pairs(self.model, "Enum", limit=6)
        cases = [item for item in items
                 if item["property"] == "EnumValue.Color"]
        self.assertEqual(len(cases), 5)
        self.assertEqual(
            {(item["child"]["left"], item["child"]["right"])
             for item in cases},
            {("#000000", "#FFFFFF"), ("#FFFFFF", "auto"),
             ("auto", "style:FormBackColor"),
             ("style:FormBackColor", "web:AliceBlue"),
             ("web:AliceBlue", "win:ButtonFace")})


class ReferencePairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from xgen.model import platform, xdto

        try:
            cls.model = xdto.XDToModel.from_platform_bin(
                platform.find("8.3.27.2214"))
        except Exception as error:  # noqa: BLE001 - нет платформы
            raise unittest.SkipTest(str(error))

    def test_forms_and_lists_are_pairs(self):
        from xgen import versioning

        with versioning.use("2.20"):
            items, excluded = matrix.cases(self.model, "Catalog", limit=2)
        properties = {item["property"] for item in items}
        self.assertIn("DefaultFolderForm", properties)
        self.assertIn("Owners", properties)
        self.assertFalse(any("значение-ссылка" in item["reason"]
                             for item in excluded))

    def test_self_paths_are_pairs(self):
        from xgen import versioning

        with versioning.use("2.20"):
            report, _ = matrix.cases(self.model, "Report", limit=2)
            task, _ = matrix.cases(self.model, "Task", limit=2)
        self.assertTrue(any(item["property"] == "MainDataCompositionSchema"
                            and item["right_spec"].get("self_template")
                            for item in report))
        self.assertTrue(any(item["property"] == "MainAddressingAttribute"
                            for item in task))

    def test_child_reference_slots(self):
        items = matrix.child_pairs(self.model, "CalculationRegister", limit=2)
        properties = {item["property"] for item in items}
        self.assertIn("Attribute.ScheduleLink", properties)
        self.assertIn("Dimension.ScheduleLink", properties)

    def test_binary_field_has_boolean_attribute(self):
        items = matrix.child_pairs(self.model, "Catalog", limit=2)
        case = next(item for item in items
                    if item["property"] ==
                    "Attribute.BinaryDataStorageLocationUseField")
        attributes = case["children"]["attributes"]
        self.assertTrue(any(item["name"] == "ФлагХранения"
                            for item in attributes))

    def test_cases_all_values_lifts_cap(self):
        from xgen import versioning
        from xgen.cases import variants

        tight = dict(variants.load_rules(), maxValuesPerProperty=2,
                     maxValuesByProperty={})
        with versioning.use("2.20"):
            default, _ = matrix.cases(self.model, "CommonCommand", rules=tight)
            full, _ = matrix.cases(
                self.model, "CommonCommand", rules=tight, all_values=True)
        default_sc = [item for item in default
                      if item["property"] == "Shortcut"]
        full_sc = [item for item in full if item["property"] == "Shortcut"]
        self.assertEqual(len(default_sc), 1)
        self.assertGreater(len(full_sc), len(default_sc))


class Manifest(unittest.TestCase):
    def test_round_trip(self):
        directory = Path(tempfile.mkdtemp())
        path = directory / "pairs.json"
        path.write_text(json.dumps(document([("A", "P")])), encoding="utf-8")
        loaded = matrix.read(path)
        self.assertEqual(loaded["kind"], "Catalog")

    def test_wrong_manifest_is_error(self):
        directory = Path(tempfile.mkdtemp())
        path = directory / "pairs.json"
        path.write_text(json.dumps({"case": "other"}), encoding="utf-8")
        with self.assertRaises(matrix.MatrixError):
            matrix.read(path)
        self.assertTrue(issubclass(matrix.MatrixError, errors.XgenError))


if __name__ == "__main__":
    unittest.main()
