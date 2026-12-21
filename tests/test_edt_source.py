"""Альтернативный источник XDTO: чтение ``*.xdto`` из JAR-плагинов EDT."""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from xgen import cli
from xgen.model import edt, versions, xdto

MODEL = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<model xmlns="http://v8.1c.ru/8.1/xdto">\n'
    '  <package targetNamespace="http://v8.1c.ru/8.3/MDClasses">\n'
    '    <objectType name="CatalogProperties">\n'
    '      <property name="Name" type="xs:string"/>\n'
    '      <property name="Hierarchical" type="xs:boolean"/>\n'
    '    </objectType>\n'
    '    <objectType name="ConfigurationChildObjects">\n'
    '      <property name="Catalog"/>\n'
    '    </objectType>\n'
    '  </package>\n'
    '  <package targetNamespace="http://v8.1c.ru/8.3/xcf/enums">\n'
    '    <valueType name="ChoiceMode">\n'
    '      <enumeration>QuickChoice</enumeration>\n'
    '    </valueType>\n'
    '  </package>\n'
    '</model>\n'
).encode("utf-8")

EMPTY = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<model xmlns="http://v8.1c.ru/8.1/xdto"/>\n'
).encode("utf-8")

FILES = ("backend.xdto", "xdto.xdto", "enums.xdto", "mngcore.xdto")


def make_edt(root: Path, family: str = "8.3.27",
             files: dict | None = None) -> Path:
    """Синтетическая поставка EDT: ``data/plugins`` с одним JAR платформы."""
    plugins = root / "data" / "plugins"
    plugins.mkdir(parents=True, exist_ok=True)
    payloads = {name: (MODEL if name == "backend.xdto" else EMPTY)
                for name in FILES}
    payloads.update(files or {})
    jar = plugins / ("com._1c.g5.v8.dt.platform_v%s_1.0.0.jar" % family)
    with zipfile.ZipFile(jar, "w") as archive:
        for name, data in payloads.items():
            archive.writestr("resources/v%s/xdto/%s" % (family, name), data)
    return root


class Family(unittest.TestCase):
    def test_platform_version_maps_to_family(self):
        self.assertEqual(edt.family("8.3.27.2170"), "8.3.27")
        self.assertEqual(edt.family("8.5.1"), "8.5.1")

    def test_bad_version_is_error(self):
        with self.assertRaises(edt.EdtError):
            edt.family("8.5")


