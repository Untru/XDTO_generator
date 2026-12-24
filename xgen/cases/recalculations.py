"""Перерасчёты регистра расчёта и их измерения (второй уровень).

Перерасчёт хранится отдельным файлом
`CalculationRegisters/<регистр>/Recalculations/<имя>.xml`, а в родителе
объявляется строкой `<Recalculation>Имя</Recalculation>`. Измерение
перерасчёта обязано ссылаться на измерение регистра
(`RegisterDimension`) и может перечислять ведущие данные
(`LeadingRegisterData`).
"""

from __future__ import annotations

import re

from .. import children, generate, identity, paths, values
from ..render import det_uuid, template_set
from . import variants

RECALC_NAME = "Перерасчет1"
DIM_NAME = "ИзмерениеПерерасчета1"
RECALC_PATH = "Recalculations/%s.xml" % RECALC_NAME
RECALC_TEMPLATE = "CalculationRegisterRecalculation_template.xml"
DIM_TEMPLATE = "CalculationRegisterRecalculationDimension_template.xml"
ITEM_RE = re.compile(r"<xr:Item[^>]*>(.*?)</xr:Item>", re.S)


def _present(text: str, prop) -> bool:
    if re.search(r"<(?:xr:)?%s\b" % re.escape(prop.name), text):
        return True
    key = r"\{\{\{?\s*\w+\.%s\s*\}\}\}?" % re.escape(values.camel(prop.name))
    return re.search(key, text) is not None


def _generated_types(parent_name: str) -> list[dict]:
    roles = (("RecalculationRecord", "Record"),
             ("RecalculationManager", "Manager"),
             ("RecalculationRecordSet", "RecordSet"))
    full = "%s.%s" % (parent_name, RECALC_NAME)
    result = []
    for prefix, category in roles:
        result.append({
            "name": "%s.%s" % (prefix, full),
            "category": category,
            "typeId": det_uuid(prefix, full, "TypeId"),
            "valueId": det_uuid(prefix, full, "ValueId"),
        })
    return result


def _recalc_data(parent_name: str) -> dict:
    return {
        "uuid": det_uuid("Recalculation", "%s.%s" % (parent_name, RECALC_NAME)),
        "name": RECALC_NAME,
        "synonym": [{"lang": "ru", "content": RECALC_NAME}],
        "generatedTypes": _generated_types(parent_name),
        "dataLockControlMode": "Managed",
        "dimensions": [],
    }


def _scalar(raw) -> str:
    if isinstance(raw, dict):
        return str(raw.get("inner") or "")
    return str(raw or "")


def _leading_refs(raw) -> list[str]:
    if not isinstance(raw, dict):
        return []
    return ITEM_RE.findall(str(raw.get("inner") or ""))


def _dimension(parent_name: str, prop_name: str | None, raw) -> dict:
    register_dim = "CalculationRegister.%s.Dimension.Dimension1" % parent_name
    leading = []
    if prop_name == "RegisterDimension":
        register_dim = _scalar(raw).replace(values.OWNER_TOKEN, parent_name)
    elif prop_name == "LeadingRegisterData":
        leading = [item.replace(values.OWNER_TOKEN, parent_name)
                   for item in _leading_refs(raw)]
    data = children.child_data(
        "Dimension", DIM_NAME, "Recalculation",
        "%s.%s" % (parent_name, RECALC_NAME))
    data.update({"registerDimension": register_dim,
                 "leadingRegisterData": leading})
    return data


def render_parent(parent_name: str, rules: dict | None = None,
                  uuid: str | None = None,
                  marker: str | None = None) -> str:
    rules = rules or variants.load_rules()
    mapping = variants._minimal_children("CalculationRegister", parent_name,
                                         rules)
    mapping["recalculations"] = [{"name": RECALC_NAME}]
    synonym = ([{"lang": "ru", "content": marker}]
               if marker is not None else None)
    return generate.render_object("CalculationRegister", parent_name,
                                  uuid=uuid, synonym=synonym, marker=marker,
                                  children=mapping)


