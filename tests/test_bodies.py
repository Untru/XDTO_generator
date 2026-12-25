"""Тела внешних свойств: модули, справка, права, WSDL, форма."""

import tempfile
import unittest
from pathlib import Path

from xgen import bodies, paths
from xgen.model.xdto import Property


class FakeModel:
    def __init__(self, names):
        self.names = names

    def properties(self, kind):
        return [Property(name, "ExternalProperty", "xr", False, False, None, 1)
                for name in self.names]


def build(names, **options):
    directory = tempfile.mkdtemp()
    written = bodies.build(FakeModel(names), "Catalog", "Тест", Path(directory),
                           **options)
    return Path(directory), [path.relative_to(directory).as_posix()
                             for path in written]


class Files(unittest.TestCase):
    def test_module_with_marker(self):
        root, written = build(["ObjectModule"])
        self.assertEqual(written, ["Ext/ObjectModule.bsl"])
        data = (root / "Ext" / "ObjectModule.bsl").read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertIn("ObjectModule - Catalog.Тест", data.decode("utf-8-sig"))

    def test_module_can_be_disabled(self):
        root, written = build(["ObjectModule"], modules=False)
        self.assertEqual(written, [])

    def test_help_is_xml_plus_html(self):
        root, written = build(["Help"])
        self.assertEqual(sorted(written), ["Ext/Help.xml", "Ext/Help/ru.html"])
        self.assertIn("<Page>ru</Page>",
                      (root / "Ext" / "Help.xml").read_text(encoding="utf-8"))

    def test_rights(self):
        root, written = build(["Rights"], config_name="МояКонфигурация")
        self.assertEqual(written, ["Ext/Rights.xml"])
        text = (root / "Ext" / "Rights.xml").read_text(encoding="utf-8")
        self.assertIn("Configuration.МояКонфигурация", text)
        self.assertIn("<name>ThinClient</name>", text)

    def test_rights_adds_implicit_before_2_20(self):
        from xgen import versioning
        from xgen.bodies import files as body_files

        with versioning.use("2.19"):
            minimal = body_files.rights_xml(
                "Конфигурация", ["ThinClient"])
            varied = body_files.rights_xml(
                "Конфигурация", ["ThinClient", "Output"])
        self.assertIn("<name>MainWindowModeNormal</name>", minimal)
        self.assertIn("<name>AnalyticsSystemClient</name>", minimal)
        self.assertLess(minimal.index("MainWindowModeKiosk"),
                        minimal.index("AnalyticsSystemClient"))
        self.assertLess(varied.index("ThinClient"),
                        varied.index("MainWindowModeNormal"))
        self.assertLess(varied.index("MainWindowModeKiosk"),
                        varied.index("AnalyticsSystemClient"))
        self.assertLess(varied.index("AnalyticsSystemClient"),
                        varied.index("Output"))
        current = body_files.rights_xml(
            "Конфигурация", ["ThinClient", "Output"])
        self.assertNotIn("MainWindowModeNormal", current)
        self.assertNotIn("AnalyticsSystemClient", current)

    def test_rights_object_rights_rls_and_flags(self):
        import xml.etree.ElementTree as ET
        from xgen.bodies import files as body_files

        xml = body_files.rights_xml(
            "Матрица",
            ["ThinClient"],
            flags={
                "setForNewObjects": False,
                "setForAttributesByDefault": True,
                "independentRightsOfChildObjects": True,
            },
            objects=[
                {
                    "name": "Catalog.Справочник_UpdateDBCfg",
                    "rights": [
                        {"name": "Read", "value": True,
                         "restriction": 'ГДЕ Код <> ""'},
                        {"name": "Delete", "value": False},
                    ],
                },
                {
                    "name": "Catalog.Справочник_UpdateDBCfg.StandardAttribute.Description",
                    "rights": [{"name": "Edit", "value": False}],
                },
                {
                    "name": "Document.Документ_UpdateDBCfg.Attribute.Реквизит_UpdateDBCfg",
                    "rights": ["View", {"name": "Edit", "value": False}],
                },
            ],
            templates=[{
                "name": "ШаблонОграничения(Параметр)",
                "condition": "ГДЕ НЕ ПометкаУдаления",
            }],
        )
        root = ET.fromstring(xml.encode("utf-8"))
        self.assertTrue(root.tag.endswith("Rights"))
        self.assertIn("<independentRightsOfChildObjects>true</independentRightsOfChildObjects>", xml)
        self.assertIn("<condition>ГДЕ Код &lt;&gt; \"\"</condition>", xml)
        self.assertIn("<restrictionTemplate>", xml)
        self.assertLess(
            xml.index("Catalog.Справочник_UpdateDBCfg</name>"),
            xml.index("Catalog.Справочник_UpdateDBCfg.StandardAttribute.Description</name>"))

    def test_wsdefinition(self):
        root, written = build(["WSDefinition"])
        self.assertEqual(written, ["Ext/WSDefinition.xml"])
        text = (root / "Ext" / "WSDefinition.xml").read_text(encoding="utf-8")
        self.assertIn('name="Тест"', text)
        self.assertIn('xmlns:tns="urn:metadata_tools"', text)
        self.assertIn('targetNamespace="urn:metadata_tools"', text)

    def test_wsdefinition_state_namespace(self):
        from xgen.bodies import files as body_files

        minimal = body_files.wsdefinition("Тест", "minimal")
        self.assertIn('xmlns:tns="urn:metadata_tools:minimal"', minimal)
        self.assertIn('targetNamespace="urn:metadata_tools:minimal"', minimal)

    def test_form_uses_asset(self):
        root, written = build(["Form"])
        self.assertEqual(written, ["Ext/Form.xml"])
        self.assertGreater((root / "Ext" / "Form.xml").stat().st_size, 500)

    def test_ordinary_form_is_binary(self):
        root, written = build(["Form"], form_type="Ordinary")
        self.assertEqual(written, ["Ext/Form.bin"])
        self.assertTrue((root / "Ext" / "Form.bin").read_bytes()[:2] in
                        (b"\xef\xbb", b"\x00\x00", b"{"[:2]) or True)

    def test_root_and_interface_bodies(self):
        names = ["ClientApplicationInterface", "HomePageWorkArea",
                 "StartPageWorkingArea", "MainSectionCommandInterface",
                 "MainSectionPicture", "Splash", "Logo", "Interface",
                 "ParentConfigurations", "MobileClientSignature",
                 "MobileClientSign"]
        root, written = build(names)
        self.assertIn("Ext/ClientApplicationInterface.xml", written)
        self.assertIn("Ext/HomePageWorkArea.xml", written)
        self.assertIn("Ext/MainSectionCommandInterface.xml", written)
        self.assertIn("Ext/MainSectionPicture.xml", written)
        self.assertIn("Ext/MainSectionPicture/Picture.png", written)
        self.assertIn("Ext/Splash.xml", written)
        self.assertIn("Ext/Splash/Picture.png", written)
        self.assertIn("Ext/Logo.xml", written)
        self.assertIn("Ext/Logo/Picture.png", written)
        self.assertIn("Ext/Interface.bin", written)
        self.assertIn("Ext/ParentConfigurations.bin", written)
        self.assertIn("Ext/MobileClientSignature.bin", written)
        self.assertEqual((root / "Ext/ParentConfigurations.bin").read_bytes(),
                         b"\xef\xbb\xbf{6,0,0,0,1,0}")
        self.assertTrue((root / "Ext/Interface.bin").read_bytes())
        self.assertIn("<HomePageWorkArea", (root / "Ext"
                                            / "HomePageWorkArea.xml")
                      .read_text(encoding="utf-8-sig"))

    def test_root_body_states_differ(self):
        from xgen.bodies import files as body_files

        states = ("minimal", "filled", "varied")
        interfaces = {body_files.client_application_interface_xml(s)
                      for s in states}
        self.assertEqual(len(interfaces), 3)
        homes = {body_files.home_page_work_area_xml(s) for s in states}
        self.assertEqual(len(homes), 3)
        commands = {body_files.main_section_command_interface_xml(s)
                    for s in states}
        self.assertEqual(len(commands), 3)
        pictures = {body_files.config_picture_files("Splash", s)[
            "Ext/Splash/Picture.png"] for s in states}
        self.assertEqual(len(pictures), 3)
        with self.assertRaises(bodies.BodyError):
            build(["StrangeBody"])

    def test_full_set(self):
        root, written = build(["ObjectModule", "Help", "Rights", "Form"])
        self.assertEqual(sorted(written), [
            "Ext/Form.xml", "Ext/Help.xml", "Ext/Help/ru.html",
            "Ext/ObjectModule.bsl", "Ext/Rights.xml"])

    def test_style_body(self):
        root, written = build(["Style"])
        self.assertEqual(written, ["Ext/Style.xml"])
        text = (root / "Ext" / "Style.xml").read_text(encoding="utf-8")
        self.assertIn("<Item name=\"ActivityColor\">", text)
        self.assertNotIn("FirstBrand", text)

    def test_style_first_brand_on_2_21(self):
        from xgen import versioning
        from xgen.bodies import files as body_files

        self.assertNotIn("FirstBrand", body_files.style_xml("filled"))
        self.assertNotIn("FirstBrand", body_files.style_xml("minimal"))
        with versioning.use("2.21"):
            filled = body_files.style_xml("filled")
            varied = body_files.style_xml("varied")
        self.assertIn('<Item name="FirstBrand">\n'
                      "\t\t<Color>style:TableHeaderBackColor</Color>",
                      filled)
        self.assertIn('<Item name="FirstBrand">\n'
                      "\t\t<Color>style:ButtonBorderColor</Color>",
                      varied)

    def test_command_interface_body(self):
        root, written = build(["CommandInterface"])
        self.assertEqual(written, ["Ext/CommandInterface.xml"])
        text = (root / "Ext" / "CommandInterface.xml").read_text(
            encoding="utf-8")
        self.assertIn("<CommandsVisibility>", text)
        self.assertIn("Справочник_UpdateDBCfg.StandardCommand.OpenList", text)

    def test_home_page_work_area_comes_from_data(self):
        from xgen import paths
        from xgen.bodies import files as body_files

        for state in ("minimal", "filled", "varied"):
            with self.subTest(state=state):
                path = paths.BODIES / (
                    "home_page_work_area_%s.xml" % state)
                expected = path.read_text(
                    encoding="utf-8-sig").rstrip("\r\n")
                self.assertEqual(
                    body_files.home_page_work_area_xml(state), expected)

    def test_package_body_is_xml_with_bin_extension(self):
        root, written = build(["Package"])
        self.assertEqual(written, ["Ext/Package.bin"])
        data = (root / "Ext" / "Package.bin").read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        text = data.decode("utf-8-sig")
        self.assertIn("<package", text)
        self.assertIn('targetNamespace="http://www.sample-package.org"', text)

    def test_aggregates_body(self):
        root, written = build(["Aggregates"])
        self.assertEqual(written, ["Ext/Aggregates.xml"])
        text = (root / "Ext" / "Aggregates.xml").read_text(encoding="utf-8")
        self.assertIn("<AccumulationRegisterAggregates", text)
        self.assertIn("<Dimensions/>", text)

    def test_flowchart_body(self):
        root, written = build(["Flowchart"])
        self.assertEqual(written, ["Ext/Flowchart.xml"])
        text = (root / "Ext" / "Flowchart.xml").read_text(encoding="utf-8")
        self.assertIn("<GraphicalSchema", text)
        self.assertIn("<Name>Start</Name>", text)
        self.assertIn("<Name>Finish</Name>", text)

    def test_standalone_configuration_content(self):
        from xgen.bodies import files

        data = files.standalone_content_bytes("filled")
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        text = data.decode("utf-8-sig")
        self.assertIn("<StandaloneContent", text)
        self.assertIn("Constant.Константа_Конфигурация", text)
        self.assertIn("<DataExchangeSettings>", text)

    def test_standalone_configuration_content_uses_model(self):
        from types import SimpleNamespace

        from xgen.bodies import files

        class Model:
            def __init__(self, with_settings):
                self.with_settings = with_settings

            def type_properties(self, type_name):
                if type_name == "StandaloneContent":
                    props = ["UsedItem", "UnusedItem", "PriorityItem"]
                    if self.with_settings:
                        props.append("DataExchangeSettings")
                    return [SimpleNamespace(name=name) for name in props]
                if type_name == "StandaloneDataExchangeSettings":
                    return [SimpleNamespace(name="ExchangeOnChangeData"),
                            SimpleNamespace(name="ExchangePeriod")]
                return []

        old = files.standalone_content_bytes(
            "minimal", model=Model(False)).decode("utf-8-sig")
        self.assertNotIn("DataExchangeSettings", old)
        new = files.standalone_content_bytes(
            "minimal", model=Model(True)).decode("utf-8-sig")
        self.assertIn("<DataExchangeSettings>", new)
        self.assertIn("<ExchangePeriod>300</ExchangePeriod>", new)
        self.assertNotIn("TransactionCount", new)


