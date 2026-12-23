"""Варианты свойств элементов формы по модели XSD.

Один кейс — один элемент формы, у которого явно задано одно свойство.
Значение, равное `default` из XSD, не печатается платформой, поэтому такой
кейс не отличается от базового и пропускается.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from .. import form_model, identity, versioning
from ..bodies import forms

# В 2.21 платформа нормализует эти значения к отсутствию свойства (или к
# другому значению), поэтому отдельный кейс с таким XML не переживает
# импорт/экспорт: (вид элемента, свойство, значение).
_ABSENT_VALUES_221 = {
    ("*", "CurrentRowUse", "Auto"),
    ("ViewStatusAddition", "HorizontalLocation", "Auto"),
    ("SpreadSheetDocumentField", "DrawingSelectionShowMode", "Auto"),
    ("InputField", "ChoiceFoldersAndItems", "Auto"),
    ("InputField", "AutoChoiceIncomplete", "auto"),
    ("InputField", "QuickChoice", "auto"),
    ("InputField", "MultipleValuePictureShape", "Square"),
    ("Table", "RowActionsShowType", "ShowAlways"),
    ("*", "EditMode", "Auto"),
}


_ABSENT_PROPS_LEGACY = (
    ("Table", "RefreshRequest", "2.6"),
    ("FormattedDocumentField", "AutoMaxHeight", "2.2"),
    ("Table", "HeightControlVariant", "2.4"),
)


def _skipped_value(kind: str, prop: str, value: str) -> bool:
    current = versioning.current()
    if not versioning.at_least(current, "2.6"):
        for item_kind, item_prop, since in _ABSENT_PROPS_LEGACY:
            if (kind, prop) == (item_kind, item_prop) and not (
                    versioning.at_least(current, since)):
                return True
    if not versioning.at_least(current, "2.21"):
        return False
    return ((kind, prop, value) in _ABSENT_VALUES_221
            or ("*", prop, value) in _ABSENT_VALUES_221)


def specs(element: str | None = None, limit: int | None = None,
          include_default: bool = False) -> list[dict]:
    kinds = [element] if element else list(form_model.kinds())
    result = []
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
