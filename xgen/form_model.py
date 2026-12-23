"""Модель элементов управляемой формы из XSD (`data/forms_model.json`).

XSD `v8.1c.ru-8.3-xcf-logform.xsd` задаёт 36 видов элементов, их свойства
(с наследованием `Field`/`Group`/`Decoration`) и значения по умолчанию.
Это тот же принцип, что XDTO для метаданных: вид → свойства → домен.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

from . import paths, versioning

# Сложные/структурные свойства: у них нет скалярного домена.
SKIP_FORMS = {"path", "color", "font", "picture"}

# Строковые свойства, значение которых — имя команды формы: без объявленной
# команды платформа отвергает форму.
SKIP_NAMES = {"CommandName"}


@lru_cache(maxsize=None)
def document() -> dict:
    return json.loads((paths.DATA / "forms_model.json").read_text(
        encoding="utf-8"))


def active_document() -> dict:
    model = versioning.current_model()
    active = getattr(model, "form_model", None)
    return active if active else document()


def kinds() -> tuple[str, ...]:
    return tuple(item["element"] for item in active_document()["kinds"])


def kind(name: str) -> dict:
    for item in active_document()["kinds"]:
        if item["element"] == name:
            return item
    raise KeyError("нет вида элемента формы: %s" % name)


def properties(name: str) -> list[dict]:
    return list(kind(name)["properties"])


def enums() -> dict:
    return active_document().get("enums") or {}


def predefined_children() -> list[str]:
    return list(active_document().get("predefined_children") or [])


def _local_type(qualified: str | None) -> str:
    return (qualified or "").split(":")[-1]


_SIMPLE_FORMS = {
    "boolean": "boolean",
    "decimal": "number",
    "string": "string",
    "LFEDataPath": "path",
    "LocalStringType": "localized",
    "Color": "color",
    "Font": "font",
    "Picture": "picture",
}
_LOGFORM_NS = "http://v8.1c.ru/8.3/xcf/logform"
_XDTO = "{http://v8.1c.ru/8.1/xdto}"


def from_platform_bin(bin_dir, enums_in: dict | None = None) -> dict:
    """Модель элементов формы из `mngbase_root.res` выбранной платформы."""
    from .model.res import ResBundle

    path = Path(bin_dir) / "mngbase_root.res"
    data = ResBundle(path.read_bytes(), str(path)).find_binary("model.xdto")
    if data is None:
        raise ValueError("в %s нет model.xdto" % path)
    root = ET.fromstring(data)
    types = {}
    local_enums = {}
    predefined = []
    for package in root.findall(_XDTO + "package"):
        if package.get("targetNamespace") != _LOGFORM_NS:
            continue
        for value_type in package.findall(_XDTO + "valueType"):
            name = value_type.get("name")
            values = [item.text for item in
                      value_type.findall(_XDTO + "enumeration")]
            if name and values:
                local_enums[name] = values
        for object_type in package.findall(_XDTO + "objectType"):
            name = object_type.get("name")
            if not name:
                continue
            if name == "PredefinedChildItems":
                predefined = [prop.get("name") for prop in
                              object_type.findall(_XDTO + "property")]
            base = _local_type(object_type.get("base")) or None
            props = [
                (prop.get("name"), _local_type(prop.get("type")),
                 prop.get("default"))
                for prop in object_type.findall(_XDTO + "property")
                if prop.get("form") != "Attribute"
            ]
            types[name] = {"base": base, "props": props}
    all_enums = dict(local_enums)
    if enums_in:
        for key, value in enums_in.items():
            all_enums.setdefault(key, value)

    def classify(type_name: str | None) -> str | None:
        if type_name in _SIMPLE_FORMS:
            return _SIMPLE_FORMS[type_name]
        if type_name in all_enums:
            return "enum"
        return None

    def flatten(name: str, seen=None) -> list[dict]:
        seen = set(seen or ())
        info = types.get(name)
        if not info:
            return []
        seen.add(name)
        result = []
        base = info["base"]
        if base and base in types and base not in seen:
            result.extend(flatten(base, seen))
        known = {item["name"] for item in result}
        for prop_name, prop_type, default in info["props"]:
            if prop_name in ("id", "name") or prop_name in known:
                continue
            form = classify(prop_type)
            if form is None:
                continue
            if default is None and form == "enum" and prop_type in all_enums:
                default = all_enums[prop_type][0]
            result.append({"name": prop_name, "type": prop_type or "",
                           "form": form, "default": default})
            known.add(prop_name)
        return result

    ignored = {
        "*": {"DisplayImportance", "DisplayImportance1"},
        "Button": {"HorizontalStretch", "VerticalStretch",
                   "OnlyInAllActions"},
        "PlannerField": {"MaxWidth", "MaxHeight", "MinWidth",
                         "AutoMaxHeight", "AutoMaxWidth"},
        "Table": {"FixedLeft", "FixedRight", "AutoMaxRowsCount",
                  "TreeSpecialSearch", "UserSettingsGroup"},
        "PDFDocumentField": {"CurrentPageNumber", "Orientation", "Scale",
                             "ViewStatusLocation"},
        "SpreadSheetDocumentField": {"ShowCellNames",
                                    "ShowRowAndColumnNames"},
    }
    if "SelectedItemsActionsPanel" in predefined:
        ignored["*"] = ignored["*"] | {
            "AutoWidthInTable", "CellMark", "FixInCard", "ShowInCard",
            "AutoEditMode"}
        ignored.setdefault("Button", set()).add("CommandUniqueness")
        ignored.setdefault("Table", set()).update({
            "HierarchyPanelLocation", "HorizontalLines", "VerticalLines",
            "UseAlternationRowColor", "IconSaveColorsKey",
            "ShapeSaveColorsKey", "SaveColors", "RowSelectionMode",
            "ShowCommandBar"})
        ignored.setdefault("UsualGroup", set()).add("Representation")
        ignored.setdefault("RadioButtonField", set()).update({
            "Orientation", "HorizontalStretch"})
        ignored.setdefault("CheckBoxField", set()).add("HorizontalStretch")
        ignored.setdefault("AutoCommandBar", set()).add("AppearanceMode")
    static_order = [item["element"] for item in document()["kinds"]]
    kinds_list = []
    for kind_name in static_order:
        if kind_name not in types:
            continue
        skip = ignored.get("*", set()) | ignored.get(kind_name, set())
        props = [prop for prop in flatten(kind_name)
                 if prop["name"] not in skip]
        kinds_list.append({"element": kind_name, "type": kind_name,
                           "properties": props})
    if "TableFieldEditMode" in all_enums:
        all_enums = dict(all_enums)
        all_enums["TableFieldEditMode"] = [
            value for value in all_enums["TableFieldEditMode"]
            if value != "Enter"]
    return {"schema_version": 1, "source": str(path), "kinds": kinds_list,
            "predefined_children": predefined, "enums": all_enums}


def domain(prop: dict, limit: int = 4) -> list[dict]:
    """Значения свойства: `[{text, xml, described}]`."""
    form = prop.get("form")
    default = prop.get("default")
    if form == "boolean":
        return [{"text": "true", "described": "true"},
                {"text": "false", "described": "false"}]
    if form == "number":
        try:
            base = int(default)
        except (TypeError, ValueError):
            base = 0
        first = base + 1 if base < 4294967293 else 1
        if first == base:
            first += 1
        second = first + 1 if first < 4294967293 else 1
        return [{"text": str(first), "described": str(first)},
                {"text": str(second), "described": str(second)}]
    if form == "enum":
        values = enums().get(prop.get("type")) or []
        return [{"text": value, "described": value} for value in values[:limit]]
    if form == "localized":
        return [
            {"text": "", "xml": "", "described": "empty"},
            {"text": "", "described": "localized",
             "xml": "<v8:item><v8:lang>ru</v8:lang>"
                    "<v8:content>Значение</v8:content></v8:item>"},
        ]
    if form == "string":
        return [{"text": "Значение", "described": "Значение"},
                {"text": "Значение2", "described": "Значение2"}]
    return []


def is_testable(prop: dict) -> bool:
    return (prop.get("name") not in SKIP_NAMES
            and prop.get("form") in ("boolean", "number", "enum", "localized",
                                     "string"))
