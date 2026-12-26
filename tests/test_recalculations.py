"""Перерасчёты регистра расчёта и измерения перерасчёта."""

import unittest

from xgen import generate, values, versioning
from xgen.cases import helpers, recalculations, variants
from xgen.model import platform, xdto


@unittest.skipUnless(platform.candidates(), "платформа 1С не установлена")
class Recalculation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = xdto.XDToModel.from_platform_bin(platform.find())
        cls.rules = variants.load_rules()

    def specs(self, limit=6):
        with versioning.use("2.21"), versioning.use_model(self.model):
            return recalculations.specs(
                self.model, "CalculationRegister", self.rules, limit=limit)

    def test_specs_cover_recalculation_and_dimension_properties(self):
        specs = self.specs()
        properties = {item["property"] for item in specs if item["property"]}
        self.assertIn("Recalculation.DataLockControlMode", properties)
        self.assertIn("Recalculation.Dimension.RegisterDimension", properties)
        self.assertIn("Recalculation.Dimension.LeadingRegisterData",
                      properties)
        self.assertIsNone(specs[0]["property"])
        self.assertTrue(all(recalculations.RECALC_PATH in item["extra_files"]
                            for item in specs))

    def test_recalculation_lock_mode_variants(self):
        specs = self.specs()
        lock_modes = [item for item in specs
                      if item["property"] == "Recalculation.DataLockControlMode"]
        values_ = {item["synonym"]["value"] for item in lock_modes}
        self.assertEqual(values_, {"Automatic", "Managed",
                                   "AutomaticAndManaged"})
        for item in lock_modes:
            text = item["extra_files"][recalculations.RECALC_PATH]
            self.assertIn("<DataLockControlMode>%s</DataLockControlMode>"
                          % item["synonym"]["value"], text)
            self.assertIn("<RegisterDimension>CalculationRegister.%s."
                          "Dimension.Dimension1</RegisterDimension>"
                          % item["name"], text)

    def test_parent_synonym_carries_case_marker(self):
        specs = self.specs()
        for index in (0, next(i for i, item in enumerate(specs)
                              if item["property"] ==
                              "Recalculation.DataLockControlMode"),
                      next(i for i, item in enumerate(specs)
                           if item["property"] ==
                           "Recalculation.Dimension.RegisterDimension")):
            item = specs[index]
            self.assertIn(item["marker"], item["parent_text"])

    def test_dimension_uuids_are_unique_between_variants(self):
        import re

        uuids = []
        for item in self.specs():
            text = item["extra_files"][recalculations.RECALC_PATH]
            found = re.search(r'<Dimension uuid="([^"]+)"', text)
            self.assertIsNotNone(found)
            uuids.append(found.group(1))
        self.assertEqual(len(uuids), len(set(uuids)))

    def test_base_recalculation_file(self):
        spec = self.specs()[0]
        name = spec["name"]
        recalc = spec["extra_files"][recalculations.RECALC_PATH]
        self.assertIn("<Recalculation uuid=", recalc)
        self.assertIn("<Name>Перерасчет1</Name>", recalc)
        self.assertIn('category="Record"', recalc)
        self.assertIn('category="Manager"', recalc)
        self.assertIn('category="RecordSet"', recalc)
        self.assertIn(
            "<RegisterDimension>CalculationRegister.%s.Dimension.Dimension1"
            "</RegisterDimension>" % name, recalc)
        self.assertIn("<LeadingRegisterData/>", recalc)
        self.assertIn("<Recalculation>Перерасчет1</Recalculation>",
                      spec["parent_text"])
        self.assertNotIn("@OWNER@", recalc)
        self.assertNotIn("@OWNER@", spec["parent_text"])

    def test_leading_data_variants_stay_resolvable(self):
        specs = self.specs()
        leading = [item for item in specs
                   if item["property"] ==
                   "Recalculation.Dimension.LeadingRegisterData"]
        self.assertGreaterEqual(len(leading), 3)
        combined = next(item for item in leading
                        if "|" in item["synonym"]["value"])
        text = combined["extra_files"][recalculations.RECALC_PATH]
        name = combined["name"]
        self.assertIn(
            "CalculationRegister.%s.Dimension.Dimension1" % name, text)
        self.assertIn(
            "CalculationRegister.%s.Resource.Resource1" % name, text)
        self.assertIn("<LeadingRegisterData>\n", text)
        self.assertNotIn("@OWNER@", text)

    def test_helper_chart_allows_recalculations(self):
        spec = next(item for item in helpers.specs([])
                    if item["kind"] == "ChartOfCalculationTypes")
        data = helpers.children(spec)
        self.assertEqual(data.get("dependenceOnCalculationTypes"),
                         "OnActionPeriod")
        self.assertIn("ChartOfCalculationTypes.ПланВидовРасчета_UpdateDBCfg",
                      data.get("baseCalculationTypes") or [])
        with versioning.use("2.21"), versioning.use_model(self.model):
            text = generate.render_object(
                "ChartOfCalculationTypes", spec["name"], children=data)
        self.assertIn("<DependenceOnCalculationTypes>OnActionPeriod"
                      "</DependenceOnCalculationTypes>", text)
        self.assertIn("ChartOfCalculationTypes.ПланВидовРасчета_UpdateDBCfg",
                      text)

    def pair_items(self, limit=2):
        from xgen.pair import matrix as pair_matrix

        excluded = []
        with versioning.use("2.21"), versioning.use_model(self.model):
            items = pair_matrix.child_pairs(
                self.model, "CalculationRegister", rules=self.rules,
                limit=limit, excluded=excluded)
        return [item for item in items
                if item["property"].startswith("Recalculation.")], excluded

    def test_pair_cases_cover_recalculation_and_exclude_single_value(self):
        items, excluded = self.pair_items()
        properties = {item["property"] for item in items}
        self.assertIn("Recalculation.DataLockControlMode", properties)
        self.assertIn("Recalculation.Dimension.LeadingRegisterData",
                      properties)
        self.assertNotIn("Recalculation.Dimension.RegisterDimension",
                         properties)
        reason = next((item["reason"] for item in excluded
                       if item["property"] ==
                       "Recalculation.Dimension.RegisterDimension"), "")
        self.assertIn("единственное допустимое значение", reason)
        for item in items:
            self.assertEqual(item["family"], "child")
            self.assertTrue(item["child"]["recalculation"])
            self.assertNotIn("@OWNER@", item["marker"])
            self.assertNotIn("@OWNER@", item["child"]["left"])
            self.assertNotIn("@OWNER@", item["child"]["right"])
            self.assertEqual(
                set(item["left_extra_files"]),
                {recalculations.RECALC_PATH})
            self.assertEqual(
                set(item["right_extra_files"]),
                {recalculations.RECALC_PATH})
            left = item["left_extra_files"][recalculations.RECALC_PATH]
            right = item["right_extra_files"][recalculations.RECALC_PATH]
            self.assertNotEqual(left, right)
            self.assertNotIn("@OWNER@", left)
            self.assertNotIn("@OWNER@", right)
            self.assertIn("<Name>Перерасчет1</Name>", left)
            self.assertIn("CalculationRegister.%s." % item["name"], left)
            self.assertEqual(
                item["children"].get("recalculations"),
                [{"name": recalculations.RECALC_NAME}])

    def test_pair_limit_one_distinguishes_single_value_domain(self):
        items, excluded = self.pair_items(limit=1)
        self.assertFalse(items)
        reasons = {item["property"]: item["reason"] for item in excluded}
        register = reasons["Recalculation.Dimension.RegisterDimension"]
        self.assertIn("единственное допустимое значение", register)
        for prop in ("Recalculation.DataLockControlMode",
                     "Recalculation.Dimension.LeadingRegisterData"):
            self.assertIn("limit=1", reasons[prop])
            self.assertNotIn("единственное допустимое значение", reasons[prop])
            self.assertNotIn("RegisterDimension", reasons[prop])

    def test_pair_variants_differ_only_by_declared_property(self):
        import difflib

        items, _ = self.pair_items()
        for item in items:
            left = item["left_extra_files"][recalculations.RECALC_PATH]
            right = item["right_extra_files"][recalculations.RECALC_PATH]
            changed = [line[1:].strip()
                       for line in difflib.unified_diff(
                           left.splitlines(), right.splitlines(), n=0)
                       if line.startswith(("+", "-"))
                       and not line.startswith(("+++", "---"))]
            self.assertTrue(changed)
            prop = item["child"]["property"]
            if prop == "DataLockControlMode":
                self.assertTrue(all("<DataLockControlMode>" in line
                                    for line in changed))
            else:
                self.assertTrue(all("LeadingRegisterData" in line
                                    or "<xr:Item" in line
                                    for line in changed))
            self.assertEqual(item["child"]["kind"],
                             "Dimension" if prop == "LeadingRegisterData"
                             else "Recalculation")

    def test_all_values_recalculations_and_matrix(self):
        with versioning.use("2.21"), versioning.use_model(self.model), \
                values.use_all_values(True):
            specs = recalculations.specs(
                self.model, "CalculationRegister", self.rules)
            pairs = generate.matrix(
                self.model, "CalculationRegister", "CalcAll",
                rules=self.rules, xml_version="2.21")
        props = {item["property"] for item in specs if item["property"]}
        self.assertIn("Recalculation.DataLockControlMode", props)
        self.assertIn("Recalculation.Dimension.LeadingRegisterData", props)
        matrix_props = {spec["property"] for spec, _ in pairs
                        if spec.get("property")}
        self.assertIn("Recalculation.DataLockControlMode", matrix_props)
        self.assertIn("Recalculation.Dimension.LeadingRegisterData",
                      matrix_props)


if __name__ == "__main__":
    unittest.main()
