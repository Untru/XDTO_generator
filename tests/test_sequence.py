"""Измерение последовательности: шаблон, варианты и рендер."""

import unittest

from xgen import generate
from xgen.cases import children, variants
from xgen.model import platform, xdto


class SequenceDimension(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = xdto.XDToModel.from_platform_bin(platform.find("8.3.27.2214"))
        cls.rules = variants.load_rules()

    def test_template_exists(self):
        self.assertEqual(generate.child_template("Sequence", "Dimension"),
                         "SequenceDimension_template.xml")

    def test_variants_cover_slots(self):
        cases = children.specs(self.model, "Sequence", "Dimension",
                               parent_name="Sequence_1", rules=self.rules,
                               limit=1)
        produced = {item["property"] for item in cases if item["property"]}
        self.assertEqual(produced, {"Type", "DocumentMap",
                                    "RegisterRecordsMap"})

    def test_render_has_dimension(self):
        cases = children.specs(self.model, "Sequence", "Dimension",
                               parent_name="Sequence_1", rules=self.rules,
                               limit=1)
        case = next(item for item in cases if item["property"] == "Type")
        text = children.render("Sequence", "Sequence_1", case)
        self.assertIn("<Dimension uuid=", text)
        self.assertIn("<Name>Измерение1</Name>", text)


if __name__ == "__main__":
    unittest.main()
