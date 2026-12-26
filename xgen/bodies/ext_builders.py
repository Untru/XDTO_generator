"""Programmatic XML builders for deep `Ext/*` auxiliary bodies.

Constructs rich `DataCompositionSchema`, `Rights`, `Predefined`, `Flowchart`,
and `CommandInterface` XML documents from compact JSON descriptors stored in
`data/bodies/ext/` using `xml.etree.ElementTree`.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

from .. import languages, paths, textio
from ..render import det_uuid
from . import files

EXT_DATA_ROOT = paths.BODIES / "ext"

DCS_NS = {
    "xmlns": "http://v8.1c.ru/8.1/data-composition-system/schema",
    "xmlns:dcscom": "http://v8.1c.ru/8.1/data-composition-system/common",
    "xmlns:dcscor": "http://v8.1c.ru/8.1/data-composition-system/core",
    "xmlns:dcsset": "http://v8.1c.ru/8.1/data-composition-system/settings",
    "xmlns:v8": "http://v8.1c.ru/8.1/data/core",
    "xmlns:v8ui": "http://v8.1c.ru/8.1/data/ui",
    "xmlns:xs": "http://www.w3.org/2001/XMLSchema",
    "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
}

SETTINGS_NS = {
    "xmlns:style": "http://v8.1c.ru/8.1/data/ui/style",
    "xmlns:sys": "http://v8.1c.ru/8.1/data/ui/fonts/system",
    "xmlns:web": "http://v8.1c.ru/8.1/data/ui/colors/web",
    "xmlns:win": "http://v8.1c.ru/8.1/data/ui/colors/windows",
}

PREDEF_NS = {
    "xmlns": "http://v8.1c.ru/8.3/xcf/predef",
    "xmlns:v8": "http://v8.1c.ru/8.1/data/core",
    "xmlns:xr": "http://v8.1c.ru/8.3/xcf/readable",
    "xmlns:xs": "http://www.w3.org/2001/XMLSchema",
    "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
}

FLOWCHART_NS = {
    "xmlns": "http://v8.1c.ru/8.3/xcf/scheme",
    "xmlns:sch": "http://v8.1c.ru/8.2/data/graphscheme",
    "xmlns:style": "http://v8.1c.ru/8.1/data/ui/style",
    "xmlns:v8": "http://v8.1c.ru/8.1/data/core",
    "xmlns:v8ui": "http://v8.1c.ru/8.1/data/ui",
    "xmlns:web": "http://v8.1c.ru/8.1/data/ui/colors/web",
    "xmlns:win": "http://v8.1c.ru/8.1/data/ui/colors/windows",
    "xmlns:xs": "http://www.w3.org/2001/XMLSchema",
    "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
    "version": "2.20",
}

CMD_IFACE_NS = {
    "xmlns": "http://v8.1c.ru/8.3/xcf/extrnprops",
    "xmlns:xr": "http://v8.1c.ru/8.3/xcf/readable",
    "xmlns:xs": "http://www.w3.org/2001/XMLSchema",
    "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
    "version": "2.20",
}

_DCS_DATASET_TYPES = frozenset({"DataSetQuery", "DataSetObject", "DataSetUnion"})
_DCS_PARAM_TYPES = {"decimal": "xs:decimal", "string": "xs:string"}
_DCS_STRUCTURE_SLOTS = {
    "StructureItemTable": (("dcsset:column", "columnFields"),
                           ("dcsset:row", "rowFields")),
    "StructureItemChart": (("dcsset:point", "pointFields"),
                           ("dcsset:series", "seriesFields")),
}
_PREDEF_KINDS = frozenset({
    "Catalog", "ChartOfAccounts", "ChartOfCharacteristicTypes",
    "ChartOfCalculationTypes",
})
_PREDEF_VALUE_TYPES = frozenset({
    "xs:string", "xs:decimal", "xs:boolean", "xs:dateTime",
})
_FLOWCHART_TAGS = frozenset({
    "Start", "Activity", "Condition", "Switch", "Split", "Join",
    "Processing", "SubBusinessProcess", "Completion", "Decoration",
})
_CMD_IFACE_SECTIONS = frozenset({"Subsystem", "MainSection"})


@lru_cache(maxsize=None)
def deep_spec(name: str) -> dict:
    """Load a compact JSON descriptor from `data/bodies/ext/<name>.json`."""
    return json.loads((EXT_DATA_ROOT / ("%s.json" % name)).read_text(
        encoding="utf-8"))


def _sub(parent: ET.Element, tag: str, text: str | None = None,
         attrib: dict | None = None) -> ET.Element:
    elem = ET.SubElement(parent, tag, attrib or {})
    if text is not None:
        elem.text = str(text)
    return elem


def _local_str(parent: ET.Element, tag: str, content: str,
               lang: str | None = None, *, typed: bool = True) -> ET.Element:
    elem = _sub(parent, tag,
                attrib={"xsi:type": "v8:LocalStringType"} if typed else None)
    entries = ([{"lang": lang, "content": content}] if lang is not None
               else languages.items(content))
    for entry in entries:
        item = _sub(elem, "v8:item")
        _sub(item, "v8:lang", entry["lang"])
        _sub(item, "v8:content", entry["content"])
    return elem


def _format_elem(elem: ET.Element, depth: int = 0) -> str:
    pad = "\t" * depth
    attrs = "".join(
        ' %s="%s"' % (k, escape(str(v), {'"': "&quot;"}))
        for k, v in elem.attrib.items())
    children = list(elem)
    if not children and (elem.text is None or elem.text == ""):
        return "%s<%s%s/>" % (pad, elem.tag, attrs)
    if not children:
        return "%s<%s%s>%s</%s>" % (
            pad, elem.tag, attrs, escape(elem.text or ""), elem.tag)
    lines = ["%s<%s%s>" % (pad, elem.tag, attrs)]
    lines.extend(_format_elem(child, depth + 1) for child in children)
    lines.append("%s</%s>" % (pad, elem.tag))
    return "\n".join(lines)


def serialize_xml(root: ET.Element) -> str:
    """Serialize an `ET.Element` matching 1C's exact XML layout (no trailing LF)."""
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + _format_elem(root)