class LoadEdt(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        make_edt(self.root)

    def test_documents_are_read_from_jar(self):
        documents = edt.documents(self.root, "8.3.27.2170")
        self.assertEqual([name.rsplit("/", 1)[-1] for name, _ in documents],
                         list(FILES))
        self.assertIn(b"<model", documents[0][1])

    def test_model_is_loaded_from_edt(self):
        model = xdto.XDToModel.from_edt(self.root, "8.3.27.2170")
        self.assertEqual(sorted(model.kinds), ["Catalog"])
        self.assertEqual([prop.name for prop in model.properties("Catalog")],
                         ["Name", "Hierarchical"])
        self.assertEqual(model.child_object_order("Configuration"), ["Catalog"])
        self.assertEqual(model.enum_values("ChoiceMode"), ["QuickChoice"])
        self.assertEqual(len(model.sources), 4)
        self.assertTrue(all("!resources/v8.3.27/xdto/" in source
                            for source in model.sources))

    def test_plugins_directory_is_accepted(self):
        plugins = self.root / "data" / "plugins"
        model = xdto.XDToModel.from_edt(plugins, "8.3.27")
        self.assertIn("Catalog", model.kinds)

    def test_missing_family_is_error(self):
        with self.assertRaises(xdto.ModelError) as caught:
            xdto.XDToModel.from_edt(self.root, "8.5.4.2072")
        self.assertIn("нет EDT-бандла", str(caught.exception))
        self.assertIn("8.3.27", str(caught.exception))

    def test_missing_file_is_error(self):
        broken = self.root / "broken"
        make_edt(broken, files={"mngcore.xdto": b""})
        jar = next((broken / "data" / "plugins").glob("*.jar"))
        # Пересобираем JAR без одного файла.
        with zipfile.ZipFile(jar, "w") as archive:
            for name in FILES:
                if name != "mngcore.xdto":
                    archive.writestr(
                        "resources/v8.3.27/xdto/" + name,
                        MODEL if name == "backend.xdto" else EMPTY)
        with self.assertRaises(xdto.ModelError) as caught:
            xdto.XDToModel.from_edt(broken, "8.3.27")
        self.assertIn("mngcore.xdto", str(caught.exception))

    def test_missing_directory_is_error(self):
        with mock.patch.dict(os.environ, {}, clear=False) as env:
            env.pop(edt.ENV_DIR, None)
            with self.assertRaises(xdto.ModelError) as caught:
                xdto.XDToModel.from_edt(None, "8.3.27")
        self.assertIn(edt.ENV_DIR, str(caught.exception))

    def test_environment_sets_edt_directory(self):
        with mock.patch.dict(os.environ, {edt.ENV_DIR: str(self.root)}):
            model = xdto.XDToModel.from_edt(None, "8.3.27.2170")
        self.assertIn("Catalog", model.kinds)

    def test_from_source_selects_edt(self):
        model = xdto.XDToModel.from_source(
            "8.3.27.2170", source="edt", edt_dir=self.root)
        self.assertIn("Catalog", model.kinds)

    def test_unknown_source_is_error(self):
        with self.assertRaises(xdto.ModelError):
            xdto.XDToModel.from_source("8.3.27", source="edt-other",
                                       edt_dir=self.root)


class Profiles(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        make_edt(self.root)

    def test_profile_uses_edt(self):
        document = versions.profile(
            "8.3.27.2170", source="edt", edt_dir=self.root)
        self.assertEqual(document["platform"], "8.3.27.2170")
        self.assertEqual(document["xml"], "2.20")
        self.assertEqual(document["kinds"], 1)
        self.assertEqual(document["child_order"], ["Catalog"])

    def test_installed_lists_edt_families(self):
        items = versions.installed(source="edt", edt_dir=self.root)
        self.assertEqual(items[0]["platform"], "8.3.27")
        self.assertEqual(items[0]["xml"], "2.20")
        self.assertNotIn("error", items[0])

    def test_installed_reports_missing_edt_directory(self):
        with mock.patch.dict(os.environ, {}, clear=False) as env:
            env.pop(edt.ENV_DIR, None)
            items = versions.installed(source="edt", edt_dir=None)
        self.assertIn("error", items[0])


class CliEdt(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        make_edt(self.root)

    def run_cli(self, *argv):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), \
                contextlib.redirect_stderr(output):
            code = cli.main(list(argv))
        return code, output.getvalue()

    def test_model_uses_edt(self):
        code, text = self.run_cli(
            "model", "--xdto-source", "edt", "--edt-dir", str(self.root),
            "--version", "8.3.27.2170")
        self.assertEqual(code, 0)
        self.assertIn("EDT 8.3.27.2170", text)
        self.assertIn("видов: 1", text)
        self.assertIn("перечислений: 1", text)

    def test_model_reports_missing_edt_bundle(self):
        code, text = self.run_cli(
            "model", "--xdto-source", "edt", "--edt-dir", str(self.root),
            "--version", "8.5.4.2072")
        self.assertEqual(code, 2)
        self.assertIn("нет EDT-бандла", text)

    def test_versions_uses_edt(self):
        code, text = self.run_cli(
            "versions", "--xdto-source", "edt", "--edt-dir", str(self.root),
            "--version", "8.3.27.2170")
        self.assertEqual(code, 0)
        self.assertIn("8.3.27.2170 -> 2.20", text)
        self.assertIn("видов 1", text)

    def test_versions_lists_edt_families(self):
        code, text = self.run_cli(
            "versions", "--xdto-source", "edt", "--edt-dir", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("8.3.27 -> 2.20", text)


if __name__ == "__main__":
    unittest.main()