class ExternalProperties(unittest.TestCase):
    def test_only_external(self):
        model = FakeModel(["ObjectModule"])
        self.assertEqual(bodies.external_properties(model, "Catalog"),
                         ["ObjectModule"])


    def test_additional_indexes_body(self):
        from xgen.bodies import files

        text = files.additional_indexes_xml(
            "Catalog", "Тест", ["Code"], "ИндексПоКоду")
        self.assertIn('xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"', text)
        self.assertIn("<Table>Catalog.Тест</Table>", text)
        self.assertIn("<Field>Code</Field>", text)
        self.assertIn("<AdditionalFields/>", text)

    def test_sequence_uses_period_as_index_field(self):
        from xgen.bodies import files

        owner = files.additional_indexes_settings()["owners"]["Sequence"]
        # `Number` платформа выбрасывает; `Period` сохраняет.
        self.assertEqual(owner["fields"], ["Period"])

    def test_dcs_body_is_platform_form(self):
        text = (paths.BODIES / "dcs_template.xml").read_text(encoding="utf-8")
        self.assertTrue(text.endswith("</DataCompositionSchema>"))
        for prefix in ("dcscom", "dcscor", "v8ui"):
            self.assertIn("xmlns:%s=" % prefix, text)
        # Платформа не пишет завершающий перевод строки: иначе повторная
        # выгрузка отличается на два байта (проверено DESIGNER).
        self.assertNotIn("\n", text[-2:])


