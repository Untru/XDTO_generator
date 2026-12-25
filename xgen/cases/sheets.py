"""Случаи макета: линии, цвета, шрифты, узоры — по одному отличию на случай."""

from __future__ import annotations

from .. import identity, values
from ..bodies import sheets


def cases() -> list[dict]:
    """Список случаев с именами: `<Case>` — один формат."""
    data = sheets.vocabulary()
    result: list[dict] = []

    def add(name: str, **body) -> None:
        result.append({"name": "Sheet_" + name.replace(" ", ""), **body})

    for kind in sheets.CELL_LINES:
        add("LineCell" + kind, line=sheets.cell_line(kind))
    for kind in sheets.DRAWING_LINES:
        add("LineDrawing" + kind, line=sheets.drawing_line(kind))
    for target in ("backColor", "textColor", "borderColor"):
        suffix = target[0].upper() + target[1:]
        add("Col%sAuto" % suffix, colour=(target, "auto"))
    for name in data["web"]:
        add("ColWeb_" + name.split(":", 1)[1], colour=("borderColor", name))
    for name in data["win"]:
        add("ColWin_" + name.split(":", 1)[1], colour=("borderColor", name))
    add("ColRgb_12AB34", colour=("borderColor", "#12AB34"))
    add("PicEmpty", picture=sheets.picture_table())
    for name in values.picture_names():
        short = name.split(".", 1)[-1]
        add("Pic_" + short, picture=sheets.picture_table("v8ui:" + short))
    for index, pattern in enumerate(sheets.PATTERNS):
        add("Pattern%d" % index if index else "PatternSolid", pattern=pattern)
    add("FontAuto", font=sheets.font_auto())
    add("FontWindows", font=sheets.font_windows())
    add("FontAbsolute", font=sheets.font_absolute())
    add("FontStyleNormal", font=sheets.font_style("style:NormalTextFont"))
    for name in data["fonts"]:
        if name in ("AutoFont", "WindowsFont", "Absolute", "StyleItem"):
            continue
        add("Font_" + name, font=sheets.font_style("style:" + name))
    return result


def spec(case: dict) -> dict:
    """Идентичность случая: маркер → uuid → имя."""
    marker = identity.marker("CommonTemplate.Spreadsheet", value=case["name"],
                             role="sheet")
    return {"name": identity.object_name("CommonTemplate", marker),
            "uuid": identity.uuid_of(marker), "marker": marker,
            "case": case["name"]}


def render_case(case: dict) -> str:
    return sheets.render([case])


def render_all() -> str:
    return sheets.render(cases())
