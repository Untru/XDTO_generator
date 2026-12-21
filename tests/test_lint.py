"""Аудит шаблонов: литералы и GUID как нарушение правила пустышки."""

import unittest

from xgen import lint, paths


class AuditText(unittest.TestCase):
    def test_literal_leaves_counted(self):
        row = lint.audit_text("<P><A>true</A><B>{{x}}</B><C/></P>")
        self.assertEqual(row["literals"], 1)
        self.assertEqual(row["literal_samples"], ["true"])

    def test_comments_do_not_count(self):
        row = lint.audit_text("<!-- <A>текст</A> --><P><B>{{x}}</B></P>")
        self.assertEqual(row["literals"], 0)

    def test_literal_guid_counted(self):
        row = lint.audit_text('<P uuid="0ba7f428-2477-48c2-9277-538794e023c8"/>')
        self.assertEqual(row["guids"], 1)

    def test_placeholder_inside_text_is_not_literal(self):
        row = lint.audit_text("<P><F>Document.{{name}}.Number</F></P>")
        self.assertEqual(row["literals"], 0)


class ProjectTemplates(unittest.TestCase):
    def test_set_loads_without_duplicate_names(self):
        lint.check_set(paths.TEMPLATES)

    def test_converted_standard_sections_are_clean(self):
        row = lint.audit_file(paths.TEMPLATES / "ChartsOfCalculationTypes"
                              / "ChartOfCalculationTypesStandardTabularSections_template.xml")
        self.assertEqual(row["literals"], 0)

    def test_remaining_literals_are_tracked(self):
        rows = lint.audit(paths.TEMPLATES)
        summary = lint.summary(rows)
        # Аудит не «зелёный»: конверсия шаблонов ещё идёт, число должно быть
        # видимым и уменьшаться от правки к правке.
        self.assertGreater(summary["files"], 100)
        self.assertGreater(summary["literals"], 0)
        self.assertLess(summary["literals"], 1277)


if __name__ == "__main__":
    unittest.main()
