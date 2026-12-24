"""Парная матрица корня конфигурации.

Свойство `Configuration` меняет всю конфигурацию, поэтому одна общая пара
на все свойства невозможна: для каждого свойства строится отдельный каталог
`<case>/left|right`. Внутри обеих сторон один и тот же набор объектов, а
`Configuration.xml` отличается ровно проверяемым свойством. Корневые тела
(`bodies`) задаются файлами `root_files` на обеих сторонах по правилам
`data/pairs/bodies.json`.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from .. import generate, textio, values, versioning
from ..cases import bodies as body_cases
from ..cases import configuration as configuration_cases


CONFIGURATION_LABELS = ("AllowedIncomingShareRequestTypes",)


def _options(objects) -> dict:
    return {(kind, name): {"modules": False, "help": False,
                           "external": kind == "Role"}
            for kind, name in objects}


def _build_side(directory, objects, model, version, xml_version,
                compatibility, files=None) -> None:
    generate.build_configuration(
        directory, objects, name="Конфигурация", model=model,
        version=version, xml_version=xml_version,
        compatibility_mode=compatibility,
        object_options=_options(objects))
    configuration_cases.write_root_files(directory, files)


def _apply_overrides(case_dir: Path, overrides) -> str | None:
    if not overrides:
        return None
    path = case_dir / "right" / "Configuration.xml"
    text = path.read_text(encoding="utf-8-sig")
    try:
        text = values.apply_overrides(text, overrides)
    except values.ValuesError as error:
        return str(error)
    textio.write_xml(path, text)
    return None


def _property_case(case_dir, spec, model, version, xml_version,
                   compatibility) -> dict:
    for side in ("left", "right"):
        _build_side(case_dir / side, list(spec["helpers"]), model, version,
                    xml_version, compatibility)
    error = _apply_overrides(case_dir, spec["overrides"])
    if error:
        return {"name": spec["name"], "property": spec["property"],
                "error": error}
    configuration_cases.write_root_files(
        case_dir / "right", spec.get("root_files"))
    text = (case_dir / "right" / "Configuration.xml").read_text(
        encoding="utf-8-sig")
    left = (case_dir / "left" / "Configuration.xml").read_text(
        encoding="utf-8-sig")
    if text == left:
        return {"name": spec["name"], "property": spec["property"],
                "error": "пустая дельта"}
    return {
        "name": spec["name"],
        "property": spec["property"],
        "value": spec.get("described"),
        "left": (case_dir / "left").relative_to(case_dir.parent).as_posix(),
        "right": (case_dir / "right").relative_to(case_dir.parent).as_posix(),
    }


def _body_case(case_dir, case, objects, model, version, xml_version,
               compatibility) -> dict:
    for side, files in (("left", case.get("left_files") or {}),
                        ("right", case.get("right_files") or {})):
        _build_side(case_dir / side, objects, model, version,
                    xml_version, compatibility, files)
    differing = []
    relatives = set(case.get("left_files") or {}) | set(
        case.get("right_files") or {})
    for relative in sorted(relatives):
        left_path = case_dir / "left" / relative
        right_path = case_dir / "right" / relative
        left_bytes = left_path.read_bytes() if left_path.is_file() else None
        right_bytes = right_path.read_bytes() if right_path.is_file() else None
        if left_bytes != right_bytes:
            differing.append(relative)
    expected = case.get("expected", "changed")
    if expected == "changed" and not differing:
        return {"name": case["name"], "property": case["property"],
                "error": "пустая дельта тела"}
    body = case["body"]
    return {
        "name": case["name"],
        "uuid": case["uuid"],
        "marker": case["marker"],
        "property": case["property"],
        "value": "%s->%s" % (body["left"], body["right"]),
        "expected": expected,
        "body": body,
        "left_files": sorted(case.get("left_files") or {}),
        "right_files": sorted(case.get("right_files") or {}),
        "files": differing,
        "left": (case_dir / "left").relative_to(case_dir.parent).as_posix(),
        "right": (case_dir / "right").relative_to(case_dir.parent).as_posix(),
    }


def _configuration_names(model):
    known_specs = configuration_cases.specs(
        model, limit=1, bodies=False)
    property_names = {spec["property"] for spec in known_specs
                      if spec["property"]}
    body_names = body_cases.properties(model, "Configuration")
    return known_specs[0], property_names, body_names


def supports(model, name: str) -> bool:
    """Поддерживает ли корень это свойство или корневое тело."""
    _, property_names, body_names = _configuration_names(model)
    return name in property_names or name in set(body_names)


def _selected(model, properties):
    base, property_names, body_names = _configuration_names(model)
    requested = list(properties) if properties is not None \
        else list(CONFIGURATION_LABELS)
    body_set = set(body_names)
    unknown = [name for name in requested
               if name not in property_names and name not in body_set]
    if unknown:
        raise configuration_cases.ConfigurationCaseError(
            "неизвестное свойство/тело Configuration: %s"
            % ", ".join(unknown))
    property_wanted = {name for name in requested if name in property_names}
    body_selected = [name for name in requested if name in body_set]
    return base, property_wanted, body_selected, body_names


def _build_document(root: Path, model, *, version: str | None,
                    xml_version: str, limit: int | None,
                    compatibility: str | None, base: dict,
                    property_wanted: set, body_selected: list,
                    excluded_bodies: list | None = None) -> dict:
    specs = configuration_cases.specs(
        model, limit=limit, bodies=False)
    cases = []
    for spec in specs[1:]:
        if spec.get("property") not in property_wanted:
            continue
        case_dir = root / spec["name"]
        cases.append(_property_case(
            case_dir, spec, model, version, xml_version, compatibility))
    if body_selected:
        base_objects = list(base.get("helpers") or [])
        for case in body_cases.pair_cases(model, "Configuration"):
            if case["body"]["property"] not in body_selected:
                continue
            case_dir = root / case["name"]
            cases.append(_body_case(
                case_dir, case, base_objects, model, version,
                xml_version, compatibility))
    excluded = [item for item in cases if item.get("error")]
    excluded.extend({
        "kind": "Configuration",
        "property": "Body." + item["property"],
        "reason": item["reason"],
    } for item in (excluded_bodies or []))
    cases = [item for item in cases if not item.get("error")]
    document = {
        "schema_version": 1,
        "kind": "Configuration",
        "case": "configuration/pair",
        "objects": len(cases),
        "cases": cases,
        "excluded": excluded,
        "base": base["name"],
    }
    (root / "pairs.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return document


def _replace_root(staging: Path, root: Path) -> None:
    """Заменить root подготовленным staging с backup и откатом.

    Переносы — только атомарные переименования в пределах одного тома
    (`Path.rename`), без копирующего fallback `shutil.move`: неполный backup
    не должен заменять оригинал при сбое/нехватке места.
    """
    if not root.exists():
        staging.rename(root)
        return
    backup = Path(tempfile.mkdtemp(
        prefix=root.name + ".old-", dir=str(root.parent)))
    old = backup / "tree"
    try:
        root.rename(old)
    except BaseException:
        shutil.rmtree(backup, ignore_errors=True)
        raise
    try:
        staging.rename(root)
    except BaseException:
        if root.exists():
            shutil.rmtree(root, ignore_errors=True)
        try:
            old.rename(root)
        except BaseException:
            pass
        else:
            shutil.rmtree(backup, ignore_errors=True)
        raise
    shutil.rmtree(backup, ignore_errors=True)


def build(dst, model, *, version: str | None = None,
          xml_version: str = "2.20", limit: int | None = None,
          compatibility: str | None = None,
          properties: list[str] | None = None,
          bodies: bool = False) -> dict:
    root = Path(dst)
    with versioning.use(xml_version), versioning.use_model(model):
        base, property_wanted, body_selected, body_names = _selected(
            model, properties)
        excluded_bodies = []
        if bodies and not body_selected:
            body_selected = list(body_names)
            excluded_bodies = body_cases.excluded(model, "Configuration")
        root.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(
            prefix=root.name + ".tmp-", dir=str(root.parent)))
        try:
            document = _build_document(
                staging, model, version=version, xml_version=xml_version,
                limit=limit, compatibility=compatibility, base=base,
                property_wanted=property_wanted,
                body_selected=body_selected,
                excluded_bodies=excluded_bodies)
            _replace_root(staging, root)
            return document
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
