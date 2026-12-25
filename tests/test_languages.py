"""Многоязычная генерация: языки ru/en/ro, синонимы, справка, формы."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from xgen import (bodies, children, form_model, generate, languages, values,
                  versioning)
from xgen.bodies import files as body_files
from xgen.bodies import forms as form_bodies
from xgen.commands import combine, gen
from xgen.errors import XgenError
from xgen.model import xdto


class LanguageContext(unittest.TestCase):
    def test_default_is_ru(self):
        self.assertEqual(languages.current(), ("ru",))
        self.assertTrue(languages.is_default())
        self.assertEqual(languages.default_name(), "Русский")

    def test_parse_normalizes_and_deduplicates(self):
        self.assertEqual(languages.parse(None), ("ru",))
        self.assertEqual(languages.parse(""), ("ru",))
        self.assertEqual(languages.parse(" EN , ru, en , RO "),
                         ("en", "ru", "ro"))

    def test_parse_rejects_unknown_language(self):
        with self.assertRaises(XgenError):
            languages.parse("ru,de")

    def test_context_restores_on_exception(self):
        with self.assertRaises(RuntimeError):
            with languages.use("ru,en,ro"):
                self.assertEqual(languages.current(), ("ru", "en", "ro"))
                raise RuntimeError("boom")
        self.assertEqual(languages.current(), ("ru",))


class LocalizedXml(unittest.TestCase):
    def test_values_local_default_unchanged(self):
        expected = ("<v8:item>\n\t<v8:lang>ru</v8:lang>\n"
                    "\t<v8:content>Тест</v8:content>\n</v8:item>")
        self.assertEqual(values.local("Тест")["inner"], expected)

    def test_values_local_multilang(self):
        with languages.use("ru,en,ro"):
            inner = values.local("Тест")["inner"]
            self.assertEqual(inner.count("<v8:item>"), 3)
            for code in ("ru", "en", "ro"):
                self.assertIn("<v8:lang>%s</v8:lang>" % code, inner)
        # Явный lang не разворачивается.
        self.assertEqual(values.local("Тест", lang="en")["inner"].count(
            "<v8:item>"), 1)

    def test_object_and_child_synonyms(self):
        single = generate.render_object("Catalog", "Тест")
        self.assertEqual(single.count("<v8:lang>"), 1)
        self.assertIn("<v8:lang>ru</v8:lang>", single)

        with languages.use("ru,en,ro"):
            multi = generate.render_object("Catalog", "Тест")
            self.assertEqual(multi.count("<v8:item>"), 3)
            for code in ("ru", "en", "ro"):
                self.assertIn("<v8:lang>%s</v8:lang>" % code, multi)
            child = children.child_data("Attribute", "Атр", "Catalog", "Тест")
            self.assertEqual([item["lang"] for item in child["synonym"]],
                             ["ru", "en", "ro"])

    def test_help_files_single_and_multi(self):
        single = body_files.help_files()
        self.assertEqual(sorted(single), ["Ext/Help.xml", "Ext/Help/ru.html"])
        self.assertEqual(single["Ext/Help.xml"].count("<Page>"), 1)

        with languages.use("ru,en,ro"):
            multi = body_files.help_files()
            self.assertEqual(sorted(multi), [
                "Ext/Help.xml",
                "Ext/Help/en.html",
                "Ext/Help/ro.html",
                "Ext/Help/ru.html",
            ])
            xml = multi["Ext/Help.xml"]
            # Платформа сортирует <Page> по алфавиту.
            self.assertIn(
                "\t<Page>en</Page>\n\t<Page>ro</Page>\n\t<Page>ru</Page>", xml)
            self.assertTrue(all("Help - Help." in multi["Ext/Help/%s.html" % c]
                                for c in ("en", "ro", "ru")))

    def test_form_localized_domain_and_elements(self):
        default_dom = form_model.domain({"form": "localized"})
        self.assertEqual(default_dom[1]["xml"].count("<v8:item>"), 1)

        with languages.use("ru,en,ro"):
            multi_dom = form_model.domain({"form": "localized"})
            self.assertEqual(multi_dom[1]["xml"].count("<v8:item>"), 3)
            for code in ("ru", "en", "ro"):
                self.assertIn("<v8:lang>%s</v8:lang>" % code,
                              multi_dom[1]["xml"])

            base = form_bodies.base("Catalog", "Тест", "empty")
            with_cmd = form_bodies.add_command(base, "Команда1", "Команда")
            self.assertEqual(with_cmd.count("<v8:item>"), 3)

            obj_form = form_bodies.base("Catalog", "Тест", "object")
            with_btn = form_bodies.add_element(
                obj_form, "Button", "Кнопка1", title="Нажми")
            self.assertEqual(with_btn.count("<v8:item>"), 3)

            structural = next(
                item for item in form_bodies.settings()["structural_cases"]
                if item["element_kind"] == "FormCommand"
                and item["property"] == "Representation"
                and item["value"] == "TextPicture")
            with_struct = form_bodies.apply_structural_case(
                base, structural, "Catalog", "Тест")
            # Title + ToolTip: по 3 языка на каждый блок.
            self.assertEqual(with_struct.count("<v8:item>"), 6)
            for code in ("ru", "en", "ro"):
                self.assertEqual(
                    with_struct.count("<v8:lang>%s</v8:lang>" % code), 2)


class ConfigurationGeneration(unittest.TestCase):
    def test_build_configuration_default_ru_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = xdto.XDToModel.from_source("8.3.27.2214")
            generate.build_configuration(
                root, [("Catalog", "Cat1")], name="Cfg", model=model)
            cfg = (root / "Configuration.xml").read_text(encoding="utf-8-sig")
            self.assertEqual(cfg.count("<Language>"), 1)
            self.assertIn("<DefaultLanguage>Language.Русский</DefaultLanguage>",
                          cfg)
            self.assertEqual([p.name for p in (root / "Languages").iterdir()],
                             ["Русский.xml"])

    def test_build_configuration_multilang_with_help(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = xdto.XDToModel.from_source("8.3.27.2214")
            with languages.use("ru,en,ro"):
                generate.build_configuration(
                    root, [("Catalog", "Cat1")], name="Cfg", model=model,
                    object_options={("Catalog", "Cat1"): {"external": True}})
            cfg = (root / "Configuration.xml").read_text(encoding="utf-8-sig")
            self.assertIn("<DefaultLanguage>Language.Русский</DefaultLanguage>",
                          cfg)
            for lang_name in ("English", "Română", "Русский"):
                self.assertIn("<Language>%s</Language>" % lang_name, cfg)
            self.assertEqual(
                sorted(p.name for p in (root / "Languages").iterdir()),
                ["English.xml", "Română.xml", "Русский.xml"])
            ro_xml = (root / "Languages" / "Română.xml").read_text(
                encoding="utf-8-sig")
            self.assertIn("<LanguageCode>ro</LanguageCode>", ro_xml)
            self.assertIn("<v8:content>Румынский</v8:content>", ro_xml)
            self.assertIn("<v8:content>Romanian</v8:content>", ro_xml)
            self.assertIn("<v8:content>Română</v8:content>", ro_xml)
            help_dir = root / "Catalogs" / "Cat1" / "Ext" / "Help"
            self.assertEqual(sorted(p.name for p in help_dir.iterdir()),
                             ["en.html", "ro.html", "ru.html"])

    def test_custom_default_language_order(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = xdto.XDToModel.from_source("8.3.27.2214")
            with languages.use("en,ru"):
                generate.build_configuration(
                    root, [("Catalog", "Cat1")], name="Cfg", model=model)
            cfg = (root / "Configuration.xml").read_text(encoding="utf-8-sig")
            self.assertIn("<DefaultLanguage>Language.English</DefaultLanguage>",
                          cfg)
            self.assertEqual(
                sorted(p.name for p in (root / "Languages").iterdir()),
                ["English.xml", "Русский.xml"])

    def test_combine_build_multilang(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = xdto.XDToModel.from_source("8.3.27.2214")
            combine.build(
                root, xml_version="2.20", limit=1, with_forms=False,
                kinds=["Catalog"], model=model, langs="ru,en")
            cfg = (root / "Configuration.xml").read_text(encoding="utf-8-sig")
            self.assertIn("<Language>English</Language>", cfg)
            self.assertIn("<Language>Русский</Language>", cfg)
            self.assertEqual(
                sorted(p.name for p in (root / "Languages").iterdir()),
                ["English.xml", "Русский.xml"])

    def test_cli_rejects_invalid_language(self):
        stderr = io.StringIO()
        args = SimpleNamespace(
            what="object", kind="Catalog", name="Cat1", uuid=None,
            out=None, xml_version="2.20", edge_values=False,
            languages="ru,xx")
        with contextlib.redirect_stderr(stderr):
            code = gen.run(args)
        self.assertEqual(code, 2)
        self.assertIn("неизвестный язык", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
