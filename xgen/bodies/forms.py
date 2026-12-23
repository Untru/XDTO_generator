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

from .. import paths, versioning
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
    if kind == "Catalog" and form_kind == "object":
        text = re.sub(
            r"\t<AutoTime>.*?</RepostOnWrite>\n",
            "\t<UseForFoldersAndItems>Items</UseForFoldersAndItems>\n",
            text, count=1, flags=re.S)
        text = re.sub(r"\n\t\t\t<UseAlways>.*?</UseAlways>",
                      "", text, flags=re.S)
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


_TOOLTIP_ONLY = frozenset({
    "ButtonGroup", "ColumnGroup", "CommandBar", "Page", "Pages", "Popup",
    "UsualGroup",
})
_NO_CHILDREN = frozenset({"AutoCommandBar", "ContextMenu"})
_BUTTON_AFTER_DATA_PATH = frozenset({
    "Title", "ToolTipRepresentation", "RepresentationInContextMenu",
    "Shape", "ShapeRepresentation", "PictureLocation",
    "LocationInCommandBar", "CommandUniqueness",
    "OnMainServerUnavalableBehavior", "ButtonImportance",
    "BackPictureEffect", "CardPictureAndTitleAlign", "PictureHeight",
    "ShowAsCard",
})


def _addition_lines(kind: str, name: str, first_id: int,
                    nested: list[tuple[str, str, str, str]],
                    parent_id: int = 0, addition_index: int = 0) -> tuple[list[str], int]:
    lines = ["\t\t\t<%s name=\"%s\" id=\"%d\">" % (kind, name, first_id)]
    if not versioning.at_least(versioning.current(), "2.1"):
        lines.append("\t\t\t\t<Source>")
        lines.append("\t\t\t\t\t<lf:elementId>%d</lf:elementId>" % parent_id)
        lines.append("\t\t\t\t\t<lf:additionId>%d</lf:additionId>"
                     % addition_index)
        lines.append("\t\t\t\t</Source>")
    else:
        lines.append("\t\t\t\t<AdditionSource>")
        lines.append("\t\t\t\t\t<Item>%s</Item>" % nested[0][0])
        lines.append("\t\t\t\t\t<Type>%s</Type>" % nested[0][1])
        lines.append("\t\t\t\t</AdditionSource>")
    lines.append("\t\t\t\t<ContextMenu name=\"%s\" id=\"%d\"/>" % (nested[0][2], first_id + 1))
    lines.append("\t\t\t\t<ExtendedTooltip name=\"%s\" id=\"%d\"/>" % (nested[0][3], first_id + 2))
    lines.append("\t\t\t</%s>" % kind)
    return lines, first_id + 3


