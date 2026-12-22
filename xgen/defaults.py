"""Платформенные умолчания как данные.

Шаблон (пустышка) не хранит значений платформы. Значения живут здесь:

* `data/defaults/standard/StandardAttribute.json` — общая схема стандартного
  реквизита: порядок свойств и умолчания;
* `data/defaults/standard/<Kind>.json` — отличия конкретного вида (набор
  стандартных реквизитов/ТЧ и их значения);
* `data/defaults/kinds/<Kind>.json` — умолчания свойств самого объекта,
  снятые с платформы загрузкой «голого» объекта (см. `DEFAULTS.md`).

Значение хранится уже в том виде, в каком его пишет платформа (`DontCheck`,
`false`, `Auto`), — никаких преобразований типов на выходе.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from . import paths, versioning
from .render import TemplateError


def load_json(path: Path) -> dict:
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def _camel(name: str) -> str:
    return name[:1].lower() + name[1:]


@lru_cache(maxsize=None)
def overlay(xml_version: str) -> dict:
    """Отличия умолчаний версии: `data/defaults/<xml>/overrides.json`.

    Храним не копию всех дефолтов, а только изменённые виды/свойства.
    Нет файла — используется база 2.20.
    """
    path = paths.DEFAULTS / (xml_version or "2.20") / "overrides.json"
    if not path.is_file():
        return {}
    return load_json(path).get("kinds") or {}


def _overlay_properties(kind: str) -> dict:
    item = overlay(versioning.current()).get(kind) or {}
    result = {}
    for name, value in (item.get("properties") or {}).items():
        result[_camel(name)] = value
    return result


def _overlay_constants(kind: str) -> dict:
    item = overlay(versioning.current()).get(kind) or {}
    return {_camel(name): value
            for name, value in (item.get("constants") or {}).items()}


def _base_property_names(kind: str) -> set[str]:
    path = paths.KINDS / ("%s.json" % kind)
    if not path.is_file():
        return set()
    document = load_json(path)
    return {item["name"] for item in document.get("properties", [])}


def property_available(kind: str, name: str) -> bool:
    """Есть ли свойство в текущем формате, а не только в новой модели.

    Модель читается с последней установленной платформы, поэтому в 2.20
    могли попасть свойства 2.21/2.22. Они перечислены в overlay более
    поздних версий; если в базе 2.20 такого имени нет и в overlay текущей
    версии его ещё нет — свойство недоступно. Обратное тоже верно:
    `removed` в overlay версии убирает свойство из формата.
    """
    current = versioning.current()
    if name in (overlay(current).get(kind, {}).get("removed") or []):
        return False
    if name in _base_property_names(kind):
        return True
    # Свойство могло появиться в любом формате новее текущего; в overlay
    # версии, где оно уже есть, оно доступно и для этой версии.
    present_now = (overlay(current).get(kind, {}).get("properties") or {})
    if name in present_now:
        return True
    for path in sorted(paths.DEFAULTS.glob("*/overrides.json")):
        version = path.parent.name
        if versioning.key(version) <= versioning.key(current):
            continue
        added = overlay(version).get(kind, {}).get("properties") or {}
        if name in added:
            return False
    return True


@lru_cache(maxsize=None)
def standard_attribute_schema() -> dict:
    path = paths.STANDARD / "StandardAttribute.json"
    if not path.is_file():
        raise TemplateError("нет схемы стандартного реквизита: %s" % path)
    return load_json(path)


def standard_attribute(item: dict) -> dict:
    """Стандартный реквизит: общие умолчания + отличия из JSON вида.

    `item` — запись из `defaults/standard/<Kind>.json`:
    `{"name": ..., "FillChecking": ...}`.
    """
    schema = standard_attribute_schema()
    result = {"name": item["name"]}
    for prop in schema["properties"]:
        spec = schema["defaults"][prop]
        result[_camel(prop)] = spec.get("value", "")
    for prop, value in item.items():
        if prop == "name":
            continue
        result[_camel(prop)] = value
    result["synonym"] = item.get("synonym", [])
    return result


@lru_cache(maxsize=None)
def kind_document(kind: str) -> dict:
    """Документ дефолтов вида или пустой словарь, если он ещё не снят."""
    path = paths.STANDARD / ("%s.json" % kind)
    if not path.is_file():
        return {}
    return load_json(path)


def standard_tabular_sections(kind: str) -> list[dict]:
    """Стандартные ТЧ вида с разрешёнными стандартными реквизитами."""
    document = kind_document(kind)
    sections = []
    for section in document.get("standardTabularSections", []):
        sections.append({
            "name": section["name"],
            "synonym": section.get("synonym", []),
            "fillChecking": section.get("fillChecking",
                                        standard_attribute_schema()
                                        ["defaults"]["FillChecking"]["value"]),
            "standardAttributes": [
                standard_attribute(item)
                for item in section.get("standardAttributes", [])
            ],
        })
    return sections


def standard_attributes(kind: str) -> list[dict]:
    """Стандартные реквизиты самого объекта вида."""
    document = kind_document(kind)
    return [standard_attribute(item)
            for item in document.get("standardAttributes", [])]


def object_defaults(kind: str) -> dict:
    """Умолчания свойств объекта, снятые с платформы.

    Пустой словарь — вид ещё не измерен; это `unknown`, а не «умолчаний нет».
    """
    path = paths.KINDS / ("%s.json" % kind)
    if not path.is_file():
        return {}
    return load_json(path).get("properties", {})


def kind_properties(kind: str) -> dict:
    """Скалярные умолчания вида как данные рендера: `camelName -> value`.

    База снята с 8.3.27 (2.20); версия может переопределить отдельные
    свойства в `data/defaults/<xml>/overrides.json`.
    """
    path = paths.KINDS / ("%s.json" % kind)
    result = {}
    if path.is_file():
        document = load_json(path)
        result = {
            _camel(item["name"]): item.get("value", "")
            for item in document.get("properties", [])
            if item.get("form") != "structured"
        }
    result.update(_overlay_properties(kind))
    return result


def kind_constants(kind: str) -> dict:
    """Значения, которых нет среди свойств: `InternalInfo` и подобное.

    Пример — `thisNode` плана обмена: он живёт в `InternalInfo`, а не в
    `<Properties>`, поэтому обычная проба дефолтов его не видит.
    """
    path = paths.KINDS / ("%s.json" % kind)
    result = {}
    if path.is_file():
        document = load_json(path)
        result = {_camel(name): value
                  for name, value in (document.get("constants") or {}).items()}
    result.update(_overlay_constants(kind))
    return result


def _use_purpose(model) -> str:
    """Значение UsePurposes: до 2.9 перечисление звалось иначе."""
    allowed = getattr(model, "enum_values",
                      lambda name: [])( "ApplicationUsePurpose")
    if not allowed or "PlatformApplication" in allowed:
        return "PlatformApplication"
    return "PersonalComputer" if "PersonalComputer" in allowed else allowed[0]


@lru_cache(maxsize=None)
def standard_versions() -> dict:
    """Версионные исключения стандартных реквизитов."""
    path = paths.DEFAULTS / "standard_versions.json"
    if not path.is_file():
        return {}
    return load_json(path)


def configuration_versions() -> dict:
    """Версионные умолчания корня: мобильные функции/разрешения по формату."""
    path = paths.DEFAULTS / "configuration_versions.json"
    if not path.is_file():
        return {"functions": {}, "requiredPermissions": {}}
    return load_json(path)


def configuration(name: str = "Конфигурация", uuid: str | None = None,
                  compatibility_mode: str | None = None,
                  extension_compatibility_mode: str | None = None,
                  default_language: str | None = None,
                  child_objects: str = "", model=None) -> dict:
    """Данные рендера корня конфигурации из `defaults/kinds/Configuration.json`.

    `ObjectId` не хранится: он детерминированно выводится из имени
    конфигурации, поэтому повторная сборка даёт тот же XML. Значения
    совместимости берутся из данных (проба платформы), а не из пустой строки.
    """
    from .render import det_uuid

    path = paths.KINDS / "Configuration.json"
    if not path.is_file():
        raise TemplateError("нет дефолтов Configuration: %s" % path)
    document = load_json(path)
    data = {"name": name, "uuid": uuid or det_uuid("Configuration", name)}
    for item in document["properties"]:
        if item["form"] == "structured":
            continue
        data[_camel(item["name"])] = item.get("value", "")
    data.update(_overlay_properties("Configuration"))
    # Свойства, которых нет в пробе 8.3.27, но которые есть в XDTO/2.21.
    # Пустые значения платформа не принимает, поэтому у них явные умолчания.
    data.setdefault("configurationExtensionPurpose", "Patch")
    data.setdefault("keepMappingToExtendedConfigurationObjectsByIDs", "false")
    data.setdefault("synchronousExtensionAndAddInCallUseMode", "DontUse")
    if compatibility_mode is not None:
        data["compatibilityMode"] = compatibility_mode
    if extension_compatibility_mode is not None:
        data["configurationExtensionCompatibilityMode"] = (
            extension_compatibility_mode)
    if default_language is not None:
        data["defaultLanguage"] = default_language
    data["childObjects"] = child_objects
    data["usePurposes"] = [_use_purpose(model)]
    model_props = ({prop.name for prop in model.properties("Configuration")}
                   if model is not None else set())
    data["legacySynchronousExtension"] = (
        "SynchronousExtensionAndAddInCallUseMode" in model_props
        and "SynchronousPlatformExtensionAndAddInCallUseMode" not in model_props)
    base_functionalities = document.get("mobileFunctionalities", [])
    versions_data = configuration_versions()
    current = versioning.current()
    if current in (versions_data.get("functions") or {}):
        by_name = {item["name"]: item for item in base_functionalities}
        functionalities = [dict(by_name[name])
                           for name in versions_data["functions"][current]
                           if name in by_name]
    else:
        functionalities = base_functionalities
        if model is not None:
            allowed = getattr(model, "enum_values", lambda name: [])(
                "MobileApplicationFunctionalities")
            if allowed:
                allowed_set = set(allowed)
                functionalities = [item for item in functionalities
                                   if item.get("name") in allowed_set]
    data["mobileFunctionalities"] = functionalities
    permission_spec = (versions_data.get("requiredPermissions") or {}
                       ).get(current) or {}
    permissions = list(permission_spec.get("items") or [])
    data["requiredMobileApplicationPermissions"] = permissions
    data["emptyRequiredMobilePermissions"] = not permissions
    style = permission_spec.get("style")
    data["requiredPermissionsPairStyle"] = style == "pair"
    data["requiredPermissionsAppStyle"] = style == "permission"
    data["containedObjects"] = [
        {"classId": item["classId"],
         "objectId": det_uuid("Configuration.ContainedObject",
                              "%s/%d" % (name, index))}
        for index, item in enumerate(document.get("containedObjects", []))
        if not item.get("since") or versioning.at_least(
            current, item["since"])
    ]
    return data
