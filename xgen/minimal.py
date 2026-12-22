"""Минимально загружаемые без контроля (`DESIGNER -NoCheck`).

Отдельный режим от «минимально загружаемых» (проверяемых Конфигуратором):
на каждый вид собирается один «голый» объект — только uuid, Name и те
структурные элементы, без которых XML не разбирается:

* ``<ChildObjects/>`` — видам, где он обязателен по XSD-структуре;
* ``<InternalInfo>`` с ``GeneratedType`` — видам с ролями из дескриптора;
* ``<xr:ThisNode>`` — видам с константой ``thisNode`` (план обмена).

Такую конфигурацию принимает только Конфигуратор с ключом ``-NoCheck``
(начиная с платформы 8.3.20): семантические проверки обязательных частей
пропускаются, но ошибки формата XML остаются.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from . import defaults, defaults_probe, generate, paths, schema, textio, versioning
from .errors import GenerateError
from .model import platform, versions
from .render import det_uuid, template_set

NO_CHECK_SINCE = "8.3.20"
STRUCTURE_XML = "2.20"


def supports_no_check(version: str | None) -> bool:
    """Есть ли ``-NoCheck`` у Конфигуратора выбранной платформы."""
    return bool(version) and (
        platform.version_key(str(version))
        >= platform.version_key(NO_CHECK_SINCE))


@lru_cache(maxsize=None)
def _structure() -> dict:
    path = paths.DATA / "schema" / (STRUCTURE_XML + ".json")
    if not path.is_file():
        raise GenerateError("нет XSD-структуры выгрузки: %s" % path)
    return schema.load(path).get("kinds") or {}


def requirements(kind: str, model=None) -> dict:
    """Что структурно обязательно для «голого» объекта этого вида.

    ``ChildObjects`` определяется по XDTO-модели выбранной платформы
    (``child_object_order``): так новые виды `Queue`/`PaletteColor` из 8.5.4
    не требуют отдельной схемы. Без модели — fallback на XSD 2.20.
    """
    descriptor = generate.descriptor(kind)
    if model is not None:
        children = bool(model.child_object_order(kind))
    else:
        info = _structure().get(kind)
        if info is None:
            raise GenerateError("вид не описан в XSD-структуре: %s" % kind)
        children = bool(info.get("children_required"))
    return {
        "kind": kind,
        "collection": descriptor["collection"],
        "roles": list(descriptor.get("roles") or []),
        "children": children,
        "this_node": defaults.kind_constants(kind).get("thisNode"),
    }


def render_object(kind: str, header: str, model=None) -> str:
    """XML одного минимального объекта с детерминированными UUID."""
    req = requirements(kind, model)
    return defaults_probe.bare_object(
        kind, header, kind, det_uuid(kind, kind),
        with_synonym=False, with_children=req["children"],
        roles=req["roles"], this_node=req["this_node"])


def _write_root(root: Path, objects, model, xml_version: str,
                name: str, compatibility: str | None) -> tuple[str, list]:
    """Configuration.xml и язык по шаблонам с учётом версии формата."""
    declarations = generate._declarations(
        [("Language", generate.DEFAULT_LANGUAGE), *objects],
        xml_version, model)
    compat, extension = versions.compatibility(xml_version)
    if compatibility is not None:
        compat = compatibility
    data = defaults.configuration(
        name=name, child_objects=declarations,
        compatibility_mode=compat,
        extension_compatibility_mode=extension, model=model)
    data["v21"] = versioning.at_least(xml_version, "2.21")
    data["v22"] = versioning.at_least(xml_version, "2.22")
    data["hasExtensionProperties"] = False
    config_text = generate.filter_model(generate.apply_xml_version(
        template_set(paths.TEMPLATES).render(
            "Configuration_template.xml", {"configuration": data}),
        xml_version), model)
    config_path = root / "Configuration.xml"
    textio.write_xml(config_path, config_text)

    language = {
        "uuid": det_uuid("Language", generate.DEFAULT_LANGUAGE),
        "name": generate.DEFAULT_LANGUAGE,
        "synonym": [{"lang": "ru", "content": generate.DEFAULT_LANGUAGE}],
        "languageCode": "ru",
    }
    language_text = generate.filter_model(generate.apply_xml_version(
        template_set(paths.TEMPLATES).render(
            "Language_template.xml", {"language": language}),
        xml_version), model)
    language_path = (root / "Languages"
                     / (generate.DEFAULT_LANGUAGE + ".xml"))
    textio.write_xml(language_path, language_text)
    return config_text, [config_path, language_path]


def build(dst, kinds, *, model=None, version: str | None = None,
          xml_version: str = "2.20", name: str = "Конфигурация",
          compatibility: str | None = None) -> dict:
    """Собрать дерево с одним минимальным объектом на выбранный вид."""
    if model is None:
        from .model import xdto

        model = xdto.XDToModel.from_platform_bin(platform.find(version))
    selected = list(dict.fromkeys(kinds or []))
    if selected == ["Configuration"]:
        selected = []
    entries = []
    objects = []
    for kind in selected:
        req = requirements(kind, model)
        entries.append({
            "kind": kind,
            "collection": req["collection"],
            "children": req["children"],
            "generatedTypes": len(req["roles"]),
            "thisNode": bool(req["this_node"]),
        })
        objects.append((kind, kind))
    root = Path(dst)
    root.mkdir(parents=True, exist_ok=True)
    with versioning.use(xml_version), versioning.use_model(model):
        config_text, written = _write_root(
            root, objects, model, xml_version, name, compatibility)
        header = defaults_probe.header_of(config_text)
        for kind in selected:
            path = (root / generate.collection_of(kind)
                    / (kind + ".xml"))
            textio.write_xml(path, render_object(kind, header, model))
            written.append(path)
    return {
        "schema_version": 1,
        "mode": "minimal-unchecked",
        "objects": len(selected),
        "kinds": selected,
        "entries": entries,
        "version": version or "",
        "xml": xml_version,
        "no_check_since": NO_CHECK_SINCE,
        "files": len(written),
    }