def encode_xml(root: ET.Element, xml_version: str | None = None) -> bytes:
    """Encode an `ET.Element` as BOM + CRLF XML bytes for a target version."""
    return textio.encode_xml(serialize_xml(root), xml_version=xml_version)


# ---------------------------------------------------- DataCompositionSchema


def _dcs_field(parent: ET.Element, spec: dict) -> None:
    fld = _sub(parent, "field", attrib={"xsi:type": "DataSetFieldField"})
    _sub(fld, "dataPath", spec["dataPath"])
    _sub(fld, "field", spec["field"])
    if spec.get("title"):
        _local_str(fld, "title", spec["title"])


def _dcs_dataset(parent: ET.Element, spec: dict, *,
                 tag: str = "dataSet") -> None:
    ds_type = spec.get("type")
    if ds_type not in _DCS_DATASET_TYPES:
        raise files.BodyError("unknown DCS dataset type: %r" % (ds_type,))
    ds = _sub(parent, tag, attrib={"xsi:type": ds_type})
    _sub(ds, "name", spec["name"])
    for fld in spec.get("fields") or ():
        _dcs_field(ds, fld)
    if ds_type == "DataSetQuery":
        _sub(ds, "dataSource", spec["dataSource"])
        _sub(ds, "query", spec["query"])
    elif ds_type == "DataSetObject":
        _sub(ds, "dataSource", spec["dataSource"])
        _sub(ds, "objectName", spec["objectName"])
    else:
        for child in spec.get("items") or ():
            _dcs_dataset(ds, child, tag="item")


def _dcs_value_type(parent: ET.Element, spec: dict) -> str:
    kind = spec.get("type", "string")
    if kind not in _DCS_PARAM_TYPES:
        raise files.BodyError("unknown DCS parameter type: %r" % (kind,))
    vt = _sub(parent, "valueType")
    xs_type = _DCS_PARAM_TYPES[kind]
    _sub(vt, "v8:Type", xs_type)
    if kind == "decimal":
        nq = _sub(vt, "v8:NumberQualifiers")
        _sub(nq, "v8:Digits", str(spec.get("digits", 10)))
        _sub(nq, "v8:FractionDigits", str(spec.get("fractionDigits", 0)))
        _sub(nq, "v8:AllowedSign", spec.get("allowedSign", "Nonnegative"))
    else:
        sq = _sub(vt, "v8:StringQualifiers")
        _sub(sq, "v8:Length", str(spec.get("length", 50)))
        _sub(sq, "v8:AllowedLength", spec.get("allowedLength", "Variable"))
    return xs_type


