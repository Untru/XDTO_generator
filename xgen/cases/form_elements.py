"""Свойства элементов формы: вариант меняет одно свойство элемента."""

from __future__ import annotations

from .. import identity
from ..bodies import forms

ELEMENT_NAME = "Элемент1"


def specs(element_kind: str = "InputField", data_path: str = "Объект.Number",
          limit: int | None = None, include_default: bool = False) -> list[dict]:
    """База элемента + варианты по каждому свойству из `data/forms.json`.

    Значение, равное дефолту, платформа не печатает (проверено выгрузкой),
    поэтому такой вариант не отличается от базы и по умолчанию пропускается.
    """
    settings = forms.settings()
    defaults = settings.get("defaults", {}).get(element_kind, {})
    base_marker = identity.marker("Form.%s" % element_kind, role="element-default")
    result = [{
        "element_kind": element_kind,
        "name": ELEMENT_NAME,
        "data_path": data_path,
        "uuid": identity.uuid_of(base_marker),
        "marker": base_marker,
        "property": None,
        "value": None,
        "same_as_default": False,
    }]
    properties = settings.get("properties", {}).get(element_kind, {})
    for prop, domain in properties.items():
        cap = limit if limit is not None else len(domain)
        for value in domain[:cap]:
            same = defaults.get(prop) == value
            if same and not include_default:
                continue
            case = identity.variant("Form.%s" % element_kind, prop, value,
                                    role="element")
            result.append({
                "element_kind": element_kind,
                "name": ELEMENT_NAME,
                "data_path": data_path,
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": prop,
                "value": value,
                "same_as_default": same,
            })
    return result


def render(kind: str, object_name: str, spec: dict) -> str:
    """Форма с одним элементом; вариант меняет одно свойство."""
    text = forms.build(
        kind, object_name,
        elements=[{"kind": spec["element_kind"], "name": spec["name"],
                   "dataPath": spec["data_path"]}])
    if spec["property"]:
        text = forms.set_property(text, spec["element_kind"], spec["name"],
                                  spec["property"], spec["value"])
    return text
