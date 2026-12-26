"""Unit tests for programmatic deep `Ext/*` auxiliary XML builders."""

import unittest
import xml.etree.ElementTree as ET

from xgen import textio, versioning
from xgen.bodies import ext_builders


class DeepExtBuilders(unittest.TestCase):
    def _assert_valid_1c_xml(self, xml_text: str, xml_version: str = "2.20"):
        data = textio.encode_xml(xml_text, xml_version=xml_version)
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
        self.assertFalse(data.endswith(b"\n"))
        root = ET.fromstring(data.decode("utf-8-sig"))
        self.assertTrue(root.tag)
        return data.decode("utf-8-sig")

    def test_deep_dcs_contains_all_rich_sections(self):
        text = self._assert_valid_1c_xml(ext_builders.build_dcs())
        for marker in (
            'xsi:type="DataSetUnion"',
            'xsi:type="DataSetQuery"',
            'xsi:type="DataSetObject"',
            "<objectName>ObjTable0</objectName>",
            "<dataSetLink>",
            "<calculatedField>",
            "<totalField>",
            "<parameter>",
            "<dcsset:userFields>",
            "<dcsset:selection>",
            "<dcsset:filter>",
            "<dcsset:order>",
            "<dcsset:conditionalAppearance>",
            'xsi:type="dcsset:StructureItemGroup"',
            'xsi:type="dcsset:StructureItemTable"',
            'xsi:type="dcsset:StructureItemChart"',
        ):
            self.assertIn(marker, text)

    def test_deep_rights_covers_families_rls_and_templates(self):
        text = self._assert_valid_1c_xml(ext_builders.build_rights("DeepExtCfg"))
        for marker in (
            "Catalog.Cat0",
            "Catalog.Cat0.Attribute.Attr0",
            "Catalog.Cat0.TabularSection.Tab0.Attribute.TabAttr0",
            "Document.Doc0",
            "Document.Doc0.Attribute.Attr0",
            "InformationRegister.InfoReg0",
            "AccumulationRegister.AccReg0",
            "AccountingRegister.AcctReg0",
            "CalculationRegister.CalcReg0",
            "ChartOfAccounts.CoA0",
            "ChartOfCharacteristicTypes.CoCT0",
            "ChartOfCalculationTypes.CoCalc0",
            "BusinessProcess.BP0",
            "Task.Task0",
            "ExchangePlan.ExPlan0",
            "Constant.Const0",
            "CommonCommand.Cmd0",
            "FilterCriterion.Filter0",
            "Report.Rep0",
            "DataProcessor.DP0",
            "DocumentJournal.DocJrn0",
            "Sequence.Seq0",
            "SessionParameter.SessParam0",
            "Subsystem.Sub0",
            "<restrictionByCondition>",
            "TplByCode(MinCode)",
            "TplNotDeleted(Param)",
        ):
            self.assertIn(marker, text)
        self.assertLess(
            text.index("TplByCode(MinCode)"),
            text.index("TplNotDeleted(Param)"))

    def test_deep_predefined_all_four_kinds(self):
        cat = self._assert_valid_1c_xml(
            ext_builders.build_predefined("Catalog", "Cat0"))
        self.assertIn('xsi:type="CatalogPredefinedItems"', cat)
        self.assertIn("<ChildItems>", cat)
        self.assertIn("<Name>DeepLeaf0</Name>", cat)

        coa = self._assert_valid_1c_xml(
            ext_builders.build_predefined("ChartOfAccounts", "CoA0", coct="CoCT0"))
        self.assertIn('xsi:type="ChartOfAccountsPredefinedItems"', coa)
        self.assertIn("<AccountingFlags>", coa)
        self.assertIn("<ExtDimensionTypes>", coa)
        self.assertIn('name="ChartOfCharacteristicTypes.CoCT0.DimKind0"', coa)

        coct = self._assert_valid_1c_xml(
            ext_builders.build_predefined("ChartOfCharacteristicTypes", "CoCT0"))
        self.assertIn('xsi:type="PlanOfCharacteristicKindPredefinedItems"', coct)
        self.assertIn("<v8:Type>xs:string</v8:Type>", coct)
        self.assertIn("<v8:Type>xs:decimal</v8:Type>", coct)

        cocalc = self._assert_valid_1c_xml(
            ext_builders.build_predefined("ChartOfCalculationTypes", "CoCalc0"))
        self.assertIn('xsi:type="CalculationTypePredefinedItems"', cocalc)
        self.assertIn("<ActionPeriodIsBase>false</ActionPeriodIsBase>", cocalc)
        self.assertLess(cocalc.index("<Base>"), cocalc.index("<Leading>"))
        self.assertLess(cocalc.index("<Leading>"), cocalc.index("<Displaced>"))

    def test_deep_flowchart_covers_all_route_point_types(self):
        text = self._assert_valid_1c_xml(ext_builders.build_flowchart("BP0"))
        for marker in (
            "<Start ",
            "<Activity ",
            "<Condition ",
            "<Switch ",
            "<Case>",
            "<Split ",
            "<Join ",
            "<Processing ",
            "<SubBusinessProcess ",
            "<Completion ",
            "<Decoration ",
            "<ConnectionLine ",
            'name="SwitchProcessing"',
            '<Angle xsi:type="xs:decimal">0</Angle>',
        ):
            self.assertIn(marker, text)

    def test_deep_command_interface_all_five_sections(self):
        for section in ("Subsystem", "MainSection"):
            with self.subTest(section=section):
                text = self._assert_valid_1c_xml(
                    ext_builders.build_command_interface(section=section))
                for marker in (
                    "<CommandsVisibility>",
                    "<CommandsPlacement>",
                    "<CommandsOrder>",
                    "<SubsystemsOrder>",
                    "<GroupsOrder>",
                ):
                    self.assertIn(marker, text)

    def test_versioning_for_2_21_and_2_22(self):
        for xml_ver in ("2.21", "2.22"):
            with self.subTest(xml_version=xml_ver), versioning.use(xml_ver):
                dcs = self._assert_valid_1c_xml(
                    ext_builders.build_dcs(), xml_version=xml_ver)
                fc = self._assert_valid_1c_xml(
                    ext_builders.build_flowchart("BP0"), xml_version=xml_ver)
                ci = self._assert_valid_1c_xml(
                    ext_builders.build_command_interface(), xml_version=xml_ver)
                self.assertIn(
                    'xmlns:pal="http://v8.1c.ru/8.1/data/ui/colors/palette"',
                    dcs)
                self.assertIn('version="%s"' % xml_ver, fc)
                self.assertIn('version="%s"' % xml_ver, ci)


if __name__ == "__main__":
    unittest.main()