def _dcs_group_fields(parent: ET.Element, fields) -> None:
    if fields:
        gi_list = _sub(parent, "dcsset:groupItems")
        for name in fields:
            gi = _sub(gi_list, "dcsset:item",
                      attrib={"xsi:type": "dcsset:GroupItemField"})
            _sub(gi, "dcsset:field", name)
            _sub(gi, "dcsset:groupType", "Items")
            _sub(gi, "dcsset:periodAdditionType", "None")
            _sub(gi, "dcsset:periodAdditionBegin", "0001-01-01T00:00:00",
                 {"xsi:type": "xs:dateTime"})
            _sub(gi, "dcsset:periodAdditionEnd", "0001-01-01T00:00:00",
                 {"xsi:type": "xs:dateTime"})
    _sub(_sub(parent, "dcsset:order"), "dcsset:item",
         attrib={"xsi:type": "dcsset:OrderItemAuto"})
    _sub(_sub(parent, "dcsset:selection"), "dcsset:item",
         attrib={"xsi:type": "dcsset:SelectedItemAuto"})


def _dcs_structure(parent: ET.Element, spec: dict) -> None:
    st_type = spec.get("type")
    if st_type not in ("StructureItemGroup", "StructureItemTable",
                       "StructureItemChart"):
        raise files.BodyError("unknown DCS structure type: %r" % (st_type,))
    item = _sub(parent, "dcsset:item", attrib={"xsi:type": "dcsset:" + st_type})
    if st_type == "StructureItemGroup":
        _dcs_group_fields(item, spec.get("groupFields") or ())
        return
    for slot, key in _DCS_STRUCTURE_SLOTS[st_type]:
        fields = spec.get(key) or ()
        if fields:
            _dcs_group_fields(_sub(item, slot), fields)
    if st_type == "StructureItemChart":
        _sub(_sub(item, "dcsset:selection"), "dcsset:item",
             attrib={"xsi:type": "dcsset:SelectedItemAuto"})


def _dcs_user_fields(st: ET.Element, entries: list[dict]) -> None:
    uf = _sub(st, "dcsset:userFields")
    for item in entries:
        ui = _sub(uf, "dcsset:item",
                  attrib={"xsi:type": "dcsset:UserFieldExpression"})
        _sub(ui, "dcsset:dataPath", item["dataPath"])
        if item.get("title"):
            _local_str(ui, "dcsset:lwsTitle", item["title"], typed=False)
        _sub(ui, "dcsset:detailExpression", item["detailExpression"])
        _sub(ui, "dcsset:detailExpressionPresentation",
             item.get("detailExpressionPresentation", item["detailExpression"]))
        _sub(ui, "dcsset:totalExpression", item["totalExpression"])
        _sub(ui, "dcsset:totalExpressionPresentation",
             item.get("totalExpressionPresentation", item["totalExpression"]))


def _dcs_filter_item(parent: ET.Element, left: str, comp: str,
                     right_val: str, right_type: str) -> None:
    fi = _sub(parent, "dcsset:item",
              attrib={"xsi:type": "dcsset:FilterItemComparison"})
    _sub(fi, "dcsset:left", left, {"xsi:type": "dcscor:Field"})
    _sub(fi, "dcsset:comparisonType", comp)
    _sub(fi, "dcsset:right", right_val, {"xsi:type": right_type})


def _dcs_cond_appearance(st: ET.Element, entries: list[dict]) -> None:
    ca = _sub(st, "dcsset:conditionalAppearance")
    for item in entries:
        ci = _sub(ca, "dcsset:item")
        csel = _sub(ci, "dcsset:selection")
        for fld in item["selectionFields"]:
            _sub(_sub(csel, "dcsset:item"), "dcsset:field", fld)
        _dcs_filter_item(
            _sub(ci, "dcsset:filter"), item["filterLeft"],
            item["filterComparison"], item["filterRightValue"],
            item["filterRightType"])
        ai = _sub(_sub(ci, "dcsset:appearance"), "dcscor:item",
                  attrib={"xsi:type": "dcsset:SettingsParameterValue"})
        _sub(ai, "dcscor:parameter", item["parameter"])
        _sub(ai, "dcscor:value", item["value"], {"xsi:type": item["valueType"]})


