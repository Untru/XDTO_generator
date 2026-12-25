"""Богатые тела общих макетов по значениям `TemplateType`.

Все XML/HTML/текстовые/двоичные ассеты и реестр типов хранятся в
`data/bodies/templates/`. Для `GraphicalSchema` переиспользуется
`files.flowchart_xml`, для `SpreadsheetDocument` — `files.template_bytes`.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .. import paths, textio
from . import files as body_files
from .files import BodyError

TEMPLATES_ROOT = paths.BODIES / "templates"


@lru_cache(maxsize=None)
def registry() -> dict:
    """Реестр типов макетов из `data/bodies/templates/registry.json`."""
    path = TEMPLATES_ROOT / "registry.json"
    return json.loads(path.read_text(encoding="utf-8"))


def template_types() -> list[str]:
    """Поддерживаемые значения `TemplateType`."""
    return list(registry()["types"])


def states() -> list[str]:
    """Поддерживаемые состояния тел макетов."""
    return list(registry()["states"])


def _encode_asset(path: Path, mode: str) -> bytes:
    if not path.is_file():
        raise BodyError("нет ассета макета: %s" % path)
    if mode == "binary":
        return path.read_bytes()
    text = path.read_text(encoding="utf-8-sig")
    if mode == "xml":
        return textio.encode_xml(text)
    if mode == "html":
        return textio.encode_html(text)
    if mode == "text":
        cleaned = text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
        return textio.BOM + cleaned.replace("\n", "\r\n").encode("utf-8")
    raise BodyError("неизвестный режим кодирования ассета: %s" % mode)


def template_files(template_type: str, state: str = "filled", *,
                   name: str = "Template") -> dict[str, bytes]:
    """Файлы тела макета (`относительный путь -> байты`)."""
    data = registry()
    valid_states = data["states"]
    if state not in valid_states:
        raise BodyError("неизвестное состояние макета: %s" % state)
    if template_type == "SpreadsheetDocument":
        return {"Ext/Template.xml": body_files.template_bytes(state)}
    entry = data["types"].get(template_type)
    if entry is None:
        raise BodyError("нет продюсера макета для TemplateType=%s"
                        % template_type)
    if entry.get("producer") == "flowchart":
        return {entry["path"]: textio.encode_xml(
            body_files.flowchart_xml(name, state))}
    result: dict[str, bytes] = {}
    for item in entry["files"]:
        asset = item["assets"].get(state)
        if not asset:
            raise BodyError("нет ассета %s/%s для %s"
                            % (template_type, state, item["path"]))
        result[item["path"]] = _encode_asset(
            TEMPLATES_ROOT / asset, item["mode"])
    return result