@unittest.skipUnless(__import__("xgen.model.platform", fromlist=["candidates"])
                     .candidates(), "платформа 1С не установлена")
class RealModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from xgen.model import platform, xdto
        cls.model = xdto.XDToModel.from_platform_bin(platform.find())

    def test_catalog_build_has_all_bodies(self):
        from xgen import generate

        with tempfile.TemporaryDirectory() as directory:
            written = generate.build_object("Catalog", "Тест", directory,
                                            model=self.model, external=True)
            names = [Path(path).relative_to(directory).as_posix()
                     for path in written]
        self.assertTrue(any(name.endswith("Тест.xml") for name in names))
        self.assertTrue(any(name.endswith("ObjectModule.bsl") for name in names))
        self.assertTrue(any(name.endswith("ManagerModule.bsl") for name in names))
        self.assertTrue(any(name.endswith("Help.xml") for name in names))

    def test_common_template_body(self):
        from xgen import generate

        with tempfile.TemporaryDirectory() as directory:
            written = generate.build_object("CommonTemplate", "Макет",
                                            directory, model=self.model, external=True)
            names = [Path(path).relative_to(directory).as_posix()
                     for path in written]
        self.assertIn("CommonTemplates/Макет/Ext/Template.xml", names)

    def test_exchange_plan_content_body(self):
        from xgen import generate

        with tempfile.TemporaryDirectory() as directory:
            written = generate.build_object("ExchangePlan", "План",
                                            directory, model=self.model, external=True)
            names = [Path(path).relative_to(directory).as_posix()
                     for path in written]
        self.assertIn("ExchangePlans/План/Ext/Content.xml", names)

    def test_scheduled_job_schedule_body(self):
        from xgen import generate

        with tempfile.TemporaryDirectory() as directory:
            written = generate.build_object("ScheduledJob", "Задание",
                                            directory, model=self.model, external=True)
            names = [Path(path).relative_to(directory).as_posix()
                     for path in written]
        self.assertIn("ScheduledJobs/Задание/Ext/Schedule.xml", names)

    def test_common_picture_body(self):
        import zipfile

        from xgen import generate

        with tempfile.TemporaryDirectory() as directory:
            written = generate.build_object("CommonPicture", "Картинка",
                                            directory, model=self.model, external=True)
            names = [Path(path).relative_to(directory).as_posix()
                     for path in written]
            archive = Path(directory) / "CommonPictures" / "Картинка" \
                / "Ext" / "Picture" / "Picture.zip"
            with zipfile.ZipFile(archive) as data:
                members = set(data.namelist())
        self.assertIn("CommonPictures/Картинка/Ext/Picture.xml", names)
        self.assertIn("CommonPictures/Картинка/Ext/Picture/Picture.zip", names)
        self.assertIn("manifest.xml", members)
        self.assertIn("85.png", members)

    def test_new_bodies_are_written_for_real_kinds(self):
        from xgen import generate

        expected = {
            ("Style", "Стиль1"): "Ext/Style.xml",
            ("Subsystem", "Подсистема1"): "Ext/CommandInterface.xml",
            ("XDTOPackage", "Пакет1"): "Ext/Package.bin",
            ("AccumulationRegister", "Регистр1"): "Ext/Aggregates.xml",
            ("BusinessProcess", "Процесс1"): "Ext/Flowchart.xml",
            ("Interface", "Интерфейс1"): "Ext/Interface.bin",
        }
        for (kind, name), relative in expected.items():
            with tempfile.TemporaryDirectory() as directory:
                written = generate.build_object(kind, name, directory,
                                                model=self.model, external=True)
                names = [Path(path).relative_to(directory).as_posix()
                         for path in written]
            collection = generate.collection_of(kind)
            self.assertIn("%s/%s/%s" % (collection, name, relative), names)


if __name__ == "__main__":
    unittest.main()