def _dcs_settings_variant(root: ET.Element, sv_spec: dict) -> None:
    sv = _sub(root, "settingsVariant")
    _sub(sv, "dcsset:name", sv_spec["name"])
    _sub(sv, "dcsset:presentation", sv_spec["presentation"],
         {"xsi:type": "xs:string"})
    st = _sub(sv, "dcsset:settings", attrib=SETTINGS_NS)
    if sv_spec.get("userFields"):
        _dcs_user_fields(st, sv_spec["userFields"])
    if sv_spec.get("selection"):
        sel = _sub(st, "dcsset:selection")
        for name in sv_spec["selection"]:
            _sub(_sub(sel, "dcsset:item",
                      attrib={"xsi:type": "dcsset:SelectedItemField"}),
                 "dcsset:field", name)
    if sv_spec.get("filter"):
        flt = _sub(st, "dcsset:filter")
        for item in sv_spec["filter"]:
            _dcs_filter_item(flt, item["left"], item["comparisonType"],
                             item["rightValue"], item["rightType"])
    if sv_spec.get("order"):
        order = _sub(st, "dcsset:order")
        for item in sv_spec["order"]:
            oi = _sub(order, "dcsset:item",
                      attrib={"xsi:type": "dcsset:OrderItemField"})
            _sub(oi, "dcsset:field", item["field"])
            _sub(oi, "dcsset:orderType", item["orderType"])
    if sv_spec.get("conditionalAppearance"):
        _dcs_cond_appearance(st, sv_spec["conditionalAppearance"])
    for structure in sv_spec.get("structures") or ():
        _dcs_structure(st, structure)


def build_dcs(spec: dict | None = None) -> str:
    """Build a deep `DataCompositionSchema` XML document."""
    data = spec if spec is not None else deep_spec("dcs_deep")
    root = ET.Element("DataCompositionSchema", DCS_NS)
    for src in data.get("dataSources") or ():
        ds = _sub(root, "dataSource")
        _sub(ds, "name", src["name"])
        _sub(ds, "dataSourceType", src.get("type", "Local"))
    for dset in data.get("dataSets") or ():
        _dcs_dataset(root, dset)
    for link in data.get("dataSetLinks") or ():
        lnk = _sub(root, "dataSetLink")
        for key in ("sourceDataSet", "destinationDataSet",
                    "sourceExpression", "destinationExpression"):
            _sub(lnk, key, link[key])
    for calc in data.get("calculatedFields") or ():
        cf = _sub(root, "calculatedField")
        _sub(cf, "dataPath", calc["dataPath"])
        _sub(cf, "expression", calc["expression"])
        if calc.get("title"):
            _local_str(cf, "title", calc["title"])
    for tot in data.get("totalFields") or ():
        tf = _sub(root, "totalField")
        _sub(tf, "dataPath", tot["dataPath"])
        _sub(tf, "expression", tot["expression"])
    for param in data.get("parameters") or ():
        pr = _sub(root, "parameter")
        _sub(pr, "name", param["name"])
        if param.get("title"):
            _local_str(pr, "title", param["title"])
        val_type = _dcs_value_type(pr, param)
        _sub(pr, "value", str(param["value"]), {"xsi:type": val_type})
        _sub(pr, "useRestriction",
             "true" if param.get("useRestriction") else "false")
    if data.get("settingsVariant"):
        _dcs_settings_variant(root, data["settingsVariant"])
    return serialize_xml(root)


# ------------------------------------------------------------------ Rights


def build_rights(config_name: str, spec: dict | None = None, *,
                 uuid_map: dict | None = None) -> str:
    """Build a full-coverage `Ext/Rights.xml` reusing `files.rights_xml`."""
    data = spec if spec is not None else deep_spec("rights_deep")
    return files.rights_xml(
        config_name, data.get("root"), flags=data.get("flags"),
        objects=data.get("objects"), templates=data.get("templates"),
        uuid_map=uuid_map)


# -------------------------------------------------------------- Predefined


def _predef_id(kind: str, owner: str, item_name: str) -> str:
    return det_uuid("Predefined.%s" % kind, "%s:%s" % (owner, item_name))


