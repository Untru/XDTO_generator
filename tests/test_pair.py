"""Режим pair: одна identity, ровно одна заявленная дельта."""

import json
import tempfile
import unittest
from pathlib import Path

from xgen import values
from xgen.pair import build


class Model:
    def properties(self, kind):
        return []


def make(property_name="Hierarchical", left="false", right="true", name=None):
    directory = tempfile.mkdtemp()
    document = build.build(
        "Catalog", name, property_name,
        values.text(left), values.text(right), directory, model=Model())
    return Path(directory), document


class Build(unittest.TestCase):
    def test_name_from_marker(self):
        _, document = make()
        self.assertRegex(document["object"]["name"], r"^Catalog_[0-9a-f]{32}$")

    def test_synonym_contains_pair_marker(self):
        root, document = make()
        name = document["object"]["name"]
        text = (root / "left/Catalogs" / ("%s.xml" % name)).read_text(encoding="utf-8-sig")
        self.assertIn('{"kind":"Catalog","property":"Hierarchical",'
                      '"value":"false-&gt;true","role":"pair"}', text)

    def test_both_sides_exist(self):
        root, document = make()
        name = document["object"]["name"]
        self.assertTrue((root / "left/Catalogs" / ("%s.xml" % name)).is_file())
        self.assertTrue((root / "right/Catalogs" / ("%s.xml" % name)).is_file())
        self.assertTrue((root / "left/Configuration.xml").is_file())
        self.assertTrue((root / "right/Languages/Русский.xml").is_file())

    def test_identity_is_shared(self):
        root, document = make()
        uuid = document["object"]["uuid"]
        self.assertTrue(uuid)
        left = (root / "left/Catalogs" / (document["object"]["name"] + ".xml")).read_text(encoding="utf-8-sig")
        right = (root / "right/Catalogs" / (document["object"]["name"] + ".xml")).read_text(encoding="utf-8-sig")
        self.assertIn('uuid="%s"' % uuid, left)
        self.assertIn('uuid="%s"' % uuid, right)

    def test_delta_is_declared(self):
        _, document = make()
        delta = document["delta"][0]
        self.assertEqual(delta["xml_path"], "Catalog/Properties/Hierarchical")
        self.assertEqual(delta["left"], "false")
        self.assertEqual(delta["right"], "true")

    def test_pair_json_written(self):
        root, document = make()
        stored = json.loads((root / "pair.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["case"], "same-uuid/same-name/property")
        self.assertEqual(stored["sides"]["left"]["tree"], "left")
        self.assertIn("inputs_sha256", stored["sides"]["right"])

    def test_check_accepts_valid_pair(self):
        root, document = make()
        left = (root / "left/Catalogs" / (document["object"]["name"] + ".xml")).read_text(encoding="utf-8-sig")
        right = (root / "right/Catalogs" / (document["object"]["name"] + ".xml")).read_text(encoding="utf-8-sig")
        build.check(document, left, right)

    def test_check_rejects_tampered_side(self):
        root, document = make()
        left = (root / "left/Catalogs" / (document["object"]["name"] + ".xml")).read_text(encoding="utf-8-sig")
        right = (root / "right/Catalogs" / (document["object"]["name"] + ".xml")).read_text(encoding="utf-8-sig")
        right = right.replace("<Hierarchical>true</Hierarchical>",
                              "<Hierarchical>false</Hierarchical>")
        with self.assertRaises(build.PairError):
            build.check(document, left, right)

    def test_empty_delta_is_error(self):
        with self.assertRaises(build.PairError):
            make(left="false", right="false")

    def test_missing_property_is_error(self):
        with self.assertRaises(build.PairError):
            make(property_name="NoSuchProperty")


if __name__ == "__main__":
    unittest.main()
