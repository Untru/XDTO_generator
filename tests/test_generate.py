"""Сборка объекта из шаблона + платформенных дефолтов (без спецификации)."""

import re
import unittest

from xgen import generate
from xgen.model.xdto import Property


class CatalogObject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = generate.render_object("Catalog", "Тест")

    def test_generated_types_from_descriptor(self):
        self.assertEqual(self.text.count("<xr:GeneratedType "), 5)
        for name in ("CatalogObject.Тест", "CatalogRef.Тест",
                     "CatalogSelection.Тест", "CatalogList.Тест",
                     "CatalogManager.Тест"):
            self.assertIn('name="%s"' % name, self.text)

    def test_standard_attributes_from_descriptor(self):
        self.assertEqual(self.text.count("<xr:StandardAttribute "), 9)

    def test_defaults_from_probe(self):
        self.assertIn("<CodeLength>9</CodeLength>", self.text)
        self.assertIn("<HierarchyType>HierarchyFoldersAndItems</HierarchyType>", self.text)
        self.assertIn("<CheckUnique>true</CheckUnique>", self.text)

    def test_empty_lists_are_self_closing(self):
        for element in ("<Owners/>", "<BasedOn/>", "<DataLockFields/>",
                        "<ChildObjects/>", "<StandardAttributes>",
                        "<Characteristics/>"):
            with self.subTest(element=element):
                self.assertIn(element, self.text)

    def test_deterministic(self):
        self.assertEqual(self.text, generate.render_object("Catalog", "Тест"))

    def test_uuid_derived_from_name(self):
        other = generate.render_object("Catalog", "Другой")
        first_uuid = self.text.split('<Catalog uuid="')[1].split('"')[0]
        other_uuid = other.split('<Catalog uuid="')[1].split('"')[0]
        self.assertNotEqual(first_uuid, other_uuid)

    def test_document_renders_without_defaults(self):
        text = generate.render_object("Document", "Документ")
        self.assertIn('<Document uuid="', text)
        self.assertIn("<Name>Документ</Name>", text)
        self.assertEqual(text.count("<xr:GeneratedType "), 5)

    def test_palette_color_default_for_all_xml_versions(self):
        for version in ("2.19", "2.20", "2.21", "2.22"):
            with self.subTest(version=version):
                text = generate.render_object(
                    "PaletteColor", "Тест", xml_version=version)
                self.assertIn("<Color>#000000</Color>", text)
                self.assertRegex(
                    text, r'<MetaDataObject\b[^>]*\bversion="%s"'
                    % re.escape(version))

    def test_object_cli_passes_xml_version(self):
        import contextlib
        import io
        from types import SimpleNamespace

        from xgen.commands import gen

        output = io.StringIO()
        args = SimpleNamespace(
            what="object", kind="PaletteColor", name="Тест", uuid=None,
            out=None, xml_version="2.21", edge_values=False)
        with contextlib.redirect_stdout(output):
            code = gen.run(args)
        text = output.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("<Color>#000000</Color>", text)
        self.assertRegex(
            text, r'<MetaDataObject\b[^>]*\bversion="2\.21"')

    def test_object_cli_out_matches_stdout_with_xml_version(self):
        import contextlib
        import io
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace

        from xgen import textio
        from xgen.commands import gen

        def run(out):
            output = io.StringIO()
            args = SimpleNamespace(
                what="object", kind="PaletteColor", name="Тест", uuid=None,
                out=out, xml_version="2.21", edge_values=False)
            with contextlib.redirect_stdout(output):
                code = gen.run(args)
            self.assertEqual(code, 0)
            return output.getvalue()

        stdout = run(None)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "PaletteColor.xml"
            run(path)
            data = path.read_bytes()
        self.assertIn("xmlns:pal=", stdout)
        self.assertRegex(
            stdout, r'<MetaDataObject\b[^>]*\bversion="2\.21"')
        self.assertEqual(data, textio.encode_xml(stdout, "2.21"))


class FormCompatibility(unittest.TestCase):
    def test_no_model_common_form_follows_xml_version(self):
        old = generate.render_object("CommonForm", "Форма",
                                     xml_version="2.20")
        self.assertNotIn("InterfaceCompatibilityMode", old)
        new = generate.render_object("CommonForm", "Форма",
                                     xml_version="2.21")
        self.assertIn("<UseInInterfaceCompatibilityMode>Any"
                      "</UseInInterfaceCompatibilityMode>", new)
        self.assertNotIn("<UsingInInterfaceCompatibilityMode", new)
        future = generate.render_object("CommonForm", "Форма",
                                        xml_version="2.22")
        self.assertIn("<UseInInterfaceCompatibilityMode>Any"
                      "</UseInInterfaceCompatibilityMode>", future)
        self.assertNotIn("<UsingInInterfaceCompatibilityMode", future)

    def test_no_model_child_form_follows_xml_version(self):
        from xgen import children, versioning

        for version, present, absent in (
                ("2.20", None, "InterfaceCompatibilityMode"),
                ("2.21", "UseInInterfaceCompatibilityMode",
                 "UsingInInterfaceCompatibilityMode"),
                ("2.22", "UseInInterfaceCompatibilityMode",
                 "UsingInInterfaceCompatibilityMode")):
            with versioning.use(version):
                data = children.child_data("Form", "Форма1",
                                           "Document", "Документ")
            text = generate.render_child("Document", "Form", data,
                                         xml_version=version)
            if present:
                self.assertIn("<%s>" % present, text)
            self.assertNotIn("<%s" % absent, text)


