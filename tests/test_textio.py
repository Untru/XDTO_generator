"""Политика записи: BOM и переводы строк по семействам файлов."""

import tempfile
import unittest
from pathlib import Path

from xgen import textio


class Policy(unittest.TestCase):
    def write(self, name, text):
        directory = tempfile.mkdtemp()
        path = Path(directory) / name
        textio.write_body(path, text)
        return path.read_bytes()

    def test_xml_bom_crlf_without_trailing_newline(self):
        data = self.write("A.xml", "<?xml version=\"1.0\"?>\n<A>\n</A>\n")
        self.assertTrue(data.startswith(textio.BOM))
        self.assertIn(b"\r\n", data)
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
        self.assertFalse(data.endswith(b"\n"))
        self.assertTrue(data.endswith(b"</A>"))

    def test_bsl_bom_crlf(self):
        data = self.write("A.bsl", "Процедура А()\nКонецПроцедуры\n")
        self.assertTrue(data.startswith(textio.BOM))
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
        self.assertFalse(data.endswith(b"\n"))

    def test_html_bom_lf(self):
        data = self.write("A.html", "<html>\n<body/>\n</html>\n")
        self.assertTrue(data.startswith(textio.BOM))
        self.assertIn(b"\n", data)
        self.assertNotIn(b"\r\n", data)
        self.assertFalse(data.endswith(b"\n"))

    def test_unknown_suffix_is_error(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                textio.write_body(Path(directory) / "A.txt", "x")

    def test_input_is_normalised(self):
        data = self.write("A.xml", "\ufeff<A>\r\n</A>\r\n\r\n")
        self.assertEqual(data, textio.BOM + b"<A>\r\n</A>")

    def test_palette_namespace_on_settings_2_21(self):
        text = ('<DataCompositionSchema><settingsVariant>'
                '<dcsset:settings xmlns:style="s"/></settingsVariant>'
                '</DataCompositionSchema>')
        result = textio.format_version(text, "2.21")
        self.assertIn("<dcsset:settings " + textio.PALETTE_NS + " xmlns:style",
                      result)
        self.assertNotIn("xmlns:pal", textio.format_version(text, "2.20"))

    def test_dcssch_namespace_from_2_12(self):
        text = ('<Form xmlns="lf" ' + textio.DCSSCH_NS
                + ' xmlns:style="s"/>')
        self.assertNotIn("xmlns:dcssch",
                         textio.format_version(text, "2.11"))
        self.assertIn("xmlns:dcssch",
                      textio.format_version(text, "2.12"))

    def test_graphical_and_style_roots_get_palette_on_2_21(self):
        for root in ("<GraphicalSchema", "<Style"):
            text = ('<?xml version="1.0"?>' + root
                    + ' xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"/>')
            self.assertNotIn("xmlns:pal",
                             textio.format_version(text, "2.20"))
            self.assertIn('xmlns:pal="http://v8.1c.ru/8.1/data/ui/'
                          'colors/palette"',
                          textio.format_version(text, "2.21"))

    def test_plain_spreadsheet_gets_palette_on_2_21(self):
        text = ('<?xml version="1.0"?><document '
                'xmlns="http://v8.1c.ru/8.2/data/spreadsheet"/>')
        self.assertEqual(textio.format_version(text, "2.20"), text)
        self.assertIn('xmlns:pal=', textio.format_version(text, "2.21"))


if __name__ == "__main__":
    unittest.main()
