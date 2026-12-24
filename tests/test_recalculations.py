"""Перерасчёты регистра расчёта и измерения перерасчёта."""

import unittest

from xgen import generate, versioning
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


if __name__ == "__main__":
    unittest.main()
