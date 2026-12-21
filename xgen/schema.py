"""Схема XML-выгрузки (designer XSD) как данные.

`namespace-forest` содержит официальные XSD платформы по версиям формата
(`schemas/designer/2.10 … 2.21`). Из них берётся то, чего XDTO не даёт:

* порядок элементов внутри `<Properties>` и `<ChildObjects>`;
* какие элементы обязательны (`minOccurs`), какие необязательны;
* обязателен ли `<InternalInfo>` (через базовый тип `MDObjectBase`).

Модуль только читает XSD и строит компактный JSON: во время генерации
внешние файлы не нужны (`GOAL.md` §2).
"""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path

XS = "{http://www.w3.org/2001/XMLSchema}"


class SchemaError(ValueError):
    """XSD не читается или не похож на схему MDClasses."""


def _local(value: str) -> str:
    return (value or "").split(":")[-1]


def _sequence(complex_type) -> tuple[list[dict], str | None]:
    """Элементы последовательности и базовый тип (если есть extension)."""
    base = None
    sequence = complex_type.find(XS + "sequence")
    if sequence is None:
        extension = complex_type.find(XS + "complexContent/" + XS + "extension")
        if extension is not None:
            base = _local(extension.get("base"))
            sequence = extension.find(XS + "sequence")
    elements = []
    for element in sequence if sequence is not None else []:
        elements.append({
            "name": element.get("name"),
            "type": _local(element.get("type")),
            "min": int(element.get("minOccurs", "1")),
            "max": element.get("maxOccurs", "1"),
        })
    return elements, base