def render_case(parent_name: str, prop_name: str | None, raw,
                rules: dict | None = None,
                uuid: str | None = None,
                recalc_prop: str | None = None,
                marker: str | None = None) -> tuple[str, str]:
    """Текст родителя и файла перерасчёта для базового случая/варианта."""
    data = _recalc_data(parent_name)
    if recalc_prop:
        data[values.camel(recalc_prop)] = _scalar(raw)
        dim_prop, dim_value = None, None
    else:
        dim_prop, dim_value = prop_name, raw
    data["dimensions"] = [_dimension(parent_name, dim_prop, dim_value)]
    recalc_text = generate.render_child("CalculationRegister",
                                        "Recalculation", data)
    return (render_parent(parent_name, rules, uuid=uuid, marker=marker),
            recalc_text)


def _slotted(model, rules: dict, kind: str, template: str) -> list:
    text = template_set(paths.TEMPLATES).partials[template]
    return [prop for prop in values.testable(model, kind, rules)
            if _present(text, prop)]


def _domain(model, prop, rules: dict, kind: str) -> list:
    name = DIM_NAME if kind == "Dimension" else RECALC_NAME
    objects = ([{"kind": "CalculationRegister",
                 "name": values.OWNER_TOKEN}]
               if kind == "Dimension" else None)
    return variants._domain(model, kind, name, prop, rules, objects=objects)


def _case_spec(kind: str, case: dict, parent_text: str, recalc_text: str,
               property_name: str, raw, described: str,
               owner: list[dict]) -> dict:
    return {
        "kind": kind, "name": case["name"], "uuid": case["uuid"],
        "marker": case["marker"], "parent_name": case["name"],
        "property": property_name, "value": raw,
        "overrides": [{"owner": owner,
                       "property": property_name.rsplit(".", 1)[-1],
                       "value": raw}],
        "extra_files": {RECALC_PATH: recalc_text},
        "synonym": {"kind": kind, "property": property_name,
                    "value": described, "role": "child"},
        "parent_text": parent_text,
    }


def _variant_specs(model, kind: str, rules: dict,
                   limit: int | None) -> list[dict]:
    result = []
    for prop in _slotted(model, rules, "Recalculation", RECALC_TEMPLATE):
        domain = _domain(model, prop, rules, "Recalculation")
        cap = int(limit if limit is not None
                  else variants.limit_for("Recalculation", prop, rules))
        property_name = "Recalculation.%s" % prop.name
        for raw in domain[:cap]:
            described = values.describe(raw)
            case = identity.variant(kind, property_name, described,
                                    role="child")
            parent_text, recalc_text = render_case(
                case["name"], None, raw, rules, uuid=case["uuid"],
                recalc_prop=prop.name, marker=case["marker"])
            spec = _case_spec(
                kind, case, parent_text, recalc_text, property_name, raw,
                described, [{"tag": "Recalculation", "name": RECALC_NAME}])
            spec["domain_size"] = len(domain)
            result.append(spec)
    for prop in _slotted(model, rules, "Dimension", DIM_TEMPLATE):
        domain = _domain(model, prop, rules, "Dimension")
        cap = int(limit if limit is not None
                  else variants.limit_for("Dimension", prop, rules))
        property_name = "Recalculation.Dimension.%s" % prop.name
        owner = [{"tag": "Recalculation", "name": RECALC_NAME},
                 {"tag": "Dimension", "name": DIM_NAME}]
        for raw in domain[:cap]:
            described = values.describe(raw)
            case = identity.variant(kind, property_name, described,
                                    role="child")
            parent_text, recalc_text = render_case(
                case["name"], prop.name, raw, rules, uuid=case["uuid"],
                marker=case["marker"])
            spec = _case_spec(kind, case, parent_text, recalc_text,
                              property_name, raw, described, owner)
            spec["domain_size"] = len(domain)
            result.append(spec)
    return result


def specs(model, kind: str, rules: dict,
          limit: int | None = None) -> list[dict]:
    """Базовый перерасчёт и варианты свойств перерасчёта и его измерения."""
    if kind != "CalculationRegister":
        return []
    base = identity.variant(kind, "Recalculation", None,
                            role="child-default")
    parent_text, recalc_text = render_case(
        base["name"], None, None, rules, uuid=base["uuid"],
        marker=base["marker"])
    result = [{
        "kind": kind, "name": base["name"], "uuid": base["uuid"],
        "marker": base["marker"], "parent_name": base["name"],
        "property": None, "value": None, "overrides": [],
        "extra_files": {RECALC_PATH: recalc_text},
        "synonym": {"kind": kind, "property": "Recalculation",
                    "value": "default", "role": "child"},
        "parent_text": parent_text,
    }]
    result.extend(_variant_specs(model, kind, rules, limit))
    return result
