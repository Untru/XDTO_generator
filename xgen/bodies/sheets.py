"""Тела макетов: табличный документ (ячейки, форматы, шрифты, цвета, линии).

Порт идеи `gen_template_matrix`: каждый вариант — один формат с одним
отличием, плюс макет «All», где собраны все случаи. Данные (словари
цветов/шрифтов/рамок) — из `data/templates/style_values.json`.
"""

from __future__ import annotations

import json
from functools import lru_cache

from .. import paths

HEADER_BASE = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<document xmlns="http://v8.1c.ru/8.2/data/spreadsheet"'
    ' xmlns:style="http://v8.1c.ru/8.1/data/ui/style"'
)

HEADER_TAIL = (
    ' xmlns:v8="http://v8.1c.ru/8.1/data/core"'
    ' xmlns:v8ui="http://v8.1c.ru/8.1/data/ui"'
    ' xmlns:xs="http://www.w3.org/2001/XMLSchema"'
    ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n'
)

NAMESPACES = {
    "web": ' xmlns:web="http://v8.1c.ru/8.1/data/ui/colors/web"',
    "win": ' xmlns:win="http://v8.1c.ru/8.1/data/ui/colors/windows"',
    "sys": ' xmlns:sys="http://v8.1c.ru/8.1/data/ui/fonts/system"',
}


def header(cases) -> str:
    """Только используемые пространства имён — платформа лишние не пишет."""
    used = set()
    for case in cases:
        colour = case.get("colour")
        if colour is not None and ":" in str(colour[1]):
            used.add(str(colour[1]).split(":", 1)[0])
        font = case.get("font") or ""
        if 'ref="sys:' in font:
            used.add("sys")
    extra = "".join(NAMESPACES[name] for name in ("web", "win", "sys")
                    if name in used)
    return HEADER_BASE + extra + HEADER_TAIL

LANGUAGE = (
    "\t<languageSettings>\n"
    "\t\t<currentLanguage>ru</currentLanguage>\n"
    "\t\t<defaultLanguage>ru</defaultLanguage>\n"
    "\t\t<languageInfo>\n"
    "\t\t\t<id>ru</id>\n\t\t\t<code>Русский</code>\n"
    "\t\t\t<description>Русский</description>\n"
    "\t\t</languageInfo>\n"
    "\t</languageSettings>\n"
)

CELL_LINES = ("None", "Solid", "Dotted", "Double", "ThinDashed",
              "ThickDashed", "LargeDashed")
DRAWING_LINES = ("None", "Solid", "Dashed", "Dotted", "DashDotted",
                 "DashDottedDotted")
PATTERNS = ("Solid", "Pattern1", "Pattern2", "Pattern3", "Pattern4",
            "Pattern5", "Pattern6", "Pattern7")


@lru_cache(maxsize=None)
def vocabulary() -> dict:
    return json.loads((paths.TEMPLATES / "style_values.json")
                      .read_text(encoding="utf-8"))


def cell_line(kind: str) -> str:
    return ('\t<line width="1" gap="false">\n'
            '\t\t<v8ui:style xsi:type="v8ui:SpreadsheetDocumentCellLineType">'
            "%s</v8ui:style>\n\t</line>" % kind)


def drawing_line(kind: str) -> str:
    return ('\t<line width="1" gap="false">\n'
            '\t\t<v8ui:style xsi:type="v8ui:SpreadsheetDocumentDrawingLineType">'
            "%s</v8ui:style>\n\t</line>" % kind)


def font_auto() -> str:
    return '\t<font kind="AutoFont"/>'


def font_windows() -> str:
    return '\t<font ref="sys:DefaultGUIFont" kind="WindowsFont"/>'


def font_absolute() -> str:
    return ('\t<font faceName="Arial" height="8" bold="false" italic="false"'
            ' underline="false" strikeout="false" kind="Absolute" scale="100"/>')


def font_style(ref: str) -> str:
    return (f'\t<font ref="{ref}" bold="false" italic="false"'
            ' underline="false" strikeout="false" kind="StyleItem"/>')


def picture_table(ref: str | None = None) -> str:
    """Таблица картинки макета: `<picture><index>0</index>...`."""
    inner = '\t\t<picture ref="%s"/>' % ref if ref else "\t\t<picture/>"
    return "\t<picture>\n\t\t<index>0</index>\n%s\n\t</picture>" % inner


def _line(text: str) -> str:
    return text if text.endswith("\n") else text + "\n"


def render(cases) -> str:
    """Документ из случаев: (line, font, colour, pattern) -> формат и строка."""
    lines, fonts, pictures, formats = [], [], [], []
    for case in cases:
        body = []
        line = case.get("line")
        if line is not None:
            lines.append(_line(line))
            body.append("<leftBorder>%d</leftBorder>" % (len(lines) - 1))
        font = case.get("font")
        if font is not None:
            fonts.append(_line(font))
            body.append("<font>%d</font>" % (len(fonts) - 1))
        picture = case.get("picture")
        if picture is not None:
            pictures.append(_line(picture))
            body.append("<picIndex>%d</picIndex>" % len(pictures))
        colour = case.get("colour")
        if colour is not None:
            element, value = colour
            body.append("<%s>%s</%s>" % (element, value, element))
        pattern = case.get("pattern")
        if pattern is not None:
            body.append("<pattern>%s</pattern>" % pattern)
        if not body:
            body.append("<width>72</width>")
        formats.append("\t<format>\n" + "".join("\t\t%s\n" % item for item in body)
                       + "\t</format>\n")

    rows = "".join(
        "\t<rowsItem>\n\t\t<index>%d</index>\n\t\t<row>\n\t\t\t<c>\n\t\t\t\t<c>\n"
        "\t\t\t\t\t<f>%d</f>\n\t\t\t\t</c>\n\t\t\t</c>\n\t\t</row>\n\t</rowsItem>\n"
        % (index, index + 1) for index in range(len(formats)))
    return (
        header(cases) + LANGUAGE
        + "\t<columns>\n\t\t<size>1</size>\n\t</columns>\n"
        + rows
        + "\t<templateMode>true</templateMode>\n"
        + "\t<defaultFormatIndex>1</defaultFormatIndex>\n"
        + "\t<height>%d</height>\n" % len(formats)
        + "\t<vgRows>%d</vgRows>\n" % len(formats)
        + "".join(lines) + "".join(fonts) + "".join(formats)
        + "".join(pictures)
        + "</document>\n"
    )