def _predef_type(parent: ET.Element, spec: dict) -> None:
    tp = _sub(parent, "Type")
    for entry in spec.get("types") or ():
        t = entry.get("type")
        if not isinstance(t, str) or (
                t not in _PREDEF_VALUE_TYPES and not t.startswith("cfg:")):
            raise files.BodyError("unknown predefined value type: %r" % (t,))
        _sub(tp, "v8:Type", t)
        if t == "xs:string":
            sq = _sub(tp, "v8:StringQualifiers")
            _sub(sq, "v8:Length", str(entry.get("stringLength", 10)))
            _sub(sq, "v8:AllowedLength", entry.get("allowedLength", "Variable"))
        elif t == "xs:decimal":
            nq = _sub(tp, "v8:NumberQualifiers")
            _sub(nq, "v8:Digits", str(entry.get("digits", 10)))
            _sub(nq, "v8:FractionDigits", str(entry.get("fractionDigits", 0)))
            _sub(nq, "v8:AllowedSign", entry.get("allowedSign", "Any"))
        elif t == "xs:dateTime":
            dq = _sub(tp, "v8:DateQualifiers")
            _sub(dq, "v8:DateFractions", entry.get("dateFractions", "DateTime"))


def _predef_coa_fields(item: ET.Element, owner: str, spec: dict,
                       coct: str) -> None:
    _sub(item, "AccountType", spec.get("accountType", "Active"))
    _sub(item, "OffBalance", "true" if spec.get("offBalance") else "false")
    _sub(item, "Order", spec.get("order", ""))
    if spec.get("accountingFlags"):
        af = _sub(item, "AccountingFlags")
        for entry in spec["accountingFlags"]:
            ref = entry["ref"].format(owner=owner, coct=coct)
            _sub(af, "Flag", "true" if entry.get("value") else "false",
                 {"ref": ref})
    if spec.get("extDimensionTypes"):
        ed = _sub(item, "ExtDimensionTypes")
        for entry in spec["extDimensionTypes"]:
            dt = _sub(ed, "ExtDimensionType",
                      attrib={"name": entry["name"].format(
                          owner=owner, coct=coct)})
            _sub(dt, "Turnover", "true" if entry.get("turnover") else "false")
            fl = _sub(dt, "AccountingFlags")
            for flag in entry.get("flags") or ():
                _sub(fl, "Flag", "true" if flag.get("value") else "false",
                     {"ref": flag["ref"].format(owner=owner, coct=coct)})


def _predef_item(parent: ET.Element, kind: str, owner: str,
                 spec: dict, *, coct: str = "CoCT0") -> None:
    item = _sub(parent, "Item",
                attrib={"id": _predef_id(kind, owner, spec["name"])})
    _sub(item, "Name", spec["name"])
    _sub(item, "Code", spec["code"])
    _sub(item, "Description", spec["description"])
    if kind in ("Catalog", "ChartOfCharacteristicTypes"):
        if kind == "ChartOfCharacteristicTypes":
            _predef_type(item, spec) if spec.get("types") else _sub(item, "Type")
        _sub(item, "IsFolder", "true" if spec.get("isFolder") else "false")
    elif kind == "ChartOfAccounts":
        _predef_coa_fields(item, owner, spec, coct)
    elif kind == "ChartOfCalculationTypes":
        _sub(item, "ActionPeriodIsBase",
             "true" if spec.get("actionPeriodIsBase") else "false")
        for tag, key in (("Base", "base"), ("Leading", "leading"),
                         ("Displaced", "displaced")):
            refs = spec.get(key) or ()
            if refs:
                grp = _sub(item, tag)
                for ref in refs:
                    _sub(grp, "CalculationType",
                         ref.format(owner=owner, coct=coct))
    else:
        raise files.BodyError("unknown predefined kind: %r" % (kind,))
    if spec.get("childItems"):
        ci = _sub(item, "ChildItems")
        for child in spec["childItems"]:
            _predef_item(ci, kind, owner, child, coct=coct)


def build_predefined(kind: str, owner: str, *, spec: dict | None = None,
                     coct: str = "CoCT0") -> str:
    """Build a deep `Ext/Predefined.xml` for a predefined-items metadata kind."""
    if kind not in _PREDEF_KINDS:
        raise files.BodyError("unknown predefined kind: %r" % (kind,))
    data = spec if spec is not None else deep_spec("predefined_deep")[kind]
    attrs = {**PREDEF_NS, "xsi:type": data["xsiType"], "version": "2.20"}
    root = ET.Element("PredefinedData", attrs)
    for item in data.get("items") or ():
        _predef_item(root, kind, owner, item, coct=coct)
    return serialize_xml(root)


# --------------------------------------------------------------- Flowchart


