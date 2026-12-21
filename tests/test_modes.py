"""Единый выбор видов: `--kind X`, `--kind all` и отсутствие флага."""

import unittest

from xgen import generate


class ResolveKinds(unittest.TestCase):
    def test_all_and_none_are_the_same_selector(self):
        expected = generate._child_order("2.20")
        self.assertEqual(generate.resolve_kinds("all", xml_version="2.20"),
                         expected)
        self.assertEqual(generate.resolve_kinds(None, xml_version="2.20"),
                         expected)
        self.assertEqual(generate.resolve_kinds(" ALL ", xml_version="2.20"),
                         expected)

    def test_single_kind(self):
        self.assertEqual(generate.resolve_kinds("Catalog"), ["Catalog"])


if __name__ == "__main__":
    unittest.main()
