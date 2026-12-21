"""Запись значения в XML: свойства объекта и свойства детей.

Здесь только позиционная правка текста; что именно писать — решает `values`.
Каждая правка обязана найти элемент: «тихое» добавление свойства запрещено.
"""

from __future__ import annotations

import re

from .errors import ValuesError

TAG_RE = re.compile(r"<[^>]+>")


def inner_lines(inner: str) -> list[str]:
    """Разложить XML-фрагмент по строкам: элемент с текстом — одной строкой.

    Фрагменты собираются в коде и в JSON в разном виде (иногда в одну
    строку). Платформа всегда выносит дочерние элементы на отдельные
    строки, поэтому разметку задаём здесь, а не в каждом фрагменте.
    """
    items = []
    position = 0
    for match in TAG_RE.finditer(inner):
        chunk = inner[position:match.start()]
        if chunk.strip():
            items.append(("text", chunk.strip()))
        tag = match.group(0)
        if tag.startswith("</"):
            items.append(("close", tag))
        elif tag.endswith("/>"):
            items.append(("self", tag))
        else:
            items.append(("open", tag))
        position = match.end()
    tail = inner[position:]
    if tail.strip():
        items.append(("text", tail.strip()))

    lines, depth, index = [], 0, 0
    while index < len(items):
        kind, value = items[index]
        if kind == "text":
            if lines:
                lines[-1] += value
            index += 1
            continue
        if kind == "close":
            depth = max(0, depth - 1)
            lines.append("\t" * depth + value)
        elif kind == "self":
            lines.append("\t" * depth + value)
        elif (index + 2 < len(items) and items[index + 1][0] == "text"
                and items[index + 2][0] == "close"):
            lines.append("\t" * depth + value
                         + items[index + 1][1] + items[index + 2][1])
            index += 3
            continue
        else:
            lines.append("\t" * depth + value)
            depth += 1
        index += 1
    return lines


def element(name: str, value: dict, indent: str = "") -> str:
    """Элемент свойства; вложенный XML — на отдельных строках, как у платформы.

    `indent` — отступ самого элемента в шаблоне: дочерние строки получают
    на таб больше, иначе побайтовое сравнение с выгрузкой расходится.
    """
    attrs = "".join(' %s="%s"' % (key, val)
                    for key, val in value.get("attrs", {}).items())
    inner = value.get("inner", "")
    if not inner:
        return "<%s%s/>" % (name, attrs)
    if "<" in inner:
        lines = inner_lines(inner)
        if lines:
            body = "".join("\n%s\t%s" % (indent, line) for line in lines)
            return "<%s%s>%s\n%s</%s>" % (name, attrs, body, indent, name)
    return "<%s%s>%s</%s>" % (name, attrs, inner, name)


def block(text: str, tag: str):
    start = re.search(r"<%s\b" % tag, text)
    if start is None:
        return None, None
    end = re.search(r"</%s>" % tag, text[start.end():])
    if end is None:
        return None, None
    return start.start(), start.end() + end.end()


def write_in_properties(text: str, prop: str, value: dict) -> str:
    """Заменить свойство внутри первого блока `<Properties>`."""
    begin, end = block(text, "Properties")
    if begin is None:
        begin, end = 0, len(text)
    body = text[begin:end]
    # Приоритет — непрефиксованный элемент объекта; `xr:` только если своего
    # элемента нет. Иначе `QuickChoice` попадёт внутрь `<xr:StandardAttribute>`,
    # где лежит одноимённое свойство другого типа.
    if re.search(r"<(?!xr:)%s\b" % re.escape(prop), body):
        prefix = ""
    elif re.search(r"<xr:%s\b" % re.escape(prop), body):
        prefix = "xr:"
    else:
        raise ValuesError("свойства нет в шаблоне: %s" % prop)
    pattern = re.compile(
        r"<%s%s\b[^>]*?(?:/>|>.*?</%s%s>)"
        % (re.escape(prefix), re.escape(prop), re.escape(prefix), re.escape(prop)),
        re.S)
    match = pattern.search(body)
    if not match:
        raise ValuesError("свойства нет в шаблоне: %s" % prop)
    # Отступ берём из полного текста: `body` может начинаться посреди
    # строки (правка свойства ребёнка внутри `write_in_child`).
    absolute = begin + match.start()
    line_start = text.rfind("\n", 0, absolute) + 1
    indent = text[line_start:absolute]
    if indent.strip():
        indent = ""
    changed = text[:begin] + pattern.sub(
        lambda found: element(prefix + prop, value, indent),
        body, count=1) + text[end:]
    # Смена типа реквизита тянет значение заполнения (см. `sync_fill_value`).
    return sync_fill_value(changed)


def blocks(text: str, tag: str):
    return [(match.start(), match.end()) for match in re.finditer(
        r"<%s\b[^>]*?(?:/>|>.*?</%s>)" % (tag, tag), text, re.S)]


def named_block(text: str, tag: str, name: str):
    for begin, end in blocks(text, tag):
        if re.search(r"<Name>%s</Name>" % re.escape(name), text[begin:end]):
            return begin, end
    return None, None


CHILD_PATTERNS = {
    "standardTabularSection":
        r'<xr:StandardTabularSection name="%s">.*?</xr:StandardTabularSection>',
    "standard":
        r'<xr:StandardAttribute name="%s">.*?</xr:StandardAttribute>',
}


def write_in_child(text: str, path, prop: str, value: dict) -> str:
    """Правка свойства ребёнка по пути `[{"tag","name"}, ...]`."""
    begin, end = 0, len(text)
    for step in path:
        key = next((name for name in CHILD_PATTERNS if name in step), None)
        if key:
            match = re.search(CHILD_PATTERNS[key] % re.escape(step["name"]),
                              text[begin:end], re.S)
            if not match:
                raise ValuesError("нет ребёнка: %s" % step["name"])
            begin, end = begin + match.start(), begin + match.end()
            continue
        found_begin, found_end = named_block(text[begin:end], step["tag"],
                                             step["name"])
        if found_begin is None:
            raise ValuesError("нет ребёнка: %s %s" % (step["tag"], step["name"]))
        begin, end = begin + found_begin, begin + found_end
    return (text[:begin] + write_in_properties(text[begin:end], prop, value)
            + text[end:])


TYPE_BLOCK_RE = re.compile(r"<Type>(.*?)</Type>", re.S)
STRING_FILL_RE = re.compile(
    r'<(?P<prefix>\w+:)?FillValue xsi:type="xs:string"\s*/>')


def sync_fill_value(text: str) -> str:
    """Пустое `FillValue` — типизированное только у строкового реквизита.

    Платформа хранит пустое значение строкой (`xsi:type="xs:string"`), а для
    остальных типов — `xsi:nil="true"`. Правка `Type` не трогает `FillValue`,
    поэтому тип значения выравниваем здесь.
    """
    block = TYPE_BLOCK_RE.search(text)
    if block is None or "xs:string" in block.group(1):
        return text
    return STRING_FILL_RE.sub(
        lambda found: "<%sFillValue xsi:nil=\"true\"/>"
        % (found.group("prefix") or ""), text)


def apply_overrides(text: str, overrides) -> str:
    """Применить правки; каждая обязана лечь в XML, иначе — ошибка."""
    for override in overrides or []:
        if override.get("owner"):
            text = write_in_child(text, override["owner"],
                                  override["property"], override["value"])
        else:
            text = write_in_properties(text, override["property"],
                                       override["value"])
    return sync_fill_value(text)
