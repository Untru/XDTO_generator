"""Фильтр XML метаданных по активной XDTO-модели версии.

Шаблоны описывают формат 2.20, а модель платформы — точный набор свойств
своего вида. Лишние теги в `<Properties>` (и вложенных стандартных
реквизитах) платформа старой версии отвергает, поэтому после рендера они
удаляются по именам свойств модели. Форматирование и порядок остальных
строк сохраняются.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from . import paths, versioning

TAG = re.compile(r"<\s*(/?)\s*([A-Za-z_][\w:.-]*)([^<>]*?)(/?)\s*>")

SPECIAL = {
    "StandardAttribute": "StandardAttributeDescription",
    "StandardTabularSection": "StandardTabularSectionDescription",
}

# Свойства реквизита, которые платформа пишет только если их знает сам
# вид-владелец (иначе игнорирует и при выгрузке убирает). Так, в 2.5 у
# `Attribute` уже есть `DataHistory`, но у `ChartOfCharacteristicTypes`
# его ещё нет.
PARENT_GATED = {"DataHistory"}


def _local(name: str) -> str:
    return name.split(":")[-1]


def parent_property_allowed(model, parent_kind: str | None,
                            owner: str | None, name: str) -> bool:
    """Можно ли свойство ребёнка по правилам вида-владельца."""
    if name not in PARENT_GATED or owner != "Attribute":
        return True
    if not parent_kind or parent_kind == owner:
        return True
    props = {prop.name for prop in model.properties(parent_kind)}
    return not props or name in props


def _allowed(kind: str, model) -> set | None:
    props = model.properties(SPECIAL.get(kind, kind))
    if not props:
        return None
    result = {prop.name for prop in props}
    if kind == "StandardAttribute":
        result.add("name")
    elif kind not in SPECIAL and "Name" not in result:
        return None
    return result


USE_PURPOSE_RENAMES = (
    ("MobilePlatformApplication", "MobileDevice"),
    ("PlatformApplication", "PersonalComputer"),
)


def _enum_compat(text: str, model) -> str:
    """Старые значения перечислений в готовом XML (2.0–2.9)."""
    allowed = set(getattr(model, "enum_values",
                          lambda name: [])("ApplicationUsePurpose"))
    if not allowed:
        return text
    for new, old in USE_PURPOSE_RENAMES:
        if new not in allowed and old in allowed:
            text = text.replace(">%s</v8:Value>" % new,
                                ">%s</v8:Value>" % old)
    return text


@lru_cache(maxsize=None)
def _property_orders(xml_version: str) -> dict:
    path = paths.DATA / "kinds" / "property_order" / (xml_version + ".json")
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("orders") or {}


def _reorder_properties(text: str, order: list[str]) -> str:
    """Переставить прямые дочерние элементы первого <Properties>."""
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines)
                  if line.strip() == "<Properties>"), None)
    if start is None:
        return text
    indent = lines[start][:len(lines[start]) - len(lines[start].lstrip())]
    child_prefix = indent + "\t"
    end = start + 1
    while end < len(lines) and lines[end].strip() != "</Properties>":
        end += 1
    if end >= len(lines):
        return text
    blocks = []
    current = []
    tag_re = re.compile(r"^" + re.escape(child_prefix)
                        + r"<([A-Za-z0-9_:]+)")
    for line in lines[start + 1:end]:
        match = tag_re.match(line)
        if match:
            if current:
                blocks.append(current)
            current = [(match.group(1).split(":")[-1], line)]
        elif current:
            current[-1] = (current[-1][0], current[-1][1] + line)
    if current:
        blocks.append(current)
    if not blocks:
        return text
    indexed = {}
    positional = []
    for index, block in enumerate(blocks):
        tag = block[0][0]
        body = "".join(piece for _, piece in block)
        if tag in order:
            indexed[tag] = body
        else:
            positional.append(body)
    ordered = [indexed[name] for name in order if name in indexed]
    # Неизвестные элементы сохраняем в исходном порядке после известных.
    body = "".join(ordered + positional)
    return "".join(lines[:start + 1]) + body + "".join(lines[end:])


def filter_model(text: str, model=None, kind: str | None = None) -> str:
    """Убрать из XML свойства, которых нет в XDTO-модели версии."""
    if model is None:
        return text
    requested_kind = kind
    text = _enum_compat(text, model)
    out, stack, skip = [], [], 0
    for line in text.splitlines(keepends=True):
        tags = list(TAG.finditer(line))
        if not tags:
            if skip == 0:
                out.append(line)
            continue
        if skip > 0:
            for match in tags:
                closing, _, _, selfclose = match.groups()
                if closing:
                    skip -= 1
                elif not selfclose:
                    skip += 1
            continue
        closing, name, _, selfclose = tags[0].groups()
        suppress = False
        if not closing:
            tag = _local(name)
            parent = _local(stack[-1]) if stack else None
            owner = parent
            if parent == "Properties":
                owner = _local(stack[-2]) if len(stack) > 1 else None
            if owner in SPECIAL or owner == "Properties" or parent == "Properties":
                if parent == "Properties":
                    allowed = _allowed(owner, model) if owner else None
                elif parent in SPECIAL:
                    allowed = _allowed(parent, model)
                else:
                    allowed = None
                if allowed is not None and tag not in allowed:
                    suppress = True
                elif allowed is not None and tag in PARENT_GATED:
                    top_kind = next(
                        (_local(name) for name in stack
                         if _local(name) != "MetaDataObject"), None)
                    # Гейт только для прямых реквизитов вида: у реквизита ТЧ
                    # DataHistory остаётся независимо от вида-владельца.
                    direct = (len(stack) >= 4
                              and _local(stack[-4]) == top_kind)
                    if direct and not parent_property_allowed(
                            model, top_kind, owner, tag):
                        suppress = True
        if suppress:
            depth = 0
            for match in tags:
                closing, _, _, selfclose = match.groups()
                if closing:
                    depth -= 1
                elif not selfclose:
                    depth += 1
            skip = max(0, depth)
            continue
        out.append(line)
        for match in tags:
            closing, name, _, selfclose = match.groups()
            tag = _local(name)
            if closing:
                for index in range(len(stack) - 1, -1, -1):
                    if _local(stack[index]) == tag:
                        del stack[index:]
                        break
            elif not selfclose:
                stack.append(name)
    result = "".join(out)
    if requested_kind:
        order = _property_orders(versioning.current()).get(requested_kind)
        if order:
            result = _reorder_properties(result, order)
    return result
