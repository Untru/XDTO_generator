"""Фильтр XML метаданных по активной XDTO-модели версии.

Шаблоны описывают формат 2.20, а модель платформы — точный набор свойств
своего вида. Лишние теги в `<Properties>` (и вложенных стандартных
реквизитах) платформа старой версии отвергает, поэтому после рендера они
удаляются по именам свойств модели. Форматирование и порядок остальных
строк сохраняются.
"""

from __future__ import annotations

import re

TAG = re.compile(r"<\s*(/?)\s*([A-Za-z_][\w:.-]*)([^<>]*?)(/?)\s*>")

SPECIAL = {
    "StandardAttribute": "StandardAttributeDescription",
    "StandardTabularSection": "StandardTabularSectionDescription",
}


def _local(name: str) -> str:
    return name.split(":")[-1]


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


def filter_model(text: str, model=None) -> str:
    """Убрать из XML свойства, которых нет в XDTO-модели версии."""
    if model is None:
        return text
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
            kind = parent
            if parent == "Properties":
                kind = _local(stack[-2]) if len(stack) > 1 else None
            if kind in SPECIAL or kind == "Properties" or parent == "Properties":
                if parent == "Properties":
                    allowed = _allowed(kind, model) if kind else None
                elif parent in SPECIAL:
                    allowed = _allowed(parent, model)
                else:
                    allowed = None
                if allowed is not None and tag not in allowed:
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
    return "".join(out)
