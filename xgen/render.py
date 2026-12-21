"""Мини-рендерер XML-шаблонов метаданных 1С.

Синтаксис:

    {{path}}                       скаляр, экранируется как XML
    {{{path}}}                     готовый XML-фрагмент, без экранирования
    {{#each path}}...{{/each}}     повтор блока (внутри доступен `this`)
    {{#if path}}...{{/if}}         блок, только если значение непустое
    {{> Partial.xml}}              вставка фрагмента

Правила, без которых рендер не совпадёт с выгрузкой платформы:

* директивы занимают отдельную строку и в результат не попадают;
* фрагмент (`{{> ...}}`) выравнивается по отступу места вставки;
* текущий элемент `{{#each}}` привязывается к корневому имени фрагмента;
* XML-комментарии шаблона в результат не переносятся;
* пустые строки выкидываются;
* `<Tag>...</Tag>` без содержимого схлопывается в `<Tag/>`.

Режим `omit_empty` (для пустышек) добавляет правило цели: если элемент
состоял **только** из подстановки, а значение пустое, элемент не пишется
вовсе. Структурные элементы шаблона (`<xr:LinkByType/>`) это не затрагивает:
у них нет подстановки.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path

COMMENT_RE = re.compile(r"(?s)<!--.*?-->")
INCLUDE_RE = re.compile(r"^([ \t]*)\{\{>\s*([\w.\-]+)\s*\}\}[ \t]*$")
OPEN_RE = re.compile(r"^[ \t]*\{\{#(each|if)\s+([\w.]+)\s*\}\}[ \t]*$")
END_RE = re.compile(r"^[ \t]*\{\{/(each|if)\}\}[ \t]*$")
RAW_RE = re.compile(r"\{\{\{\s*([\w.]+)\s*\}\}\}")
SCALAR_RE = re.compile(r"(?<!\{)\{\{\s*([\w.]+)\s*\}\}(?!\})")
ROOT_RE = re.compile(r"\{\{(\w+)\.")
EMPTY_TAG_RE = re.compile(r"<([\w:]+)([^<>]*)>[ \t\r\n]*</\1>")

# Элемент, в котором единственное содержимое — подстановка (в т.ч. внутри строки).
ONLY_SCALAR_ELEMENT_RE = re.compile(
    r"<([\w:]+)((?:\s[^<>]*?)?)>\s*\{\{\s*([\w.]+)\s*\}\}\s*</\1>"
)

# Служебная метка «блок не дал содержимого». В текст результата не попадает.
EMPTY = "\x00EMPTY\x00"
EMPTY_BLOCK_RE = re.compile(
    r"[ \t]*<([\w:]+)([^<>]*)>[ \t\r\n]*" + re.escape(EMPTY) + r"[ \t\r\n]*</\1>"
)

# Пространство имён детерминированных UUID. Значение совпадает с v2-генератором
# (`Core/template_render.py`), чтобы сборка того же объекта давала тот же XML.
UUID_NAMESPACE = uuid.UUID("1c7b4f3a-5f2e-4a0b-9f3d-8f1c2b6e5a41")

_SETS: dict[str, "TemplateSet"] = {}


class TemplateError(ValueError):
    """Ошибка в шаблоне или в данных рендера."""


def det_uuid(kind: str, name: str, role: str = "") -> str:
    """UUID, детерминированный от kind + name + role."""
    return str(uuid.uuid5(UUID_NAMESPACE, "|".join((kind, name, role))))


def escape(value) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def lookup(ctx: dict, path: str, strict: bool = False):
    """Значение по пути `a.b.c`; `this` — текущий элемент `{{#each}}`."""
    if path == "this":
        return ctx.get("this", "")
    parts = path.split(".")
    current = ctx
    if parts[0] == "this":
        current = ctx.get("this", {})
        parts = parts[1:]
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            if strict:
                raise TemplateError("нет значения: %s" % path)
            return ""
    return current


class TemplateSet:
    """Шаблоны из каталога (файлы в `assets/` в набор не попадают)."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.partials: dict[str, str] = {}
        self.origin: dict[str, Path] = {}
        for path in sorted(self.root.rglob("*.xml")):
            if "assets" in (part.lower() for part in path.parts):
                continue
            name = path.name
            if name in self.partials:
                raise TemplateError(
                    "дубль имени шаблона: %s и %s" % (self.origin[name], path)
                )
            self.partials[name] = COMMENT_RE.sub("", path.read_text(encoding="utf-8"))
            self.origin[name] = path

    def render(self, name: str, data: dict, *, omit_empty: bool = False,
               strict: bool = False) -> str:
        if name not in self.partials:
            raise TemplateError("шаблон не найден: %s" % name)
        lines = self.partials[name].splitlines(keepends=True)
        out = self._lines(lines, dict(data), omit_empty, strict)
        text = "".join(out)
        if omit_empty:
            text = self._drop_empty_blocks(text)
        text = EMPTY_TAG_RE.sub(r"<\1\2/>", text)
        kept = [line.rstrip() for line in text.splitlines() if line.strip()]
        return "\n".join(kept) + "\n"

    # -- внутреннее -----------------------------------------------------

    def _lines(self, lines, ctx, omit_empty, strict):
        out = []
        i = 0
        while i < len(lines):
            line = lines[i]
            opened = OPEN_RE.match(line)
            if opened:
                kind, path = opened.group(1), opened.group(2)
                end = self._find_end(lines, i + 1)
                body = lines[i + 1:end]
                value = lookup(ctx, path, strict)
                produced = False
                if kind == "each":
                    for item in value or []:
                        sub = dict(ctx)
                        sub["this"] = item
                        chunk = self._lines(body, sub, omit_empty, strict)
                        produced = produced or self._has_text(chunk)
                        out.extend(chunk)
                elif value:
                    chunk = self._lines(body, ctx, omit_empty, strict)
                    produced = produced or self._has_text(chunk)
                    out.extend(chunk)
                if omit_empty and not produced:
                    out.append(EMPTY + "\n")
                i = end + 1
                continue
            if END_RE.match(line):
                raise TemplateError("лишний закрывающий тег: %s" % line.strip())
            included = INCLUDE_RE.match(line)
            if included:
                out.extend(self._include(included.group(2), ctx, included.group(1),
                                         omit_empty, strict))
                i += 1
                continue
            if omit_empty:
                line = self._drop_empty_elements(line, ctx, strict)
                if not line.strip():
                    i += 1
                    continue
            out.append(self._substitute(line, ctx, strict))
            i += 1
        return out

    def _include(self, name, ctx, indent, omit_empty, strict):
        if name not in self.partials:
            raise TemplateError("фрагмент не найден: %s" % name)
        text = self.partials[name]
        root = ROOT_RE.search(text)
        sub = dict(ctx)
        if root:
            sub[root.group(1)] = ctx.get("this", {})
        rendered = self._lines(text.splitlines(keepends=True), sub, omit_empty, strict)
        # Строка шаблона может после подстановки содержать несколько строк
        # (многострочный фрагмент). Разворачиваем в отдельные строки, иначе
        # отступ места вставки получит только первая из них.
        body = "".join(rendered)
        if not body.endswith("\n"):
            body += "\n"
        lines = body.splitlines()
        if not indent:
            return [line + "\n" for line in lines]
        return [indent + line + "\n" for line in lines]

    def _find_end(self, lines, start):
        depth = 1
        for i in range(start, len(lines)):
            if OPEN_RE.match(lines[i]):
                depth += 1
            elif END_RE.match(lines[i]):
                depth -= 1
                if depth == 0:
                    return i
        raise TemplateError("не закрыт блок {{#each}}/{{#if}}")

    @staticmethod
    def _has_text(chunk) -> bool:
        return any(line.strip() and line.strip() != EMPTY for line in chunk)

    @staticmethod
    def _drop_empty_elements(line, ctx, strict):
        """Убрать элементы, содержимое которых — пустая подстановка."""

        def replace(match):
            if lookup(ctx, match.group(3), strict) in ("", None):
                return ""
            return match.group(0)

        return ONLY_SCALAR_ELEMENT_RE.sub(replace, line)

    @staticmethod
    def _drop_empty_blocks(text: str) -> str:
        previous = None
        while previous != text:
            previous = text
            text = EMPTY_BLOCK_RE.sub("", text)
        return text

    @staticmethod
    def _substitute(line, ctx, strict):
        indent = line[:len(line) - len(line.lstrip())]

        def raw(match):
            value = lookup(ctx, match.group(1), strict)
            parts = str(value).splitlines() or [""]
            if len(parts) == 1:
                return parts[0]
            return ("\n" + indent).join([parts[0]] + parts[1:])

        line = RAW_RE.sub(raw, line)
        return SCALAR_RE.sub(lambda m: escape(lookup(ctx, m.group(1), strict)), line)


def template_set(root: Path) -> TemplateSet:
    """Набор шаблонов, читается один раз за процесс."""
    key = str(Path(root).resolve())
    cached = _SETS.get(key)
    if cached is None:
        cached = TemplateSet(root)
        _SETS[key] = cached
    return cached
