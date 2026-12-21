"""Формат справки: объявление в Help.xml и html на каждую страницу.

Проверено прогоном платформы (8.3.27.2214):
* `Page ru` без `Help/ru.html` — отказ импорта;
* `Help.xml` без `Page` (с html и без) — справка молча выбрасывается;
* html без `Help.xml` — игнорируется;
* `Page ru` + `Page en` + оба html — принимаются и сохраняются.
"""

import unittest

from xgen.bodies import files as body_files
from xgen.cases import bodies as body_cases


class HelpFiles(unittest.TestCase):
    def test_declaration_and_page(self):
        files = body_files.help_files("ru")
        self.assertEqual(sorted(files), ["Ext/Help.xml", "Ext/Help/ru.html"])
        self.assertIn("<Page>ru</Page>", files["Ext/Help.xml"])
        self.assertTrue(files["Ext/Help/ru.html"].strip())

    def test_states_have_no_empty(self):
        # Пустой Help.xml — не XML, а `<Page>` без html — отказ импорта.
        self.assertEqual(body_cases.states_for("Help"),
                         ["absent", "minimal", "filled", "varied"])
        self.assertNotIn("empty", body_cases.states_for("Help"))

    def test_transitions_require_both_files(self):
        self.assertEqual(body_cases.transitions_for("Help"),
                         [["absent", "minimal"], ["minimal", "filled"],
                          ["filled", "varied"]])

    def test_additional_indexes_single_content(self):
        self.assertEqual(body_cases.states_for("AdditionalIndexes"),
                         ["absent", "filled"])
        self.assertEqual(body_cases.transitions_for("AdditionalIndexes"),
                         [["absent", "filled"]])


if __name__ == "__main__":
    unittest.main()