def _fc_line(parent: ET.Element, tag: str) -> None:
    el = _sub(parent, tag, attrib={"width": "1", "gap": "false"})
    _sub(el, "v8ui:style", "Solid", {"xsi:type": "sch:ConnectorLineType"})


def _fc_base_props(props: ET.Element, name: str, tab_order: int) -> None:
    _sub(props, "Name", name)
    _sub(props, "Title")
    _sub(props, "ToolTip")
    _sub(props, "TabOrder", str(tab_order))
    for tag, val in (
        ("BackColor", "auto"), ("TextColor", "style:FormTextColor"),
        ("LineColor", "style:BorderColor"), ("GroupNumber", "0"),
        ("ZOrder", "0"), ("Hyperlink", "false"), ("Transparent", "false"),
    ):
        _sub(props, tag, val)
    _sub(props, "Font", attrib={"kind": "AutoFont"})
    for tag, val in (("HorizontalAlign", "Center"),
                     ("VerticalAlign", "Center"), ("PictureLocation", "Left")):
        _sub(props, tag, val)


def _fc_common_props(props: ET.Element, name: str, loc: list[int],
                     tab_order: int = 1, *, with_border: bool = True) -> None:
    _fc_base_props(props, name, tab_order)
    _sub(props, "Location", attrib={
        "top": str(loc[0]), "left": str(loc[1]),
        "bottom": str(loc[2]), "right": str(loc[3]),
    })
    if with_border:
        _fc_line(props, "Border")
    _sub(props, "Picture")
    _sub(props, "PictureSize", "AutoSize")


def _fc_item(items: ET.Element, owner: str, entry: dict) -> None:
    tag = entry.get("tag")
    if tag not in _FLOWCHART_TAGS:
        raise files.BodyError("unknown flowchart item tag: %r" % (tag,))
    attrib = {"id": str(entry["id"])}
    if tag != "Decoration":
        attrib["uuid"] = det_uuid(
            "BusinessProcess", owner, "Flowchart.%s" % entry["name"])
    el = _sub(items, tag, attrib=attrib)
    props = _sub(el, "Properties")
    _fc_common_props(props, entry["name"], entry["loc"],
                     with_border=(tag != "Decoration"))
    if tag == "Activity":
        _sub(props, "TaskDescription")
        _sub(props, "Explanation")
        _sub(props, "Group", "false")
        _sub(props, "AddressingAttributes")
    elif tag == "Condition":
        _sub(props, "TruePortIndex", str(entry.get("truePort", 4)))
        _sub(props, "FalsePortIndex", str(entry.get("falsePort", 3)))
    elif tag == "Switch":
        for case in entry.get("cases") or ():
            c = _sub(props, "Case")
            _sub(c, "sch:name", case["name"])
            if case.get("description"):
                _local_str(c, "sch:description", case["description"],
                           typed=False)
            else:
                _sub(c, "sch:description")
            _sub(c, "sch:backColor", case.get("backColor", "auto"))
    elif tag == "SubBusinessProcess":
        _sub(props, "Subprocess", entry.get("subprocess", ""))
        _sub(props, "TaskDescription", entry.get("taskDescription", ""))
    elif tag == "Decoration":
        _sub(props, "Shape", entry.get("shape", "None"))
        _sub(props, "FlipMode", str(entry.get("flipMode", 0)))
        _sub(props, "Angle", str(entry.get("angle", 0)),
             {"xsi:type": "xs:decimal"})
    if entry.get("events"):
        ev = _sub(el, "Events")
        for ev_name in entry["events"]:
            _sub(ev, "Event", attrib={"name": ev_name})


def _fc_link(items: ET.Element, link: dict) -> None:
    cl = _sub(items, "ConnectionLine", attrib={"id": str(link["id"])})
    props = _sub(cl, "Properties")
    _fc_base_props(props, link["name"], tab_order=3)
    pv = _sub(props, "PivotPoints")
    _sub(pv, "Point", attrib={"x": "50", "y": "40"})
    _sub(pv, "Point", attrib={"x": "50", "y": "100"})
    conn = _sub(props, "Connect")
    for end, item_k, port_k in (("From", "from", "fromPort"),
                                ("To", "to", "toPort")):
        node = _sub(conn, end)
        _sub(node, "Item", link[item_k])
        _sub(node, "PortIndex", str(link[port_k]))
    _fc_line(props, "Line")
    for tag, val in (("DecorativeLine", "false"),
                     ("TextLocation", "FirstSegment"),
                     ("BeginArrow", "None"), ("EndArrow", "Filled")):
        _sub(props, tag, val)


