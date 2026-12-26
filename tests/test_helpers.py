"""Служебные объекты и разворачивание коротких описаний детей."""

import unittest

from xgen.cases import expand, helpers


class Expand(unittest.TestCase):
    def test_short_child_becomes_render_data(self):
        data = expand.child_data("Attribute", {"name": "А", "length": 25},
                                 "Catalog", "С")
        self.assertEqual(data["name"], "А")
        self.assertIn("<v8:Length>25</v8:Length>", data["type"])
        self.assertIn('xsi:type="xs:string"', data["fillValue"])
        self.assertTrue(data["uuid"])

    def test_scalars_are_camel_cased(self):
        data = expand.child_data("ChartOfCalculationTypes",
                                 {"name": "П", "actionPeriodUse": True},
                                 "Configuration", "К")
        self.assertTrue(data["actionPeriodUse"])

    def test_nested_collection(self):
        data = expand.child_data("TabularSection",
                                 {"name": "ТЧ", "attributes": [{"name": "Р"}]},
                                 "Catalog", "С")
        self.assertEqual(data["attributes"][0]["name"], "Р")
        self.assertTrue(data["attributes"][0]["uuid"])


class Helpers(unittest.TestCase):
    def test_helper_names_match_ref_pool(self):
        import json

        from xgen import paths

        rules = json.loads((paths.TEMPLATES / "matrix_rules.json")
                           .read_text(encoding="utf-8"))
        known = helpers.ref_names()
        for kind, refs in (rules.get("refPool") or {}).items():
            for ref in refs:
                self.assertIn(ref, known, "%s: %s" % (kind, ref))

    def test_register_records_follow_write_mode(self):
        independent = helpers.specs([("InformationRegister", "ИР")])
        document = next(item for item in independent
                        if item["kind"] == "Document")
        # Служебные регистры в списке остаются: им тоже нужен регистратор.
        self.assertNotIn("InformationRegister.ИР",
                         document["registerRecords"])
        subordinate = helpers.specs([{"kind": "InformationRegister",
                                      "name": "ИР",
                                      "mode": "SubordinateToRecorder"}])
        document = next(item for item in subordinate
                        if item["kind"] == "Document")
        self.assertIn("InformationRegister.ИР", document["registerRecords"])

    def test_helper_children_have_type(self):
        spec = next(item for item in helpers.specs([])
                    if item["kind"] == "SessionParameter")
        data = helpers.children(spec)
        self.assertIn("v8:Type", data["type"])

    def test_extras_are_included(self):
        kinds = {item["kind"] for item in helpers.specs([])}
        self.assertIn("CommonForm", kinds)
        self.assertIn("CommonPicture", kinds)
        self.assertIn("Enum", kinds)

    def test_excluded_kinds_for_external_source_2_5(self):
        from xgen import versioning

        with versioning.use("2.5"):
            self.assertEqual(
                helpers.excluded_kinds({"ExternalDataSource"}),
                {"ChartOfCalculationTypes", "CalculationRegister"})
        with versioning.use("2.6"):
            self.assertEqual(helpers.excluded_kinds({"ExternalDataSource"}),
                             set())
        self.assertEqual(
            helpers.references_of_kinds({"ChartOfCalculationTypes"}),
            {"ChartOfCalculationTypes.ПланВидовРасчета_UpdateDBCfg",
             "ChartOfCalculationTypes.ПланВидовРасчета2_UpdateDBCfg"})

    def test_referenced_names_use_given_current_texts(self):
        self.assertEqual(helpers.referenced_names(["<Name>Пусто</Name>"]),
                         set())
        selected = helpers.referenced_names([
            "<Name>Catalog.Справочник_UpdateDBCfg</Name>"])
        self.assertIn("Справочник_UpdateDBCfg", selected)
        fo_selected = helpers.referenced_names([
            "<Item>FunctionalOption.ФункциональнаяОпция_UpdateDBCfg</Item>"])
        self.assertIn("ФункциональнаяОпция_UpdateDBCfg", fo_selected)
        self.assertIn("Константа_UpdateDBCfg", fo_selected)


if __name__ == "__main__":
    unittest.main()
