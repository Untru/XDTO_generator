"""Catalog: значения и порядок взяты из пробы платформы, а не из шаблона."""

import json
import unittest
from pathlib import Path

from xgen import defaults, lint, paths
from xgen.render import det_uuid, template_set
from xgen import schema

FIXTURES = Path(__file__).parent / "fixtures" / "order"


class CatalogShell(unittest.TestCase):
    def setUp(self):
        self.data = {
            "catalog": {
                **defaults.kind_properties("Catalog"),
                "name": "Тест",
                "uuid": det_uuid("Catalog", "Тест"),
            }
        }
        self.text = template_set(paths.TEMPLATES).render(
            "Catalog_template.xml", self.data)

    def test_no_literals_or_guids(self):
        path = template_set(paths.TEMPLATES).origin["Catalog_template.xml"]
        row = lint.audit_file(path)
        self.assertEqual(row["literals"], 0, row["literal_samples"])
        self.assertEqual(row["guids"], 0)

    def test_platform_defaults_are_rendered(self):
        for fragment in ("<Hierarchical>false</Hierarchical>",
                         "<HierarchyType>HierarchyFoldersAndItems</HierarchyType>",
                         "<CodeLength>9</CodeLength>",
                         "<DescriptionLength>25</DescriptionLength>",
                         "<CodeSeries>WholeCatalog</CodeSeries>",
                         "<CheckUnique>true</CheckUnique>",
                         "<DefaultPresentation>AsDescription</DefaultPresentation>",
                         "<DataLockControlMode>Managed</DataLockControlMode>"):
            self.assertIn(fragment, self.text)

    def test_order_matches_probe(self):
        probe = json.loads((FIXTURES / "Catalog.json").read_text(encoding="utf-8"))
        exported = [item["name"] for item in probe["properties"]]
        partials = template_set(paths.TEMPLATES).partials
        path = template_set(paths.TEMPLATES).origin["Catalog_template.xml"]
        actual = schema.template_property_order(
            schema.expand(path.read_text(encoding="utf-8"), partials))
        known = [name for name in actual if name in set(exported)]
        self.assertEqual(known, [name for name in exported if name in set(actual)])


class DefaultsCoverage(unittest.TestCase):
    def test_catalog_json_is_authoritative(self):
        document = json.loads(
            (paths.DEFAULTS / "kinds" / "Catalog.json").read_text(encoding="utf-8"))
        self.assertTrue(document["authoritative"])
        self.assertEqual(document["source"]["platform_version"], "8.3.27.2214")
        self.assertIsNone(document["refused"])

    def test_every_text_default_is_a_placeholder(self):
        path = template_set(paths.TEMPLATES).origin["Catalog_template.xml"]
        text = path.read_text(encoding="utf-8")
        document = json.loads(
            (paths.DEFAULTS / "kinds" / "Catalog.json").read_text(encoding="utf-8"))
        for item in document["properties"]:
            if item["form"] != "text":
                continue
            value = item["value"]
            if not value:
                continue
            self.assertNotIn("<%s>%s</%s>" % (item["name"], value, item["name"]),
                             text, item["name"])


if __name__ == "__main__":
    unittest.main()
