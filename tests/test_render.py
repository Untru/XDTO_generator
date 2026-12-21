"""Тесты рендерера (без платформы)."""

import tempfile
import unittest
from pathlib import Path

from xgen.render import TemplateError, TemplateSet, det_uuid, template_set
from xgen import paths


def make_tree(files: dict[str, str]) -> Path:
    root = Path(tempfile.mkdtemp())
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


class Scalar(unittest.TestCase):
    def test_escapes_xml(self):
        root = make_tree({"a.xml": "<N>{{x}}</N>"})
        text = TemplateSet(root).render("a.xml", {"x": 'a<b&c'})
        self.assertEqual(text, "<N>a&lt;b&amp;c</N>\n")

    def test_raw_is_not_escaped(self):
        root = make_tree({"a.xml": "<T>{{{x}}}</T>"})
        text = TemplateSet(root).render("a.xml", {"x": "<v8:Type>xs:string</v8:Type>"})
        self.assertIn("<v8:Type>xs:string</v8:Type>", text)

    def test_empty_container_collapses(self):
        root = make_tree({"a.xml": "<T>{{x}}</T>"})
        text = TemplateSet(root).render("a.xml", {"x": ""})
        self.assertEqual(text, "<T/>\n")


class Blocks(unittest.TestCase):
    def test_each_binds_this(self):
        root = make_tree({"a.xml": "{{#each items}}\n<I>{{this.name}}</I>\n{{/each}}\n"})
        text = TemplateSet(root).render("a.xml", {"items": [{"name": "A"}, {"name": "B"}]})
        self.assertEqual(text, "<I>A</I>\n<I>B</I>\n")

    def test_if_empty_skips_block(self):
        root = make_tree({"a.xml": "<C>\n{{#if x}}\n<I/>\n{{/if}}\n</C>"})
        self.assertEqual(TemplateSet(root).render("a.xml", {"x": []}), "<C/>\n")

    def test_omit_empty_drops_scalar_element(self):
        root = make_tree({"a.xml": "<P>\n<A>{{x}}</A>\n<B>1</B>\n</P>"})
        text = TemplateSet(root).render("a.xml", {"x": ""}, omit_empty=True)
        self.assertNotIn("<A", text)
        self.assertIn("<B>1</B>", text)

    def test_omit_empty_drops_container_with_empty_loop(self):
        root = make_tree({"a.xml": "<P>\n<L>\n{{#each items}}\n<I/>\n{{/each}}\n</L>\n</P>"})
        text = TemplateSet(root).render("a.xml", {"items": []}, omit_empty=True)
        self.assertEqual(text, "<P/>\n")

    def test_omit_empty_keeps_structural_element(self):
        root = make_tree({"a.xml": "<P>\n<X/>\n<A>{{x}}</A>\n</P>"})
        text = TemplateSet(root).render("a.xml", {"x": ""}, omit_empty=True)
        self.assertIn("<X/>", text)


class Includes(unittest.TestCase):
    def test_include_is_indented_by_insertion_point(self):
        root = make_tree({
            "outer.xml": "<R>\n\t{{> inner.xml}}\n</R>",
            "inner.xml": "<I>\n\t<J/>\n</I>\n",
        })
        text = TemplateSet(root).render("outer.xml", {})
        self.assertEqual(text, "<R>\n\t<I>\n\t\t<J/>\n\t</I>\n</R>\n")

    def test_include_binds_fragment_root_to_this(self):
        root = make_tree({
            "outer.xml": "{{#each items}}\n{{> item.xml}}\n{{/each}}\n",
            "item.xml": "<I>{{item.name}}</I>\n",
        })
        text = TemplateSet(root).render("outer.xml", {"items": [{"name": "A"}]})
        self.assertEqual(text, "<I>A</I>\n")

    def test_duplicate_template_name_is_an_error(self):
        root = make_tree({"a/x.xml": "<A/>", "b/x.xml": "<B/>"})
        with self.assertRaises(TemplateError):
            TemplateSet(root)


class Determinism(unittest.TestCase):
    def test_det_uuid_is_stable(self):
        first = det_uuid("Document", "Док", "Object")
        second = det_uuid("Document", "Док", "Object")
        self.assertEqual(first, second)
        self.assertNotEqual(first, det_uuid("Document", "Док", "Ref"))

    def test_real_template_set_loads(self):
        set_ = template_set(paths.TEMPLATES)
        self.assertIn("StandardAttribute_template.xml", set_.partials)


if __name__ == "__main__":
    unittest.main()