def build_flowchart(owner: str, spec: dict | None = None) -> str:
    """Build a deep `Ext/Flowchart.xml` covering all route point types."""
    data = spec if spec is not None else deep_spec("flowchart_deep")
    root = ET.Element("GraphicalSchema", FLOWCHART_NS)
    for tag, val in (("BackColor", "style:FieldBackColor"),
                     ("GridEnabled", "false"), ("DrawGridMode", "Lines"),
                     ("GridHorizontalStep", "20"), ("GridVerticalStep", "20")):
        _sub(root, tag, val)
    pp = _sub(root, "PrintParameters")
    for tag, val in (("TopMargin", "10"), ("LeftMargin", "10"),
                     ("BottomMargin", "10"), ("RightMargin", "10"),
                     ("BlackAndWhite", "false"), ("FitPageMode", "Auto")):
        _sub(pp, tag, val)
    items = _sub(root, "Items")
    for entry in data.get("items") or ():
        _fc_item(items, owner, entry)
    for link in data.get("links") or ():
        _fc_link(items, link)
    return serialize_xml(root)


# -------------------------------------------------------- CommandInterface


def build_command_interface(spec: dict | None = None, *,
                            section: str = "Subsystem") -> str:
    """Build a full `Ext/CommandInterface.xml` covering all 5 sections."""
    if spec is not None:
        data = spec
    else:
        if section not in _CMD_IFACE_SECTIONS:
            raise files.BodyError(
                "unknown command interface section: %r" % (section,))
        data = deep_spec("command_interface_deep")[section]
    root = ET.Element("CommandInterface", CMD_IFACE_NS)
    if data.get("visibility"):
        vis = _sub(root, "CommandsVisibility")
        for entry in data["visibility"]:
            v = _sub(_sub(vis, "Command", attrib={"name": entry["name"]}),
                     "Visibility")
            _sub(v, "xr:Common", "true" if entry.get("common", True) else "false")
    if data.get("placement"):
        pl = _sub(root, "CommandsPlacement")
        for entry in data["placement"]:
            cmd = _sub(pl, "Command", attrib={"name": entry["name"]})
            _sub(cmd, "CommandGroup", entry["group"])
            _sub(cmd, "Placement", entry.get("placement", "Auto"))
    if data.get("order"):
        order = _sub(root, "CommandsOrder")
        for entry in data["order"]:
            cmd = _sub(order, "Command", attrib={"name": entry["name"]})
            _sub(cmd, "CommandGroup", entry["group"])
    for key, grp_tag, item_tag in (
        ("subsystemsOrder", "SubsystemsOrder", "Subsystem"),
        ("groupsOrder", "GroupsOrder", "Group"),
    ):
        if data.get(key):
            grp = _sub(root, grp_tag)
            for name in data[key]:
                _sub(grp, item_tag, name)
    return serialize_xml(root)


def write_all(dst: Path, *, config_name: str = "Конфигурация",
              xml_version: str | None = None) -> list[Path]:
    """Write all 9 deep `Ext/*` auxiliary XML bodies under `dst`."""
    target = Path(dst)
    outputs = [
        ("DCS/Ext/Template.xml", build_dcs()),
        ("Rights/Ext/Rights.xml", build_rights(config_name)),
        ("Flowchart/Ext/Flowchart.xml", build_flowchart("БизнесПроцесс1")),
    ]
    for kind, owner in (
        ("Catalog", "Справочник1"),
        ("ChartOfAccounts", "ПланСчетов1"),
        ("ChartOfCharacteristicTypes", "ПланВидовХарактеристик1"),
        ("ChartOfCalculationTypes", "ПланВидовРасчета1"),
    ):
        outputs.append((
            "Predefined/%s/Ext/Predefined.xml" % kind,
            build_predefined(kind, owner),
        ))
    for section in ("Subsystem", "MainSection"):
        outputs.append((
            "CommandInterface/%s/Ext/CommandInterface.xml" % section,
            build_command_interface(section=section),
        ))
    written = []
    for relative, text in outputs:
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        textio.write_binary(path, textio.encode_xml(text, xml_version=xml_version))
        written.append(path)
    return written
