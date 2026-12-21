"""Варианты стандартных реквизитов и стандартных табличных частей.

В исходной матрице это самая большая группа: 4 422 из 8 094 вариантов —
свойства стандартных реквизитов (`StandardAttributes.<имя>.<свойство>`).
Правило то же: базовый объект уже содержит стандартные реквизиты из
`data/defaults/standard`, вариант меняет ровно одно свойство по пути
`[{"standard": true, "name": …}]`.

Шаблонная часть — `<Вид>StandardAttribute_template.xml`: только свойства,
у которых там есть слот (`_present`).
"""

from __future__ import annotations

import re

from .. import defaults, generate, identity, paths, values
from ..render import template_set


def partial(parent_kind: str, child: str) -> str:
    """Текст partial-шаблона ребёнка или пустая строка."""
    name = "%s%s_template.xml" % (parent_kind, child)
    return template_set(paths.TEMPLATES).partials.get(name, "")


def present_in(text: str, prop) -> bool:
    if not text:
        return False
    if re.search(r"<(?:xr:)?%s\b" % re.escape(prop.name), text):
        return True
    key = r"\{\{\{?\s*\w+\.%s\s*\}\}\}?" % re.escape(values.camel(prop.name))
    return re.search(key, text) is not None


def attribute_variants(model, kind: str, base_name: str, rules: dict,
                       limit: int | None = None) -> list[dict]:
    """По варианту на каждое значение свойства каждого стандартного реквизита."""
    from . import variants as base

    names = [item["name"] for item in generate.standard_attributes(kind)]
    text = partial(kind, "StandardAttribute")
    if not names or not text:
        return []
    excluded = set((rules.get("standardAttributePropertyExclusions")
                    or {}).get(kind, []))
    props = [prop for prop in values.testable(
        model, "StandardAttributeDescription", rules)
        if prop.name not in excluded and present_in(text, prop)]
    if not props:
        return []
    cap = int(limit or rules.get("maxValuesPerProperty") or 6)
    result = []
    for standard in names:
        for prop in props:
            domain = base._domain(model, kind, base_name, prop, rules)[:cap]
            for raw in domain:
                style_type = None
                value = raw
                if isinstance(raw, tuple):
                    style_type, value = raw
                described = values.describe(value)
                property_name = "StandardAttributes.%s.%s" % (standard,
                                                              prop.name)
                case = identity.variant(kind, property_name, described,
                                        role="standard")
                result.append({
                    "kind": kind,
                    "name": case["name"],
                    "uuid": case["uuid"],
                    "marker": case["marker"],
                    "property": property_name,
                    "value": value,
                    "type": style_type,
                    "overrides": [{
                        "owner": [{"standard": True, "name": standard}],
                        "property": prop.name,
                        "value": value,
                    }],
                    "children": base._minimal_children(kind, case["name"],
                                                       rules) or None,
                    "synonym": {"kind": kind, "property": property_name,
                                "value": described, "role": "standard"},
                })
    return result


def tabular_section_variants(model, kind: str, base_name: str, rules: dict,
                             limit: int | None = None) -> list[dict]:
    """Свойства стандартных ТЧ (план счетов, план видов расчёта)."""
    from . import variants as base

    sections = defaults.standard_tabular_sections(kind)
    if not sections:
        return []
    # Свойства берём из шаблона стандартного реквизита: секции рендерятся
    # общим partial'ом, и тегов свойств в тексте секции может не быть.
    text = partial(kind, "StandardAttribute")
    if not text:
        return []
    cap = int(limit or rules.get("maxValuesPerProperty") or 6)
    result = []
    props = [prop for prop in values.testable(
        model, "StandardAttributeDescription", rules)
        if present_in(text, prop)]
    for section in sections:
        names = [item["name"] for item in section.get("standardAttributes", [])]
        for name in names:
            for prop in props:
                domain = base._domain(model, kind, base_name, prop, rules)[:cap]
                for raw in domain:
                    style_type = None
                    value = raw
                    if isinstance(raw, tuple):
                        style_type, value = raw
                    described = values.describe(value)
                    property_name = (
                        "StandardTabularSections.%s.StandardAttributes.%s.%s"
                        % (section["name"], name, prop.name))
                    case = identity.variant(kind, property_name, described,
                                            role="standard")
                    result.append({
                        "kind": kind,
                        "name": case["name"],
                        "uuid": case["uuid"],
                        "marker": case["marker"],
                        "property": property_name,
                        "value": value,
                        "type": style_type,
                        "overrides": [{
                            "owner": [
                                {"standardTabularSection": True,
                                 "name": section["name"]},
                                {"standard": True, "name": name},
                            ],
                            "property": prop.name,
                            "value": value,
                        }],
                        "children": base._minimal_children(kind, case["name"],
                                                           rules) or None,
                        "synonym": {"kind": kind, "property": property_name,
                                    "value": described, "role": "standard"},
                    })
    return result
