"""Генерация расширений конфигурации (CFE) из данных `data/extensions.json`.

Поддерживает корень расширения (`ObjectBelonging=Adopted`, назначения
`Patch`/`Customization`/`AddOn`, `NamePrefix`, `DefaultRoles`, режим
совместимости), заимствованные объекты с собственными детьми, заимствованную
управляемую форму (`BaseForm`, `id >= 1000000`), собственные объекты внутри
расширения и 5 свойств устойчивости 8.5.4 (формат `2.22+`).
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

from .. import children as child_mod
from .. import generate, paths, textio, versioning
from ..errors import GenerateError
from ..model import versions as version_data
from ..render import det_uuid, template_set

PROFILE_PATH = paths.DATA / "extensions.json"


@lru_cache(maxsize=1)
def load_profile() -> dict:
    if not PROFILE_PATH.is_file():
        raise GenerateError("нет профиля расширений: %s" % PROFILE_PATH)
    return json.loads(PROFILE_PATH.read_text(encoding="utf-8"))


def _validate_enum(value: str, enum_name: str, profile: dict) -> str:
    allowed = profile["enums"][enum_name]
    if value not in allowed:
        raise GenerateError(
            "недопустимое значение %s=%r (допустимо: %s)"
            % (enum_name, value, ", ".join(allowed)))
    return value


def _normalize_resilience(resilience: dict | None, profile: dict) -> dict:
    defaults = profile["resilienceDefaults"]
    given = dict(resilience or {})
    missing = dict(defaults["actionOnExtendedConfigurationObjectsMissing"])
    missing.update(given.get("actionOnExtendedConfigurationObjectsMissing") or {})
    for key, val in missing.items():
        _validate_enum(val, "ActionOnExtensionCheckFailure", profile)
    result = {
        "actionOnConfigurationObjectMissing": _validate_enum(
            given.get("actionOnConfigurationObjectMissing",
                      defaults["actionOnConfigurationObjectMissing"]),
            "ActionOnExtensionCheckFailure", profile),
        "actionOnConfigurationExtensionChangeError": _validate_enum(
            given.get("actionOnConfigurationExtensionChangeError",
                      defaults["actionOnConfigurationExtensionChangeError"]),
            "ActionOnExtensionCheckFailure", profile),
        "defaultExtensionPropertyCheckAction": _validate_enum(
            given.get("defaultExtensionPropertyCheckAction",
                      defaults["defaultExtensionPropertyCheckAction"]),
            "ActionOnExtensionCheckFailure", profile),
        "typeReductionByConfigurationExtensionMode": _validate_enum(
            given.get("typeReductionByConfigurationExtensionMode",
                      defaults["typeReductionByConfigurationExtensionMode"]),
            "TypeReductionMode", profile),
        "actionOnExtendedConfigurationObjectsMissing": missing,
    }
    return result


def _read_uuid(path: Path, tag: str, child_name: str | None = None) -> str:
    root = ET.fromstring(path.read_text(encoding="utf-8-sig"))
    for element in root.iter():
        local = element.tag.split("}", 1)[-1]
        if local != tag or "uuid" not in element.attrib:
            continue
        if child_name is None:
            return element.attrib["uuid"]
        for node in element.iter():
            if node.tag.split("}", 1)[-1] == "Name" and node.text == child_name:
                return element.attrib["uuid"]
    raise GenerateError("не найден uuid %s (%s) в %s" % (tag, child_name, path))


def _resolve_base_uuid(kind: str, name: str, base_dir: Path | None,
                       child_kind: str | None = None,
                       child_name: str | None = None) -> str:
    if base_dir is None:
        if child_kind and child_name:
            return det_uuid("%s.%s" % (kind, child_kind),
                            "%s.%s" % (name, child_name), "child")
        return det_uuid(kind, name)
    collection = generate.collection_of(kind)
    if child_kind == "Form" and child_name:
        path = base_dir / collection / name / "Forms" / ("%s.xml" % child_name)
        return _read_uuid(path, "Form")
    path = base_dir / collection / ("%s.xml" % name)
    if child_kind and child_name:
        return _read_uuid(path, child_kind, child_name)
    return _read_uuid(path, kind)


def _render_adopted_children(kind: str, name: str, prefix: str,
                             ext_name: str, profile: dict,
                             xml_version: str, base_dir: Path | None,
                             res: dict, has_resilience: bool,
                             enum_value_name: str, form_name: str,
                             include_form: bool, model) -> tuple[str, list]:
    tpl = template_set(paths.TEMPLATES)
    blocks, extra_files = [], []
    own_cfg = (profile.get("ownChildren") or {}).get(kind) or {}
    if kind == "Enum":
        ev_uuid = _resolve_base_uuid(kind, name, base_dir,
                                     "EnumValue", enum_value_name)
        data = {
            "uuid": det_uuid("Extension.EnumValue",
                             "%s.%s.%s" % (ext_name, name, enum_value_name)),
            "name": enum_value_name,
            "objectBelonging": "Adopted",
            "extendedConfigurationObject": ev_uuid,
            "hasInternalInfo": "EnumValue" in profile["adoptedDefaults"]["emptyInternalInfo"],
            "hasResilience": has_resilience,
            "actionOnConfigurationObjectMissing": res["actionOnConfigurationObjectMissing"],
        }
        blocks.append(tpl.render("AdoptedEnumValue_template.xml",
                                 {"adoptedEnumValue": data}))
    if own_cfg.get("attributeSuffix"):
        attr_name = prefix + own_cfg["attributeSuffix"]
        attr_data = child_mod.child_data("Attribute", attr_name, kind, name)
        attr_data["synonym"] = []
        blocks.append(generate.render_child(kind, "Attribute", attr_data,
                                            xml_version, model=model))
    if own_cfg.get("tabularSectionSuffix"):
        ts_name = prefix + own_cfg["tabularSectionSuffix"]
        ts_data = child_mod.child_data("TabularSection", ts_name, kind, name)
        ts_data["synonym"] = []
        blocks.append(generate.render_child(kind, "TabularSection", ts_data,
                                            xml_version, model=model))
    if kind == "Catalog" and include_form:
        blocks.append("<Form>%s</Form>" % form_name)
        extra_files.extend(_build_adopted_form(
            kind, name, form_name, prefix, ext_name, profile,
            xml_version, base_dir, res, has_resilience))
    if own_cfg.get("commandSuffix"):
        cmd_name = prefix + own_cfg["commandSuffix"]
        cmd_data = child_mod.child_data("Command", cmd_name, kind, name)
        cmd_data["synonym"] = []
        cmd_data["group"] = profile["adoptedDefaults"]["commandGroup"]
        blocks.append(generate.render_child(kind, "Command", cmd_data,
                                            xml_version, model=model))
    return "\n".join(block.strip() for block in blocks), extra_files


def _build_adopted_form(kind: str, name: str, form_name: str, prefix: str,
                        ext_name: str, profile: dict, xml_version: str,
                        base_dir: Path | None, res: dict,
                        has_resilience: bool) -> list[tuple[str, str]]:
    tpl = template_set(paths.TEMPLATES)
    adopted_defaults = profile["adoptedDefaults"]
    base_form_uuid = _resolve_base_uuid(kind, name, base_dir, "Form", form_name)
    collection = generate.collection_of(kind)
    meta_rel = "%s/%s/Forms/%s.xml" % (collection, name, form_name)
    body_rel = "%s/%s/Forms/%s/Ext/Form.xml" % (collection, name, form_name)
    form_data = {
        "xmlVersion": xml_version,
        "uuid": det_uuid("Extension.Form", "%s.%s.%s" % (ext_name, name, form_name)),
        "name": form_name,
        "objectBelonging": "Adopted",
        "extendedConfigurationObject": base_form_uuid,
        "propertyState": {"property": "Form", "state": "Extended"},
        "hasResilience": has_resilience,
        "actionOnConfigurationObjectMissing": res["actionOnConfigurationObjectMissing"],
        "actionOnConfigurationExtensionChangeError": res["actionOnConfigurationExtensionChangeError"],
        "formType": adopted_defaults["formType"],
    }
    bf = adopted_defaults["baseForm"]
    control_name = prefix + bf["addedControlName"]
    body_data = {
        "xmlVersion": xml_version,
        "commandBarName": bf["commandBarName"],
        "controlName": control_name,
        "controlId": bf["addedControlId"],
        "contextMenuName": control_name + bf["contextMenuSuffix"],
        "contextMenuId": bf["contextMenuId"],
        "tooltipName": control_name + bf["tooltipSuffix"],
        "tooltipId": bf["tooltipId"],
    }
    return [
        (meta_rel, tpl.render("AdoptedForm_template.xml", {"adoptedForm": form_data})),
        (body_rel, tpl.render("ExtensionFormBody_template.xml", {"extForm": body_data})),
    ]


def build_extension(dst, *, name: str = "ТестРасширение",
                    prefix: str = "Расш_",
                    purpose: str = "Customization",
                    base_dir: Path | str | None = None,
                    base_objects: list[tuple[str, str]] | None = None,
                    xml_version: str = "2.20",
                    compatibility_mode: str | None = None,
                    keep_mapping_by_ids: bool = True,
                    resilience: dict | None = None,
                    include_own: bool = True,
                    include_form: bool = True,
                    model=None) -> list[Path]:
    """Собрать дерево выгрузки расширения конфигурации (CFE)."""
    profile = load_profile()
    if purpose not in profile["purposes"]:
        raise GenerateError(
            "недопустимое назначение расширения %r (допустимо: %s)"
            % (purpose, ", ".join(profile["purposes"])))
    root = Path(dst)
    base_path = Path(base_dir) if base_dir else None
    res = _normalize_resilience(resilience, profile)
    has_resilience = versioning.at_least(xml_version, profile["resilienceSince"])
    has_caption = versioning.at_least(xml_version, profile["captionSince"])
    if compatibility_mode is None:
        _, compatibility_mode = version_data.compatibility(xml_version)
    default_role = profile["defaultRoleName"]
    role_uuid = det_uuid("Extension.Role", "%s.%s" % (name, default_role))
    adopted_items = (list(base_objects) if base_objects is not None
                     else [(item["kind"], item["name"])
                           for item in profile["baseObjects"]])
    own_items = ([(item["kind"], prefix + item["suffix"])
                  for item in profile["ownObjects"]]
                 if include_own else [])
    child_decls = [("Role", default_role), *adopted_items, *own_items]
    written: list[Path] = []
    tpl = template_set(paths.TEMPLATES)
    with versioning.use(xml_version):
        declarations = generate._declarations(child_decls, xml_version, model)
        ext_data = {
            "xmlVersion": xml_version,
            "uuid": det_uuid("Extension", name),
            "containedObjects": [
                {"classId": cid,
                 "objectId": det_uuid("Extension.ContainedObject",
                                      "%s/%d" % (name, idx))}
                for idx, cid in enumerate(profile["rootClassIds"])
            ],
            "objectBelonging": profile["rootObjectBelonging"],
            "name": name,
            "synonym": [],
            "comment": "",
            "purpose": purpose,
            "hasResilience": has_resilience,
            "actionOnConfigurationObjectMissing": res["actionOnConfigurationObjectMissing"],
            "keepMappingByIds": "true" if keep_mapping_by_ids else "false",
            "defaultExtensionPropertyCheckAction": res["defaultExtensionPropertyCheckAction"],
            "typeReductionByConfigurationExtensionMode": res["typeReductionByConfigurationExtensionMode"],
            "missingActions": res["actionOnExtendedConfigurationObjectsMissing"],
            "namePrefix": prefix,
            "compatibilityMode": compatibility_mode,
            "scriptVariant": profile["adoptedDefaults"]["scriptVariant"],
            "defaultRoles": ["Role.%s" % default_role],
            "hasCaption": has_caption,
            "childObjects": declarations,
        }
        written.append(textio.write_xml(
            root / "Configuration.xml",
            tpl.render("ExtensionConfiguration_template.xml", {"extension": ext_data})))
        written.append(textio.write_xml(
            root / "Roles" / ("%s.xml" % default_role),
            generate.render_object("Role", default_role, uuid=role_uuid,
                                   synonym=[], xml_version=xml_version,
                                   model=model)))
        prop_states = profile["adoptedDefaults"]["propertyStates"]
        empty_ii = set(profile["adoptedDefaults"]["emptyInternalInfo"])
        for kind, obj_name in adopted_items:
            children_xml, extra_files = _render_adopted_children(
                kind, obj_name, prefix, name, profile, xml_version,
                base_path, res, has_resilience,
                profile["defaultEnumValueName"], profile["defaultFormName"],
                include_form, model)
            gtypes = generate.generated_types(kind, obj_name, model=model)
            pstate = ({"property": prop_states[kind], "state": "Extended"}
                      if kind in prop_states else None)
            adopted_data = {
                "xmlVersion": xml_version,
                "kind": kind,
                "uuid": det_uuid("Extension.%s" % kind, "%s.%s" % (name, obj_name)),
                "hasInternalInfo": bool(gtypes or pstate or kind in empty_ii),
                "generatedTypes": gtypes,
                "propertyState": pstate,
                "objectBelonging": "Adopted",
                "name": obj_name,
                "extendedConfigurationObject": _resolve_base_uuid(
                    kind, obj_name, base_path),
                "hasResilience": has_resilience,
                "actionOnConfigurationObjectMissing": res["actionOnConfigurationObjectMissing"],
                "isCommonModule": kind == "CommonModule",
                "module": profile["adoptedDefaults"]["commonModule"],
                "isDocument": kind == "Document",
                "hasChildObjects": bool(children_xml),
                "childObjects": children_xml,
            }
            out_path = root / generate.collection_of(kind) / ("%s.xml" % obj_name)
            written.append(textio.write_xml(
                out_path,
                tpl.render("AdoptedObject_template.xml", {"adopted": adopted_data})))
            for rel, body in extra_files:
                written.append(textio.write_xml(root / rel, body))
        for kind, obj_name in own_items:
            out_path = root / generate.collection_of(kind) / ("%s.xml" % obj_name)
            written.append(textio.write_xml(
                out_path,
                generate.render_object(kind, obj_name, synonym=[],
                                       xml_version=xml_version, model=model)))
    return written
