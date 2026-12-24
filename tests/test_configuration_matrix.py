"""Корень конфигурации: отдельная конфигурация на каждое свойство."""

import tempfile
import unittest
from pathlib import Path

from xgen.cases import configuration
from xgen.model import platform, xdto


@unittest.skipUnless(platform.candidates(), "платформа 1С не установлена")
class ConfigurationMatrix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = xdto.XDToModel.from_platform_bin(platform.find())

    def test_root_enum_has_newer_compatibility(self):
        from xgen import values
        from xgen.cases import variants

        prop = next(item for item in self.model.properties("Configuration")
                    if item.name == "CompatibilityMode")
        ctx = variants.context("Configuration", "Конфигурация",
                               variants.load_rules())
        domain = [values.describe(value)
                  for value in values.domains(self.model, prop, ctx)]
        self.assertIn("Version8_3_27", domain)
        self.assertIn("Version8_1", domain)

    def test_expected_and_root_field_metadata(self):
        specs = configuration.specs(self.model, limit=1)
        self.assertFalse([item for item in specs
                          if item["property"] ==
                          "RequiredMobileApplicationPermissions"])
        content = next(item for item in specs
                       if item["property"] == "Content")
        self.assertEqual(content["expected"], "stored_external")
        self.assertEqual(content["root_field"], 27)

    def test_content_body_is_external(self):
        specs = configuration.specs(self.model, limit=4)
        content = next(item for item in specs
                       if item["property"] == "Content"
                       and item["described"] == "filled")
        self.assertEqual(content["expected"], "stored_external")
        self.assertIn("Ext/StandaloneConfigurationContent.bin",
                      content["root_files"])
        with tempfile.TemporaryDirectory() as directory:
            configuration.build_matrix(directory, self.model, limit=4)
            body = (Path(directory) / content["name"] / "Ext"
                    / "StandaloneConfigurationContent.bin")
            self.assertTrue(body.is_file())
            self.assertIn("StandaloneContent",
                          body.read_text(encoding="utf-8-sig"))

    def test_base_and_new_properties_are_present(self):
        specs = configuration.specs(self.model, limit=3)
        properties = {item["property"] for item in specs}
        self.assertIn(None, properties)
        self.assertIn("ConfigurationExtensionPurpose", properties)
        self.assertIn("KeepMappingToExtendedConfigurationObjectsByIDs",
                      properties)
        self.assertIn("SynchronousExtensionAndAddInCallUseMode", properties)
        self.assertIn("DefaultConstantForm", properties)
        self.assertIn("Logo", properties)
        self.assertIn("HomePageWorkArea", properties)
        self.assertIn("ParentConfigurations", properties)
        self.assertEqual(len(properties) - 1, 73)
        self.assertEqual(
            sum(1 for item in specs
                if item["property"] == "MobileApplicationURLs"), 3)
        self.assertEqual(
            sum(1 for item in specs
                if item["property"] == "AllowedIncomingShareRequestTypes"), 3)
        self.assertEqual(
            sum(1 for item in specs
                if item["property"] == "UsedMobileApplicationFunctionalities"),
            3)
        self.assertFalse(
            [item for item in specs
             if item["property"] == "RequiredMobileApplicationPermissions"])
        self.assertEqual(
            sum(1 for item in specs if item["property"] == "Content"), 3)
        self.assertEqual(
            sum(1 for item in specs if item["property"] == "DefaultRoles"), 3)
        self.assertEqual(
            sum(1 for item in specs
                if item["property"] == "DefaultReportForm"), 3)
        self.assertEqual(
            sum(1 for item in specs
                if item["property"] == "CommonSettingsStorage"), 2)

    def test_each_case_is_a_complete_minimal_configuration(self):
        specs = configuration.specs(self.model, limit=1)
        with tempfile.TemporaryDirectory() as directory:
            document = configuration.build_matrix(directory, self.model,
                                                   limit=1)
            root = Path(directory)
            self.assertTrue((root / "_manifest.json").is_file())
            for item in specs:
                case = root / item["name"]
                self.assertTrue((case / "Configuration.xml").is_file())
                self.assertTrue((case / "Languages" / "Русский.xml").is_file())
            self.assertEqual(document["objects"], len(specs))
            new = next(item for item in specs
                       if item["property"] == "ConfigurationExtensionPurpose")
            text = (root / new["name"] / "Configuration.xml").read_text(
                encoding="utf-8-sig")
            self.assertNotIn("<ConfigurationExtensionPurpose>", text)

    def test_functionality_variants_are_distinct_and_names_unique(self):
        specs = configuration.specs(self.model, limit=None)
        names = [item["name"] for item in specs]
        self.assertEqual(len(names), len(set(names)))
        cases = [item for item in specs
                 if item["property"] == "UsedMobileApplicationFunctionalities"]
        self.assertEqual(len(cases), 3)
        markups = [item["overrides"][0]["value"]["inner"]
                   for item in cases]
        self.assertEqual(len(markups), len(set(markups)))

    def test_reference_helpers_are_written(self):
        specs = configuration.specs(self.model, limit=3)
        with tempfile.TemporaryDirectory() as directory:
            configuration.build_matrix(directory, self.model, limit=3)
            root = Path(directory)
            checks = {
                "Content": "CommonForms",
                "DefaultReportForm": "CommonForms",
                "DefaultRoles": "Roles",
                "CommonSettingsStorage": "SettingsStorages",
                "DefaultStyle": "Styles",
                "DefaultInterface": "Interfaces",
                "AdditionalFullTextSearchDictionaries": "Constants",
                "DefaultReportAppearanceTemplate": "CommonTemplates",
            }
            for prop, collection in checks.items():
                case = next(item for item in specs
                            if item["property"] == prop
                            and item["described"] != "empty")
                objects = list((root / case["name"] / collection).glob("*.xml"))
                self.assertTrue(objects, "%s: нет %s" % (prop, collection))

    def test_root_body_files_are_written(self):
        specs = configuration.specs(
            self.model, limit=4, bodies=True, body="Logo")
        self.assertTrue(all(item["property"] in (None, "Logo")
                            for item in specs))
        case = next(item for item in specs
                    if item.get("body", {}).get("state") == "filled")
        with tempfile.TemporaryDirectory() as directory:
            configuration.build_matrix(
                directory, self.model, limit=4, bodies=True, body="Logo")
            root = Path(directory) / case["name"]
            self.assertTrue((root / "Ext" / "Logo.xml").is_file())
            self.assertTrue((root / "Ext" / "Logo" / "Picture.png").is_file())

    def test_unknown_root_body_is_error(self):
        from xgen.pair import configuration as pair_configuration

        with self.assertRaises(configuration.ConfigurationCaseError):
            configuration.specs(
                self.model, limit=1, bodies=True, body="NoSuchBody")
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(configuration.ConfigurationCaseError):
                pair_configuration.build(
                    directory, self.model, bodies=True,
                    properties=["NoSuchBody"])

    def test_pair_root_body_files_differ(self):
        from xgen.pair import configuration as pair_configuration

        with tempfile.TemporaryDirectory() as directory:
            document = pair_configuration.build(
                directory, self.model, limit=1, properties=["Logo"],
                bodies=True)
            self.assertTrue(document["cases"])
            for item in document["cases"]:
                self.assertEqual(item["property"], "Body.Logo")
                self.assertTrue(item["files"])
                for relative in item["files"]:
                    left = Path(directory) / item["left"] / relative
                    right = Path(directory) / item["right"] / relative
                    left_bytes = (left.read_bytes()
                                  if left.is_file() else None)
                    right_bytes = (right.read_bytes()
                                   if right.is_file() else None)
                    self.assertNotEqual(left_bytes, right_bytes)
            pairs = Path(directory) / "pairs.json"
            before = pairs.read_bytes()
            with self.assertRaises(configuration.ConfigurationCaseError):
                pair_configuration.build(
                    directory, self.model, limit=1,
                    properties=["NoSuchBody"])
            self.assertEqual(pairs.read_bytes(), before)
            self.assertTrue(
                (Path(directory) / document["cases"][0]["left"]).is_dir())

    def test_pair_all_root_bodies_and_interface(self):
        from xgen.pair import configuration as pair_configuration
        from xgen.pair import matrix as pair_matrix

        expected = {
            "ParentConfigurations", "MobileClientSignature",
            "MobileClientSign", "HomePageWorkArea",
            "StartPageWorkingArea", "MainSectionCommandInterface",
            "MainSectionPicture", "ClientApplicationInterface",
            "Logo", "Splash",
        }
        aliases = {
            "MobileClientSign": "Ext/MobileClientSignature.bin",
            "StartPageWorkingArea": "Ext/HomePageWorkArea.xml",
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = pair_configuration.build(
                root / "configuration", self.model, limit=1, bodies=True)
            property_names = {item["property"] for item in config["cases"]}
            self.assertTrue({f"Body.{name}" for name in expected}
                            <= property_names)
            for name, canonical in aliases.items():
                cases = [item for item in config["cases"]
                         if item["property"] == f"Body.{name}"]
                self.assertTrue(cases)
                for item in cases:
                    self.assertIn(canonical, item["files"])
            interface = pair_matrix.build(
                self.model, "Interface", root / "interface",
                limit=2, xml_version="2.20", bodies=True)
            body_cases = [item for item in interface["cases"]
                          if item.get("property") == "Body.Interface"]
            self.assertTrue(body_cases)
            for item in body_cases:
                self.assertTrue(item["file"].endswith("Ext/Interface.bin"))
                self.assertTrue(item["files"])
                self.assertNotIn("Interface.xml", item["file"])

    def test_pair_configuration_excludes_unsupported_root_body(self):
        from xgen.pair import configuration as pair_configuration

        with tempfile.TemporaryDirectory() as directory:
            document = pair_configuration.build(
                Path(directory) / "configuration", self.model,
                limit=2, bodies=True)
        properties = {item["property"] for item in document["cases"]}
        self.assertNotIn("Body.ApplicationModule", properties)
        self.assertTrue(all("error" not in item
                            for item in document["cases"]))
        self.assertEqual(document["objects"], len(document["cases"]))
        skipped = [item for item in document["excluded"]
                   if item.get("property") == "Body.ApplicationModule"]
        self.assertEqual(len(skipped), 1)
        self.assertIn("ApplicationModule", skipped[0]["reason"])
        self.assertTrue(any(item.get("error") == "пустая дельта"
                            for item in document["excluded"]))

    def test_absent_root_bodies_are_equal(self):
        import json
        from unittest import mock

        from xgen.verify import config_matrix

        specs = configuration.specs(
            self.model, limit=1, bodies=True)
        body_specs = [item for item in specs if item.get("body")]
        self.assertTrue(body_specs)
        self.assertTrue(all(item["expected"] == "absent"
                            for item in body_specs))
        base = specs[0]
        case = next(item for item in body_specs
                    if item["property"] == "Logo")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = {"cases": [
                {"name": base["name"], "property": None},
                {"name": case["name"], "property": case["property"],
                 "value": case["described"],
                 "expected": case["expected"]},
            ]}
            (root / "_manifest.json").write_text(
                json.dumps(manifest), encoding="utf-8")
            empty = {"configuration": {"properties": []}}
            changed = {"configuration": {"properties": [
                {"name": "Logo", "state": "changed"}]}}
            with mock.patch.object(config_matrix.pair, "compare_sides"), \
                    mock.patch.object(
                        config_matrix.compare_report, "read_report",
                        side_effect=[empty, changed]):
                first = config_matrix.verify_matrix(
                    Path("ib"), Path("designer"), root, root / "work")
                second = config_matrix.verify_matrix(
                    Path("ib"), Path("designer"), root, root / "work")
        self.assertEqual(first["cases"][0]["status"], "equal")
        self.assertEqual((first["equal"], first["ignored"]), (1, 0))
        self.assertEqual(second["cases"][0]["status"], "changed")

    def test_cli_forwards_configuration_body_flags(self):
        import contextlib
        import io
        from types import SimpleNamespace
        from unittest import mock

        from xgen.cases import configuration as configuration_cases
        from xgen.commands import gen
        from xgen.pair import configuration as pair_configuration

        def args(what, **options):
            data = {
                "what": what, "kind": "Configuration", "name": None,
                "dst": Path("unused"), "version": "8.3.27.2170",
                "xml_version": "2.20", "limit": 1, "compatibility": None,
                "bodies": False, "body": None, "property": None,
                "left": None, "right": None, "ram": False,
                "verify": False, "edge_values": False, "out": None,
            }
            data.update(options)
            return SimpleNamespace(**data)

        output = io.StringIO()
        with mock.patch.object(gen, "_model", return_value=self.model), \
                mock.patch.object(
                    configuration_cases, "build_matrix",
                    return_value={"objects": 1}) as matrix_build:
            with contextlib.redirect_stdout(output):
                code = gen.run(args(
                    "matrix", bodies=True, body="Logo"))
        self.assertEqual(code, 0)
        self.assertTrue(matrix_build.call_args.kwargs["bodies"])
        self.assertEqual(matrix_build.call_args.kwargs["body"], "Logo")

        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(gen, "_model", return_value=self.model), \
                    mock.patch.object(
                        pair_configuration, "build",
                        return_value={"objects": 1}) as pair_build:
                with contextlib.redirect_stdout(output):
                    code = gen.run(args(
                        "pair", dst=Path(directory) / "pair",
                        bodies=True, body="Logo"))
        self.assertEqual(code, 0)
        self.assertEqual(pair_build.call_args.kwargs["properties"], ["Logo"])
        self.assertTrue(pair_build.call_args.kwargs["bodies"])

    def test_cli_unknown_configuration_body_fails(self):
        import contextlib
        import io
        from types import SimpleNamespace
        from unittest import mock

        from xgen.commands import gen

        for what, body in (("matrix", "NoSuchBody"),
                           ("pair", "NoSuchBody"),
                           ("matrix", "ObjectModule"),
                           ("pair", "ObjectModule")):
            output = io.StringIO()
            with tempfile.TemporaryDirectory() as directory:
                args = SimpleNamespace(
                    what=what, kind="Configuration", name=None,
                    dst=Path(directory) / "pair", version="8.3.27.2170",
                    xml_version="2.20", limit=1, compatibility=None,
                    bodies=False, body=body, property=None,
                    left=None, right=None, ram=False, verify=False,
                    edge_values=False, out=None)
                with mock.patch.object(gen, "_model",
                                       return_value=self.model):
                    with contextlib.redirect_stdout(output), \
                            contextlib.redirect_stderr(output):
                        code = gen.run(args)
            self.assertEqual(code, 2, (what, body))
            self.assertIn(body, output.getvalue())

    def test_cli_all_pair_builds_default_configuration_for_unsupported_body(self):
        import contextlib
        import io
        from types import SimpleNamespace
        from unittest import mock

        from xgen.commands import gen
        from xgen.pair import configuration as pair_configuration
        from xgen.pair import matrix as pair_matrix

        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            stale = target / "Configuration"
            stale.mkdir()
            (stale / "old.txt").write_text("old", encoding="utf-8")
            args = SimpleNamespace(
                what="pair", kind="all", name=None, dst=target,
                version="8.3.27.2170", xml_version="2.20", limit=1,
                compatibility=None, bodies=False, body="ObjectModule",
                property=None, left=None, right=None, ram=False,
                verify=False, edge_values=False, out=None)
            document = {"objects": 1, "excluded": [],
                        "cases": [], "schema_version": 1}
            with mock.patch.object(gen, "_model", return_value=self.model), \
                    mock.patch.object(
                        pair_matrix, "build", return_value=document) as build, \
                    mock.patch.object(
                        pair_configuration, "build",
                        return_value={"objects": 1, "excluded": [],
                                      "cases": []}) as config_build, \
                    contextlib.redirect_stdout(io.StringIO()):
                code = gen.run(args)
            self.assertEqual(code, 0)
            self.assertEqual(build.call_args.kwargs["body_property"],
                             "ObjectModule")
            config_build.assert_called_once()
            self.assertIsNone(config_build.call_args.kwargs["properties"])
            self.assertTrue(stale.exists())

    def test_cli_all_pair_unsupported_body_gets_standard_root_pairs(self):
        import contextlib
        import io
        import json
        from types import SimpleNamespace
        from unittest import mock

        from xgen.commands import gen
        from xgen.pair import matrix as pair_matrix

        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            args = SimpleNamespace(
                what="pair", kind="all", name=None, dst=target,
                version="8.3.27.2170", xml_version="2.20", limit=None,
                compatibility=None, bodies=False, body="ObjectModule",
                property=None, left=None, right=None, ram=False,
                verify=False, edge_values=False, out=None)
            document = {"objects": 1, "excluded": [],
                        "cases": [], "schema_version": 1}
            with mock.patch.object(gen, "_model", return_value=self.model), \
                    mock.patch.object(
                        pair_matrix, "build", return_value=document), \
                    contextlib.redirect_stdout(io.StringIO()):
                code = gen.run(args)
            self.assertEqual(code, 0)
            index = json.loads(
                (target / "pairs.json").read_text(encoding="utf-8"))
            self.assertEqual(index["configuration"]["path"], "Configuration")
            root = json.loads(
                (target / "Configuration" / "pairs.json").read_text(
                    encoding="utf-8"))
            self.assertEqual(root["case"], "configuration/pair")
            valid = [item for item in root["cases"]
                     if "error" not in item]
            self.assertTrue(valid)
            properties = {item["property"] for item in root["cases"]}
            self.assertIn("AllowedIncomingShareRequestTypes", properties)
            self.assertTrue(any(
                (target / "Configuration" / item["left"]).is_dir()
                for item in valid))

    def test_cli_all_pair_attach_failure_keeps_configuration(self):
        import contextlib
        import io
        from types import SimpleNamespace
        from unittest import mock

        from xgen.commands import gen
        from xgen.pair import configuration as pair_configuration
        from xgen.pair import matrix as pair_matrix

        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            stale = target / "Configuration"
            stale.mkdir()
            marker = stale / "old.txt"
            marker.write_text("old", encoding="utf-8")
            args = SimpleNamespace(
                what="pair", kind="all", name=None, dst=target,
                version="8.3.27.2170", xml_version="2.20", limit=1,
                compatibility=None, bodies=False, body="ObjectModule",
                property=None, left=None, right=None, ram=False,
                verify=False, edge_values=False, out=None)
            document = {"objects": 1, "excluded": [],
                        "cases": [], "schema_version": 1}
            with mock.patch.object(gen, "_model", return_value=self.model), \
                    mock.patch.object(
                        pair_matrix, "build", return_value=document), \
                    mock.patch.object(
                        pair_configuration, "build",
                        side_effect=RuntimeError("сборка упала")), \
                    contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                code = gen.run(args)
            self.assertEqual(code, 2)
            self.assertEqual(marker.read_text(encoding="utf-8"), "old")

    def test_minimal_root_body_files_are_checked_in_verify_matrix(self):
        import json
        import shutil
        from unittest import mock

        from xgen.verify import config_matrix

        base = configuration.specs(self.model, limit=1)[0]
        cases = []
        for prop in ("ParentConfigurations", "MobileClientSignature"):
            specs = configuration.specs(
                self.model, limit=2, bodies=True, body=prop)
            cases.append(next(item for item in specs
                              if item.get("body", {}).get("state")
                              == "minimal"))
        content = next(
            item for item in configuration.specs(self.model, limit=4)
            if item["property"] == "Content"
            and item["described"] == "filled")
        cases.append(content)

        def compare_sides(ibcmd, designer, left, right, case_work, **kwargs):
            platform = Path(case_work) / "right_platform"
            platform.mkdir(parents=True, exist_ok=True)
            shutil.copytree(right, platform, dirs_exist_ok=True)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = {"cases": [{
                "name": base["name"], "property": None}]}
            for case in cases:
                root_files = sorted(case["root_files"])
                manifest["cases"].append({
                    "name": case["name"],
                    "property": case["property"],
                    "value": case["described"],
                    "expected": case["expected"],
                    "root_field": case["root_field"],
                    "root_files": root_files,
                })
                for relative in root_files:
                    target = root / case["name"] / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(b"body")
            (root / "_manifest.json").write_text(
                json.dumps(manifest), encoding="utf-8")
            empty = {"configuration": {"properties": []}}
            with mock.patch.object(config_matrix.pair, "compare_sides",
                                   side_effect=compare_sides), \
                    mock.patch.object(
                        config_matrix.compare_report, "read_report",
                        return_value=empty):
                result = config_matrix.verify_matrix(
                    Path("ib"), Path("designer"), root, root / "work")
                self.assertEqual(
                    [item["status"] for item in result["cases"]],
                    ["stored_external"] * 3)
                self.assertEqual(result["stored_external"], 3)
                self.assertEqual(result["ignored"], 0)
                missing = root / cases[1]["name"] / next(
                    iter(cases[1]["root_files"]))
                missing.unlink()
                result = config_matrix.verify_matrix(
                    Path("ib"), Path("designer"), root, root / "work")
                self.assertEqual(result["ignored"], 1)
                self.assertEqual(result["stored_external"], 2)

    def test_lost_or_unexported_root_body_is_not_stored_external(self):
        import json
        from unittest import mock

        from xgen.verify import config_matrix

        base = configuration.specs(self.model, limit=1)[0]
        specs = configuration.specs(
            self.model, limit=2, bodies=True, body="ParentConfigurations")
        case = next(item for item in specs
                    if item.get("body", {}).get("state") == "minimal")
        root_files = sorted(case["root_files"])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = {"cases": [
                {"name": base["name"], "property": None},
                {"name": case["name"], "property": case["property"],
                 "value": case["described"], "expected": case["expected"],
                 "root_field": case["root_field"], "root_files": root_files},
            ]}
            (root / "_manifest.json").write_text(
                json.dumps(manifest), encoding="utf-8")
            for relative in root_files:
                target = root / case["name"] / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b"body")
            empty = {"configuration": {"properties": []}}

            def lost_export(ibcmd, designer, left, right, case_work, **kwargs):
                (Path(case_work) / "right_platform").mkdir(
                    parents=True, exist_ok=True)

            with mock.patch.object(config_matrix.pair, "compare_sides",
                                   side_effect=lost_export), \
                    mock.patch.object(
                        config_matrix.compare_report, "read_report",
                        return_value=empty):
                result = config_matrix.verify_matrix(
                    Path("ib"), Path("designer"), root, root / "work")
            self.assertEqual(result["cases"][0]["status"], "ignored")
            self.assertEqual(result["stored_external"], 0)

            def missing_export(ibcmd, designer, left, right, case_work,
                               **kwargs):
                return None

            with mock.patch.object(config_matrix.pair, "compare_sides",
                                   side_effect=missing_export), \
                    mock.patch.object(
                        config_matrix.compare_report, "read_report",
                        return_value=empty):
                result = config_matrix.verify_matrix(
                    Path("ib"), Path("designer"), root,
                    root / "work-no-export")
            self.assertEqual(result["cases"][0]["status"], "error")
            self.assertEqual(result["stored_external"], 0)
            self.assertEqual(result["errors"], 1)

    def test_configuration_pair_replacement_failure_keeps_previous(self):
        import shutil
        from unittest import mock

        from xgen.pair import configuration as pair_configuration

        def snapshot(root):
            return {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in sorted(root.rglob("*")) if path.is_file()
            }

        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "Configuration"
            pair_configuration.build(
                target, self.model, limit=1, properties=["Logo"])
            before = snapshot(target)
            with mock.patch.object(
                    pair_configuration, "_build_document",
                    side_effect=RuntimeError("сборка упала")):
                with self.assertRaises(RuntimeError):
                    pair_configuration.build(
                        target, self.model, limit=1, properties=["Logo"])
            self.assertEqual(snapshot(target), before)
            def fail_rename(current, new):
                raise OSError("замена не удалась")

            with mock.patch.object(Path, "rename", new=fail_rename):
                with self.assertRaises(OSError):
                    pair_configuration.build(
                        target, self.model, limit=1, properties=["Logo"])
            self.assertEqual(snapshot(target), before)
            leftovers = [
                path.name for path in Path(directory).iterdir()
                if path.name.startswith("Configuration.")]
            self.assertEqual(leftovers, [])
            shutil.rmtree(target)

    def test_cli_configuration_pair_verify_runs_root_verifier(self):
        import contextlib
        import io
        from types import SimpleNamespace
        from unittest import mock

        from xgen.commands import gen
        from xgen.pair import configuration as pair_configuration

        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "pair"
            args = SimpleNamespace(
                what="pair", kind="Configuration", name=None,
                dst=target, version="8.3.27.2170",
                xml_version="2.20", limit=1, compatibility=None,
                bodies=False, body="Logo", property=None,
                left=None, right=None, ram=False, verify=True,
                edge_values=False, out=None)
            with mock.patch.object(gen, "_model", return_value=self.model), \
                    mock.patch.object(
                        pair_configuration, "build",
                        return_value={"objects": 1}) as build, \
                    mock.patch.object(
                        gen.verify_set, "run_configuration_pairs",
                        return_value=0) as verify, \
                    contextlib.redirect_stdout(io.StringIO()):
                code = gen.run(args)
        self.assertEqual(code, 0)
        self.assertEqual(build.call_args.args[0], target)
        verify.assert_called_once_with(args, target)

    def test_cli_all_pair_verify_passes_configuration_dir(self):
        import contextlib
        import io
        from types import SimpleNamespace
        from unittest import mock

        from xgen.commands import gen
        from xgen.pair import matrix as pair_matrix

        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            args = SimpleNamespace(
                what="pair", kind="all", name=None, dst=target,
                version="8.3.27.2170", xml_version="2.20", limit=1,
                compatibility=None, bodies=False, body=None, property=None,
                left=None, right=None, ram=False, verify=True,
                edge_values=False, out=None)
            document = {"objects": 1, "excluded": [],
                        "cases": [], "schema_version": 1}
            with mock.patch.object(gen, "_model", return_value=self.model), \
                    mock.patch.object(
                        pair_matrix, "build",
                        return_value=document), \
                    mock.patch.object(
                        gen, "_attach_configuration_pair",
                        return_value=0), \
                    mock.patch.object(
                        gen.verify_set, "run", return_value=0) as verify, \
                    contextlib.redirect_stdout(io.StringIO()):
                code = gen.run(args)
            self.assertEqual(code, 0)
            self.assertEqual(
                verify.call_args.kwargs["configuration_dir"],
                target / "Configuration")


if __name__ == "__main__":
    unittest.main()
