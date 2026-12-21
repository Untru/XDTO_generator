"""Тела управляемых форм: реквизиты, команды, параметры, элементы.

Каркас берётся из ассета платформы (`data/bodies/forms/Form_Object.xml`),
дополняется фрагментами из `data/forms.json`. Идентификаторы (`id`) —
детерминированные: максимум по документу + 1, поэтому повторная сборка
даёт тот же XML.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache

from .. import paths
from ..errors import XgenError

MAX_ID = re.compile(r'id="(-?\d+)"')


class FormError(XgenError):
    """Тело формы не собрано."""


@lru_cache(maxsize=None)
def settings() -> dict:
    return json.loads((paths.DATA / "forms.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def assets() -> dict:
    return json.loads((paths.DATA / "bodies.json").read_text(encoding="utf-8"))["formAssets"]


def base(kind: str, name: str, form_kind: str = "object") -> str:
    """Каркас формы из ассета: подставлены вид и имя объекта."""
    asset = assets().get(form_kind, assets()["empty"])
    path = paths.BODIES / "forms" / asset
    if not path.is_file():
        raise FormError("нет ассета формы: %s" % path)
    text = path.read_text(encoding="utf-8-sig")
    return text.replace("{{kind}}", kind).replace("{{object.name}}", name)


def max_id(text: str) -> int:
    values = [int(match) for match in MAX_ID.findall(text) if int(match) >= 0]
    return max(values, default=0)


def _insert_before(text: str, anchor: str, fragment: str) -> str:
    index = text.find(anchor)
    if index < 0:
        raise FormError("в форме нет %s" % anchor)
    return text[:index] + fragment + text[index:]


def _ensure_block(text: str, name: str, after: str) -> str:
    if "<%s>" % name in text or "<%s/>" % name in text:
        return text
    close = "</%s>" % after
    if close not in text:
        return _insert_before(text, "</Form>", "\t<%s>\n\t</%s>\n" % (name, name))
    return text.replace(close, close + "\n\t<%s>\n\t</%s>" % (name, name), 1)


def add_attribute(text: str, name: str, type_xml: str | None = None) -> str:
    data = settings()
    fragment = data["attribute"].format(
        name=name, id=max_id(text) + 1, type=type_xml or data["stringType"])
    if "<Attributes>" not in text:
        text = _insert_before(text, "</ChildItems>", "\t<Attributes>\n\t</Attributes>\n")
    return _insert_before(text, "</Attributes>", fragment)


def add_command(text: str, name: str, title: str | None = None) -> str:
    text = _ensure_block(text, "Commands", "Attributes")
    fragment = settings()["command"].format(
        name=name, id=max_id(text) + 1, title=title or name)
    return _insert_before(text, "</Commands>", fragment)


def add_parameter(text: str, name: str, type_xml: str | None = None) -> str:
    text = _ensure_block(text, "Parameters", "Commands")
    fragment = settings()["parameter"].format(
        name=name, type=type_xml or settings()["stringType"])
    return _insert_before(text, "</Parameters>", fragment)


def add_element(text: str, element: str, name: str, data_path: str = "",
                title: str | None = None) -> str:
    templates = settings()["elements"]
    if element not in templates:
        raise FormError("неизвестный элемент формы: %s" % element)
    first = max_id(text) + 1
    fragment = templates[element].format(
        name=name, id=first, id2=first + 1, id3=first + 2,
        dataPath=data_path, title=title or name)
    return _insert_before(text, "</ChildItems>", fragment)


def add_model_element(text: str, element_kind: str, name: str,
                      prop: str | None = None, value_xml: str = "",
                      data_path: str = "Объект") -> str:
    """Элемент любого вида из XSD-модели, с одним явным свойством.

    Свойство ставится сразу после `DataPath` (порядок XSD), без
    `ContextMenu`/`ExtendedTooltip`: их платформа добавит сама.
    """
    from .. import form_model

    first = max_id(text) + 1
    props = {item["name"] for item in form_model.properties(element_kind)}
    body = ""
    if "DataPath" in props and data_path:
        body += "\n\t\t\t<DataPath>%s</DataPath>" % data_path
    if prop:
        if value_xml is None:
            body += "\n\t\t\t<%s/>" % prop
        else:
            body += "\n\t\t\t<%s>%s</%s>" % (prop, value_xml, prop)
    fragment = ('\t<%(kind)s name="%(name)s" id="%(id)d">%(body)s\n'
                "\t</%(kind)s>\n" % {
                    "kind": element_kind, "name": name, "id": first,
                    "body": body})
    if "<ChildItems>" not in text:
        text = _insert_before(text, "</Form>",
                              "\t<ChildItems>\n\t</ChildItems>\n")
    return _insert_before(text, "</ChildItems>", fragment)


def build(kind: str, name: str, *, attributes=(), commands=(), parameters=(),
          elements=(), form_kind: str = "object") -> str:
    """Собрать тело формы: каркас + запрошенные части."""
    text = base(kind, name, form_kind)
    for attribute in attributes:
        text = add_attribute(text, attribute["name"], attribute.get("type"))
    for command in commands:
        text = add_command(text, command["name"], command.get("title"))
    for parameter in parameters:
        text = add_parameter(text, parameter["name"], parameter.get("type"))
    for element in elements:
        text = add_element(text, element["kind"], element["name"],
                           element.get("dataPath", ""), element.get("title"))
    return text


def element_block(text: str, element_kind: str, name: str) -> tuple[int, int]:
    """Границы элемента формы по виду и имени."""
    opening = re.compile(
        r'<%s\b[^>]*\bname="%s"[^>]*?(/?)>'
        % (re.escape(element_kind), re.escape(name)))
    match = opening.search(text)
    if match is None:
        raise FormError("нет элемента формы: %s %s" % (element_kind, name))
    if match.group(1) == "/":
        return match.start(), match.end()
    closing = text.find("</%s>" % element_kind, match.end())
    if closing < 0:
        raise FormError("элемент не закрыт: %s %s" % (element_kind, name))
    return match.start(), closing + len("</%s>" % element_kind)


def set_property(text: str, element_kind: str, name: str, prop: str,
                 value: str) -> str:
    """Поставить свойство элементу формы (заменить или добавить)."""
    start, end = element_block(text, element_kind, name)
    block = text[start:end]
    element = "<%s>%s</%s>" % (prop, value, prop)
    pattern = re.compile(r"<%s\b[^>]*?(?:/>|>.*?</%s>)" % (re.escape(prop),
                                                          re.escape(prop)), re.S)
    if pattern.search(block):
        block = pattern.sub(element, block, count=1)
    elif block.endswith("/>"):
        block = block[:-2].rstrip() + ">\n\t\t\t%s\n\t\t</%s>" % (element,
                                                                 element_kind)
    else:
        closing = "</%s>" % element_kind
        position = block.rfind(closing)
        line_start = block.rfind("\n", 0, position) + 1
        indent = re.match(r"[ \t]*", block[line_start:]).group(0)
        insertion = "%s\t%s\n%s%s" % (indent, element, indent, closing)
        block = block[:position] + insertion + block[position + len(closing):]
    return text[:start] + block + text[end:]


def add_event(text: str, event: str, handler: str | None = None,
              call_type: str = "Before") -> str:
    """Событие формы: блок `Events` создаётся после `AutoCommandBar`."""
    if "<Events>" not in text:
        anchor = "</AutoCommandBar>"
        if anchor in text:
            text = text.replace(anchor, anchor + "\n\t<Events>\n\t</Events>", 1)
        else:
            text = _insert_before(text, "<ChildItems>", "\t<Events>\n\t</Events>\n")
    fragment = settings()["event"].format(
        name=event, callType=call_type, handler=handler or event)
    return _insert_before(text, "</Events>", fragment)


def module_text(form_name: str) -> str:
    return "// FormModule - %s\n" % form_name
