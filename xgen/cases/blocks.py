"""Пары «блок включён/выключен» (`flagBlocks`).

Для `ChartOfCalculationTypes.StandardTabularSections` это два объекта:
без стандартных ТЧ и с ними. Свойство не скалярное, поэтому вариант
описывается патчем детей, а не `overrides`.
"""

from __future__ import annotations

from .. import defaults, identity


def specs(kind: str, base_name: str, rules: dict) -> list[dict]:
    result = []
    for block in (rules.get("flagBlocks") or {}).get(kind, []):
        property_name = block["property"]
        for flag in (False, True):
            value = "true" if flag else "false"
            case = identity.variant(kind, property_name, value)
            children = None
            if property_name == "StandardTabularSections":
                children = {"standardTabularSections":
                            defaults.standard_tabular_sections(kind)
                            if flag else []}
            result.append({
                "kind": kind,
                "name": case["name"],
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": property_name,
                "value": {"attrs": {}, "inner": value},
                "children": children,
                "synonym": {"kind": kind, "property": property_name,
                            "value": value, "role": "variant"},
            })
    return result