def add_model_element(text: str, element_kind: str, name: str,
                      prop: str | None = None, value_xml: str = "",
                      data_path: str = "Объект") -> str:
    """Элемент любого вида из XSD-модели, с одним явным свойством."""
    from .. import form_model

    first = max_id(text) + 1
    model_props = form_model.properties(element_kind)
    props = {item["name"] for item in model_props}
    order = {item["name"]: index
             for index, item in enumerate(model_props)}
    regular = []

    def add_line(tag: str, line: str) -> None:
        rank = order.get(tag, 10 ** 6)
        if element_kind == "Button":
            if tag == "CommandName":
                rank = 900000
            elif tag == "Parameter":
                rank = 900000.5
            elif tag == "DataPath":
                rank = 900001
            elif tag in _BUTTON_AFTER_DATA_PATH:
                rank = 900002 + rank
        elif element_kind == "Table" and tag in ("TitleHeight",
                                                 "TitleLocation"):
            rank = order.get("DataPath", 10 ** 6) - 0.5
        regular.append((rank, len(regular), line))

    if element_kind == "Button" and prop != "Type":
        add_line("Type", "\t\t\t<Type>UsualButton</Type>")
    if element_kind == "Button":
        add_line("CommandName", "\t\t\t<CommandName>0</CommandName>")
        if not versioning.at_least(versioning.current(), "2.1"):
            add_line("Parameter", "\t\t\t<Parameter xsi:nil=\"true\"/>")
    if "DataPath" in props and data_path:
        add_line("DataPath", "\t\t\t<DataPath>%s</DataPath>" % data_path)
    if (element_kind == "Button" and prop == "ButtonImportance"
            and value_xml == "Main"):
        add_line("DefaultButton", "\t\t\t<DefaultButton>true</DefaultButton>")
    if (element_kind == "CheckBoxField" and prop != "CheckBoxType"
            and not versioning.at_least(versioning.current(), "2.21")
            and not (prop == "ThreeState" and value_xml == "true")):
        add_line("CheckBoxType", "\t\t\t<CheckBoxType>Auto</CheckBoxType>")
    if element_kind == "RadioButtonField" and prop != "RadioButtonType":
        add_line("RadioButtonType", "\t\t\t<RadioButtonType>Auto</RadioButtonType>")
    if versioning.at_least(versioning.current(), "2.21"):
        if element_kind == "UsualGroup" and prop == "ControlRepresentation":
            if value_xml == "Picture":
                value_xml = "Button"
        if (element_kind.endswith("Field")
                and prop == "CellHyperlink" and value_xml == "true"):
            add_line("CellHyperlinkRepresentation",
                     "\t\t\t<CellHyperlinkRepresentation>Show"
                     "</CellHyperlinkRepresentation>")
            add_line("CellHyperlinkDisplayVariant",
                     "\t\t\t<CellHyperlinkDisplayVariant>Always"
                     "</CellHyperlinkDisplayVariant>")
        elif (element_kind.endswith("Field")
              and prop == "CellHyperlinkRepresentation"
              and value_xml not in ("", "Auto")):
            if value_xml == "Show":
                add_line("CellHyperlink", "\t\t\t<CellHyperlink>true</CellHyperlink>")
            add_line("CellHyperlinkDisplayVariant",
                     "\t\t\t<CellHyperlinkDisplayVariant>Always"
                     "</CellHyperlinkDisplayVariant>")
    if prop and value_xml != "":
        if value_xml is None:
            line = "\t\t\t<%s/>" % prop
        elif "<" in value_xml:
            from ..xmlwrite import inner_lines

            body = "".join("\n\t\t\t\t" + part
                           for part in inner_lines(value_xml))
            line = "\t\t\t<%s>%s\n\t\t\t</%s>" % (prop, body, prop)
        else:
            line = "\t\t\t<%s>%s</%s>" % (prop, value_xml, prop)
        if (element_kind.endswith("Field")
                and prop == "OnMainServerUnavalableBehavior"
                and versioning.at_least(versioning.current(), "2.21")):
            for _ in range(3):
                add_line(prop, line)
        else:
            add_line(prop, line)
    regular.sort()
    lines = [line for _, _, line in regular]

    next_id = first + 1

    def tooltip() -> None:
        nonlocal next_id
        lines.append("\t\t\t<ExtendedTooltip name=\"%sРасширеннаяПодсказка\" id=\"%d\"/>" % (name, next_id))
        next_id += 1

    if element_kind not in _NO_CHILDREN:
        if element_kind in ("Button",) or element_kind in _TOOLTIP_ONLY:
            tooltip()
        else:
            lines.append("\t\t\t<ContextMenu name=\"%sКонтекстноеМеню\" id=\"%d\"/>" % (name, next_id))
            next_id += 1
            if element_kind == "Table":
                lines.append("\t\t\t<AutoCommandBar name=\"%sКоманднаяПанель\" id=\"%d\"/>" % (name, next_id))
                next_id += 1
            tooltip()
            if element_kind == "Table":
                search, next_id = _addition_lines(
                    "SearchStringAddition", name + "СтрокаПоиска", next_id,
                    [(name, "SearchStringRepresentation",
                      name + "СтрокаПоискаКонтекстноеМеню",
                      name + "СтрокаПоискаРасширеннаяПодсказка")],
                    parent_id=first, addition_index=0)
                lines.extend(search)
                view, next_id = _addition_lines(
                    "ViewStatusAddition", name + "СостояниеПросмотра", next_id,
                    [(name, "ViewStatusRepresentation",
                      name + "СостояниеПросмотраКонтекстноеМеню",
                      name + "СостояниеПросмотраРасширеннаяПодсказка")],
                    parent_id=first, addition_index=1)
                lines.extend(view)
                control, next_id = _addition_lines(
                    "SearchControlAddition", name + "УправлениеПоиском", next_id,
                    [(name, "SearchControl",
                      name + "УправлениеПоискомКонтекстноеМеню",
                      name + "УправлениеПоискомРасширеннаяПодсказка")],
                    parent_id=first, addition_index=2)
                lines.extend(control)
            elif element_kind == "PDFDocumentField":
                view, next_id = _addition_lines(
                    "ViewStatusAddition", name + "СостояниеПросмотра", next_id,
                    [(name, "ViewStatusRepresentation",
                      name + "СостояниеПросмотраКонтекстноеМеню",
                      name + "СостояниеПросмотраРасширеннаяПодсказка")],
                    parent_id=first, addition_index=0)
                lines.extend(view)

    if lines:
        fragment = ("\t\t<%(kind)s name=\"%(name)s\" id=\"%(id)d\">\n%(body)s\n"
                    "\t\t</%(kind)s>\n" % {
                        "kind": element_kind, "name": name, "id": first,
                        "body": "\n".join(lines)})
    else:
        fragment = ("\t\t<%(kind)s name=\"%(name)s\" id=\"%(id)d\"/>\n"
                    % {"kind": element_kind, "name": name, "id": first})
    if "<ChildItems>" not in text:
        text = _insert_before(text, "\t</Form>",
                              "\t<ChildItems>\n\t</ChildItems>\n")
    return _insert_before(text, "\t</ChildItems>", fragment)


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