class BuildConfiguration(unittest.TestCase):
    class Model:
        def properties(self, kind):
            return []

    def test_tree_has_root_language_and_object(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            written = generate.build_configuration(
                directory, [("Catalog", "Тест")], model=self.Model())
            root = Path(directory)
            names = [Path(path).relative_to(root).as_posix() for path in written]
            self.assertIn("Configuration.xml", names)
            self.assertIn("Languages/Русский.xml", names)
            self.assertIn("Catalogs/Тест.xml", names)
            configuration = (root / "Configuration.xml").read_text(encoding="utf-8")
            self.assertIn("<Language>Русский</Language>", configuration)
            self.assertIn("<Catalog>Тест</Catalog>", configuration)
            self.assertLess(configuration.index("<Language>"),
                            configuration.index("<Catalog>"))

    def test_declarations_follow_schema_order(self):
        text = generate._declarations(
            [("Catalog", "А"), ("Language", "Русский"), ("Document", "Д")], "2.20")
        self.assertLess(text.index("<Language>"), text.index("<Catalog>"))
        self.assertLess(text.index("<Catalog>"), text.index("<Document>"))


class Matrix(unittest.TestCase):
    """Вариант отличается от базы ровно одним свойством."""

    class Model:
        def properties(self, kind):
            return [Property("Hierarchical", "boolean", "d4p1", False, False,
                             None, 1)]

        def enum_values(self, name):
            return []

    def test_variant_differs_in_one_property(self):
        pairs = generate.matrix(self.Model(), "Catalog", "Cov", limit=1)
        # Кроме свойств объекта матрица содержит слои Catalog (Predefined);
        # для проверки «одно свойство» берём базовый и первый вариант свойства.
        pairs = [pair for pair in pairs
                 if not (pair[0].get("property") or "").startswith("Predefined")]
        self.assertEqual(len(pairs), 2)
        variant_name = pairs[1][0]["name"]

        def normalize(text, name):
            text = text.replace(name, "Cov").replace("\ufeff", "")
            return re.sub(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
                          r"[0-9a-f]{4}-[0-9a-f]{12}", "G", text)

        base = normalize(pairs[0][1], "Cov").splitlines()
        variant = normalize(pairs[1][1], variant_name).splitlines()
        marker = '<v8:content>{'
        different = [(left, right) for left, right in zip(base, variant)
                     if left != right and marker not in left]
        self.assertEqual(len(different), 1, different)
        self.assertIn("Hierarchical", different[0][0])
        self.assertIn("<Hierarchical>true</Hierarchical>", different[0][1])

    def test_marker_is_written_to_synonym(self):
        pairs = generate.matrix(self.Model(), "Catalog", "Cov", limit=1)
        base, variant = pairs[0], pairs[1]
        self.assertIn('{"kind":"Catalog","role":"default"}', base[1])
        self.assertIn('"role":"variant"', variant[1])
        self.assertIn('"property":"Hierarchical"', variant[1])

    def test_matrix_is_deterministic(self):
        first = generate.matrix(self.Model(), "Catalog", "Cov", limit=1)
        second = generate.matrix(self.Model(), "Catalog", "Cov", limit=1)
        self.assertEqual([text for _, text in first],
                         [text for _, text in second])

    def test_incomplete_form_model_blocks_bodies_not_metadata(self):
        from xgen import form_model

        Base = self.Model

        class Incomplete(Base):
            form_model = None
            form_model_state = "incomplete"
            form_model_error = "неполная модель: нет вида Table"

        pairs = generate.matrix(Incomplete(), "Role", "Cov", limit=1)
        self.assertTrue(pairs)
        with self.assertRaises(form_model.FormModelError):
            generate.matrix(Incomplete(), "Catalog", "Cov", limit=1,
                            bodies=True)


class Declarations(unittest.TestCase):
    def test_duplicates_are_removed(self):
        text = generate._declarations(
            [("Language", "Русский"), ("Catalog", "A"), ("Catalog", "A")],
            "2.20")
        self.assertEqual(text.count("<Catalog>A</Catalog>"), 1)
        self.assertEqual(text.count("<Language>Русский</Language>"), 1)

    def test_unknown_kind_is_error(self):
        with self.assertRaises(generate.GenerateError):
            generate._declarations([("NoSuchKind", "X")], "2.20")


class Errors(unittest.TestCase):
    def test_unknown_kind(self):
        with self.assertRaises(generate.GenerateError):
            generate.render_object("NoSuchKind", "X")


if __name__ == "__main__":
    unittest.main()