def parse(path: Path, version: str = "") -> dict:
    root = ET.parse(path).getroot()
    types = {}
    for complex_type in root.findall(XS + "complexType"):
        name = complex_type.get("name")
        if not name:
            continue
        elements, base = _sequence(complex_type)
        types[name] = {"base": base, "elements": elements}

    kinds = {}
    for name, info in types.items():
        properties = next((item for item in info["elements"]
                           if item["name"] == "Properties"), None)
        children = next((item for item in info["elements"]
                         if item["name"] == "ChildObjects"), None)
        if properties is None and children is None:
            continue
        kinds[name] = {
            "properties": properties["type"] if properties else None,
            "children": children["type"] if children else None,
            "properties_required": bool(properties and properties["min"] >= 1),
            "children_required": bool(children and children["min"] >= 1),
        }
    if not kinds:
        raise SchemaError("в %s не найдено ни одного вида метаданных" % path)
    return {
        "schema_version": 1,
        "xml_version": version,
        "source": {
            "file": Path(path).name,
            "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        },
        "types": types,
        "kinds": kinds,
    }


def element_order(document: dict, type_name: str) -> list[str]:
    return [item["name"] for item in document["types"].get(type_name, {})
            .get("elements", [])]


def kind_property_order(document: dict, kind: str) -> list[str]:
    info = document["kinds"].get(kind)
    if not info or not info["properties"]:
        return []
    return element_order(document, info["properties"])


def kind_child_order(document: dict, kind: str) -> list[str]:
    info = document["kinds"].get(kind)
    if not info or not info["children"]:
        return []
    return element_order(document, info["children"])


def _chain(document: dict, kind: str) -> list[str]:
    seen, current = [], kind
    while current and current not in seen:
        seen.append(current)
        current = document["types"].get(current, {}).get("base")
    return seen


def internal_info_required(document: dict, kind: str) -> bool:
    """Обязателен ли `<InternalInfo>` — по базовому типу цепочки наследования."""
    for name in _chain(document, kind):
        for item in document["types"].get(name, {}).get("elements", []):
            if item["name"] == "InternalInfo":
                return item["min"] >= 1
    return False


def load(path: Path) -> dict:
    import json

    return json.loads(Path(path).read_text(encoding="utf-8"))


TAG = re.compile(r"<(/?)([\w:]+)([^<>]*?)(/?)>")
INCLUDE_LINE = re.compile(r"^\s*\{\{>\s*([\w.\-]+)\s*\}\}\s*$")


def expand(text: str, partials: dict, depth: int = 0) -> str:
    """Развернуть `{{> partial}}`, чтобы увидеть элементы из фрагментов."""
    if depth > 8:
        return text
    out = []
    for line in text.splitlines():
        match = INCLUDE_LINE.match(line)
        if match and match.group(1) in partials:
            out.append(expand(partials[match.group(1)], partials, depth + 1))
        else:
            out.append(line)
    return "\n".join(out)


def template_property_order(text: str) -> list[str]:
    """Имена элементов первого уровня внутри `<Properties>` шаблона."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return _scan_properties(text)
    for element in root.iter():
        if element.tag.split("}")[-1] == "Properties":
            return [child.tag.split("}")[-1] for child in element]
    return []


def _scan_properties(text: str) -> list[str]:
    names, inside, depth = [], False, 0
    for line in text.splitlines():
        if not inside:
            if re.match(r"\s*<Properties(\s[^<>]*)?>", line):
                inside, depth = True, 1
            continue
        for match in TAG.finditer(line):
            closing, name, _attrs, selfclosing = match.groups()
            name = name.split(":")[-1]
            if closing:
                depth -= 1
                if depth == 0:
                    inside = False
                    break
                continue
            if depth == 1:
                names.append(name)
            if not selfclosing:
                depth += 1
    return names


EXTERNAL_PROPERTY = "ExternalProperty"
# Элементы, которые платформа пишет только для расширений: в обычной
# конфигурации их нет, отсутствие — не дефект шаблона.
CONDITIONAL = {"ObjectBelonging", "ExtendedConfigurationObject"}


def required_property_order(document: dict, kind: str) -> list[dict]:
    """Элементы `<Properties>`, которые обязаны быть в обычной конфигурации."""
    info = document["kinds"].get(kind) or {}
    if not info.get("properties"):
        return []
    elements = document["types"].get(info["properties"], {}).get("elements", [])
    return [item for item in elements
            if item["type"] != EXTERNAL_PROPERTY
            and item["name"] not in CONDITIONAL]


def platform_order(kinds_dir, kind: str) -> list[str]:
    """Порядок свойств из выгрузки платформы (`defaults/kinds/<Kind>.json`).

    Файл считается истиной только с `authoritative: true`: так помечает
    результат проба. JSON, собранный из шаблона, — не истина.
    """
    import json

    if kinds_dir is None:
        return []
    path = Path(kinds_dir) / ("%s.json" % kind)
    if not path.is_file():
        return []
    document = json.loads(path.read_text(encoding="utf-8"))
    if not document.get("authoritative"):
        return []
    return [item["name"] for item in document.get("properties", [])]


def compare_templates(document: dict, templates, kinds_dir=None) -> list[dict]:
    """Сравнение шаблонов с порядком.

    Истина — выгрузка платформы (`kinds_dir`). XSD используется только как
    подсказка для видов, у которых пробы ещё нет: XSD расходится с выгрузкой
    (проверено на Subsystem, WebSocketClient, ChartOfAccounts), поэтому
    подсказка не является ошибкой.
    """
    from .render import TemplateSet

    partials = TemplateSet(templates).partials
    results = []
    for kind in sorted(document["kinds"]):
        matches = list(Path(templates).rglob("%s_template.xml" % kind))
        if not matches:
            continue
        text = expand(matches[0].read_text(encoding="utf-8"), partials)
        actual = template_property_order(text)

        exported = platform_order(kinds_dir, kind)
        if exported:
            known = [name for name in actual if name in set(exported)]
            expected = [name for name in exported if name in set(actual)]
            if known != expected:
                results.append({
                    "level": "error",
                    "source": "platform",
                    "kind": kind,
                    "file": matches[0].name,
                    "actual": known,
                    "expected": expected,
                })
            continue

        expected = [item["name"] for item in required_property_order(document, kind)]
        if not expected:
            continue
        known = [name for name in actual if name in set(expected)]
        sorted_known = sorted(known, key=lambda name: expected.index(name))
        if known != sorted_known:
            results.append({
                "level": "hint",
                "source": "xsd",
                "kind": kind,
                "file": matches[0].name,
                "actual": known,
                "expected": sorted_known,
            })
        required = [item["name"] for item in required_property_order(document, kind)
                    if item["min"] >= 1]
        missing = [name for name in required if name not in actual]
        if missing:
            results.append({
                "level": "hint",
                "source": "xsd",
                "kind": kind,
                "file": matches[0].name,
                "missing": missing,
            })
    return results
