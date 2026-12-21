"""Предопределённые элементы: `Ext/Predefined.xml`.

Проверяются поля элемента (`name`, `code`, `description`, `isFolder`), как в
`predefined_variants` исходного генератора. Родительский объект обычный;
вариант отличается одним полем предопределённого элемента.
"""

from __future__ import annotations

from .. import identity, values
from ..render import det_uuid


def specs(kind: str, base_name: str, rules: dict) -> list[dict]:
    fields = rules.get("predefinedFields") or {}
    if kind != "Catalog" or not fields:
        return []
    result = []
    for field, domain in fields.items():
        for index, value in enumerate(domain, 1):
            property_name = "Predefined.%s" % field
            described = str(value).lower() if isinstance(value, bool) else str(value)
            case = identity.variant(kind, property_name, described,
                                    role="predefined")
            item = {"name": "UpdateDBCfg", "code": "000000001",
                    "description": "UpdateDBCfg", "isFolder": "false"}
            item[field] = described
            item["id"] = det_uuid("Predefined", "%s:%s:%d"
                                  % (base_name, field, index))
            result.append({
                "kind": kind,
                "name": case["name"],
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": property_name,
                "value": values.text(described),
                "predefined": [item],
                "synonym": {"kind": kind, "property": property_name,
                            "value": described, "role": "predefined"},
            })
    return result
