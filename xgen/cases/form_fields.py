"""Варианты свойств элементов формы по модели XSD.

Один кейс — один элемент формы, у которого явно задано одно свойство.
Значение, равное `default` из XSD, не печатается платформой, поэтому такой
кейс не отличается от базового и пропускается.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from .. import form_model, identity, versioning
from ..bodies import forms

def _skipped_value(kind: str, prop: str, value: str) -> bool:
    current = versioning.current()
    rules = form_model.profile().get("cases") or {}
    for item in rules.get("absent_values") or []:
        if not versioning.at_least(current, item.get("since")):
            continue
        if item.get("property") != prop or str(item.get("value")) != value:
            continue
        if item.get("kind") in ("*", kind):
            return True
    for item in rules.get("absent_props_legacy") or []:
        if ((kind, prop) == (item.get("kind"), item.get("property"))
                and not versioning.at_least(current, item.get("since"))):
            return True
    return False


STRUCTURAL_KINDS = frozenset({
    "FormAttribute", "FormCommand", "FormParameter",
    "FormCommandSet", "FormEvents",
})


def structural_specs(element: str | None = None) -> list[dict]:
    """Структурные кейсы формы: реквизиты, команды, параметры, события."""
    current = versioning.current()
    result = []
    for item in forms.settings().get("structural_cases") or ():
        kind_name = item["element_kind"]
        if element is not None and kind_name != element:
            continue
        since = item.get("since")
        if since and not versioning.at_least(current, since):
            continue
        case = identity.variant(
            kind_name, item["property"], item["value"],
            role="form-structural")
        result.append({
            "element_kind": kind_name,
            "name": kind_name,
            "uuid": case["uuid"],
            "marker": case["marker"],
            "property": item["property"],
            "property_type": "structural",
            "default": None,
            "value": {"described": item["value"]},
            "structural": item,
            "same_as_default": False,
        })
    return result


def specs(element: str | None = None, limit: int | None = None,
          include_default: bool = False) -> list[dict]:
    form_model.require_complete()
    if element in STRUCTURAL_KINDS:
        return structural_specs(element)
    kinds = [element] if element else list(form_model.kinds())
    result = structural_specs() if element is None else []
    for kind_name in kinds:
        base = identity.variant("Form.%s" % kind_name, None, None,
                                role="element-default")
        result.append({
            "element_kind": kind_name,
            "name": "Элемент1",
            "uuid": base["uuid"],
            "marker": base["marker"],
            "property": None,
            "value": None,
            "same_as_default": False,
        })
        for prop in form_model.properties(kind_name):
            if not form_model.is_testable(prop):
                continue
            domain = form_model.domain(prop)
            if limit is not None:
                domain = domain[:limit]
            for value in domain:
                same = value["described"] == prop.get("default")
                if same and not include_default:
                    continue
                if _skipped_value(kind_name, prop["name"],
                                  str(value["described"])):
                    continue
                case = identity.variant(
                    "Form.%s" % kind_name, prop["name"], value["described"],
                    role="element")
                result.append({
                    "element_kind": kind_name,
                    "name": "Элемент1",
                    "uuid": case["uuid"],
                    "marker": case["marker"],
                    "property": prop["name"],
                    "property_type": prop.get("form"),
                    "default": prop.get("default"),
                    "value": value,
                    "same_as_default": same,
                })
    return result


def render(kind: str, object_name: str, case: dict,
           form_kind: str = "object") -> str:
    """Тело формы с одним элементом и одним явным свойством."""
    import re

    text = forms.base(kind, object_name, form_kind)
    # Каркас `Form_Object` — форма документа с полями Номер/Дата. У других
    # видов таких реквизитов нет, поэтому оставляем пустой ChildItems и
    # добавляем только проверяемый элемент.
    text = re.sub(r"<ChildItems>.*?</ChildItems>",
                  "<ChildItems>\n\t</ChildItems>", text, flags=re.S)
    # `UseAlways/Field` в каркасе — поля документа (RegisterRecords);
    # у других видов их нет.
    text = re.sub(r"\n[ \t]*<UseAlways>.*?</UseAlways>", "", text, flags=re.S)
    if case.get("structural"):
        return forms.apply_structural_case(
            text, case["structural"], kind, object_name)
    value = case.get("value") or {}
    inner = value.get("xml")
    if inner is None and "text" in value:
        inner = escape(str(value["text"]))
    return forms.add_model_element(text, case["element_kind"], case["name"],
                                   case.get("property"), inner)


def count(limit: int | None = None) -> dict:
    rows = {}
    for kind_name in form_model.kinds():
        rows[kind_name] = len(specs(kind_name, limit)) - 1
    return {
        "kinds": len(rows),
        "cases": sum(rows.values()),
        "by_kind": rows,
    }
