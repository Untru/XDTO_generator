"""Генерация расширений конфигурации (CFE) из данных `data/extensions.json`.

Поддерживает корень расширения (`ObjectBelonging=Adopted`, назначения
`Patch`/`Customization`/`AddOn`, `NamePrefix`, `DefaultRoles`, режим
совместимости), заимствованные объекты с собственными и заимствованными детьми,
переопределения свойств (`PropertyState`), предопределённые элементы
(`Ext/Predefined.xml`), заимствованную управляемую форму (`BaseForm`,
`id >= 1000000`) с перехватчиками событий (`Before`/`After`/`Override`/
`ChangeAndValidate`), собственные объекты и 5 свойств устойчивости 8.5.4
(формат `2.22+`).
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


def matrix_kinds(xml_version: str = "2.22") -> list[str]:
    """Все заимствуемые корневые виды, доступные в указанном формате XML."""
    return [item["kind"] for item in load_profile()["matrixKinds"]
            if versioning.at_least(xml_version, item["minVersion"])]


def resilience_variants() -> list[dict]:
    """Полное перечисление вариантов свойств устойчивости 8.5.4."""
    return list(load_profile()["resilienceVariants"])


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
    for val in missing.values():
        _validate_enum(val, "ActionOnExtensionCheckFailure", profile)
    return {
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


def _render_adopted_child(kind: str, name: str, spec: dict, ext_name: str,
                          base_dir: Path | None, res: dict,
                          has_resilience: bool, profile: dict, tpl) -> str:
    ckind, cname = spec["childKind"], spec["name"]
    defaults = profile["adoptedDefaults"]
    gtypes = []
    if ckind == "TabularSection":
        for cat in ("TabularSection", "TabularSectionRow"):
            gtypes.append({
                "name": "%s%s.%s.%s" % (kind, cat, name, cname),
                "category": cat,
                "typeId": det_uuid("Extension.%sType" % cat,
                                   "%s.%s.%s" % (ext_name, name, cname)),
                "valueId": det_uuid("Extension.%sVal" % cat,
                                    "%s.%s.%s" % (ext_name, name, cname)),
            })
    data = {
        "childKind": ckind,
        "uuid": det_uuid("Extension.%s.%s" % (kind, ckind),
                         "%s.%s.%s" % (ext_name, name, cname)),
        "hasGeneratedTypes": bool(gtypes),
        "emptyInternalInfo": not gtypes,
        "generatedTypes": gtypes,
        "objectBelonging": "Adopted",
        "name": cname,
        "extendedConfigurationObject": _resolve_base_uuid(
            kind, name, base_dir, ckind, cname),
        "hasResilience": has_resilience,
        "actionOnConfigurationObjectMissing": res["actionOnConfigurationObjectMissing"],
        "hasType": "stringLength" in spec,
        "typeName": defaults["childStringType"],
        "allowedLength": defaults["childAllowedLength"],
        "stringLength": spec.get("stringLength", "10"),
        "emptyChildObjects": ckind == "TabularSection",
    }
    return tpl.render("AdoptedChild_template.xml", {"adoptedChild": data})


def _render_predefined(kind: str, name: str, ext_name: str, xml_version: str,
                       spec: dict, tpl) -> tuple[str, str]:
    rel = "%s/%s/Ext/Predefined.xml" % (generate.collection_of(kind), name)
    items = [{
        "id": det_uuid("Extension.Predefined",
                       "%s.%s.%s" % (ext_name, name, item["name"])),
        **item,
    } for item in spec["items"]]
    body = tpl.render("AdoptedPredefined_template.xml", {
        "predef": {
            "xsiType": spec["xsiType"],
            "xmlVersion": xml_version,
            "items": items,
        }
    })
    return rel, body


def _render_adopted_children(kind: str, name: str, prefix: str,
                             ext_name: str, profile: dict,
                             xml_version: str, base_dir: Path | None,
                             res: dict, has_resilience: bool,
                             enum_value_name: str, form_name: str,
                             include_form: bool, model,
                             *, adopted_children: list[dict] | None = None,
                             form_call_type: str | None = None,
                             predefined: dict | None = None,
                             include_own_children: bool = True) -> tuple[str, list]:
    tpl = template_set(paths.TEMPLATES)
    blocks, extra_files = [], []
    own_cfg = ((profile.get("ownChildren") or {}).get(kind) or {}
               if include_own_children else {})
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
    for cspec in adopted_children or ():
        blocks.append(_render_adopted_child(
            kind, name, cspec, ext_name, base_dir, res, has_resilience,
            profile, tpl))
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
            xml_version, base_dir, res, has_resilience,
            call_type=form_call_type))
    if own_cfg.get("commandSuffix"):
        cmd_name = prefix + own_cfg["commandSuffix"]
        cmd_data = child_mod.child_data("Command", cmd_name, kind, name)
        cmd_data["synonym"] = []
        cmd_data["group"] = profile["adoptedDefaults"]["commandGroup"]
        blocks.append(generate.render_child(kind, "Command", cmd_data,
                                            xml_version, model=model))
    if predefined:
        extra_files.append(_render_predefined(
            kind, name, ext_name, xml_version, predefined, tpl))
    return "\n".join(block.strip() for block in blocks), extra_files


def _build_adopted_form(kind: str, name: str, form_name: str, prefix: str,
                        ext_name: str, profile: dict, xml_version: str,
                        base_dir: Path | None, res: dict,
                        has_resilience: bool,
                        *, call_type: str | None = None) -> list[tuple[str, str]]:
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
    form_events, element_events = [], []
    control_base = bf["addedControlName"]
    if call_type is not None:
        _validate_enum(call_type, "HandlerCallType", profile)
        control_base = bf["inputControlName"]
        ev_cfg = profile["matrixFormEvents"]
        form_events = [
            {"name": e["name"], "callType": call_type,
             "handler": prefix + e["handlerSuffix"]}
            for e in ev_cfg["form"]
        ]
        element_events = [
            {"name": e["name"], "callType": call_type,
             "handler": prefix + e["handlerSuffix"]}
            for e in ev_cfg["element"]
        ]
    control_name = prefix + control_base
    body_data = {
        "xmlVersion": xml_version,
        "commandBarName": bf["commandBarName"],
        "hasFormEvents": bool(form_events),
        "formEvents": form_events,
        "hasElementEvents": bool(element_events),
        "noElementEvents": not element_events,
        "elementEvents": element_events,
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
                    include_own_children: bool = True,
                    include_form: bool = True,
                    property_overrides: dict[str, list[dict]] | None = None,
                    adopted_children: dict[str, list[dict]] | None = None,
                    predefined_items: dict[str, dict] | None = None,
                    form_call_type: str | None = None,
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
    defaults = profile["adoptedDefaults"]
    prop_states_map = defaults["propertyStates"]
    omitted_states = set(defaults.get("omittedPropertyStates") or ())
    empty_ii_kinds = set(defaults["emptyInternalInfo"])
    this_node_kinds = set(defaults.get("thisNodeKinds") or ())
    change_err_kinds = set(defaults.get("changeErrorKinds") or ())
    child_obj_kinds = set(defaults.get("childObjectsKinds") or ())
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
            "scriptVariant": defaults["scriptVariant"],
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
        for kind, obj_name in adopted_items:
            children_xml, extra_files = _render_adopted_children(
                kind, obj_name, prefix, name, profile, xml_version,
                base_path, res, has_resilience,
                profile["defaultEnumValueName"], profile["defaultFormName"],
                include_form, model,
                adopted_children=(adopted_children or {}).get(kind),
                form_call_type=form_call_type,
                predefined=(predefined_items or {}).get(kind),
                include_own_children=include_own_children)
            gtypes = generate.generated_types(kind, obj_name, model=model)
            pstates = ([{"property": prop_states_map[kind], "state": "Extended"}]
                       if kind in prop_states_map else [])
            overrides = []
            for item in (property_overrides or {}).get(kind) or ():
                overrides.append({"tag": item["property"], "value": item["value"]})
                state = item.get("state")
                if state and state not in omitted_states:
                    pstates.append({"property": item["property"], "state": state})
            if (predefined_items or {}).get(kind):
                pstates.append({"property": "Predefined", "state": "Extended"})
            this_node = (det_uuid("Extension.ThisNode", "%s.%s" % (name, obj_name))
                         if kind in this_node_kinds else "")
            has_ii_content = bool(gtypes or pstates or this_node)
            is_empty_ii = not has_ii_content and kind in empty_ii_kinds
            adopted_data = {
                "xmlVersion": xml_version,
                "kind": kind,
                "uuid": det_uuid("Extension.%s" % kind, "%s.%s" % (name, obj_name)),
                "hasInternalInfoContent": has_ii_content,
                "emptyInternalInfo": is_empty_ii,
                "thisNode": this_node,
                "generatedTypes": gtypes,
                "propertyStates": pstates,
                "objectBelonging": "Adopted",
                "name": obj_name,
                "extendedConfigurationObject": _resolve_base_uuid(
                    kind, obj_name, base_path),
                "hasResilience": has_resilience,
                "actionOnConfigurationObjectMissing": res["actionOnConfigurationObjectMissing"],
                "isCommonModule": kind == "CommonModule",
                "module": defaults["commonModule"],
                "templateType": defaults["templateType"] if kind == "CommonTemplate" else "",
                "hasChangeError": has_resilience and kind in change_err_kinds,
                "actionOnConfigurationExtensionChangeError": res["actionOnConfigurationExtensionChangeError"],
                "isSubsystem": kind == "Subsystem",
                "propertyOverrides": overrides,
                "isDocument": kind == "Document",
                "hasChildObjects": bool(children_xml),
                "emptyChildObjects": not children_xml and kind in child_obj_kinds,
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


def build_extension_matrix(dst, *, name: str = "ТестМатрица",
                           prefix: str = "ТР_",
                           purpose: str = "Customization",
                           base_dir: Path | str | None = None,
                           xml_version: str = "2.22",
                           model=None) -> list[Path]:
    """Собрать полную матрицу расширений: все виды, PropertyState, события, 8.5.4."""
    profile = load_profile()
    root = Path(dst)
    kinds = matrix_kinds(xml_version)
    all_objects = [(k, "Баз%s" % k) for k in kinds]
    written: list[Path] = []
    manifest: dict = {
        "xml_version": xml_version,
        "kinds": kinds,
        "variants": [],
    }
    # 1. Все заимствуемые виды + переопределения + дети + предопределённые + BaseForm события.
    all_dir = root / "all_kinds"
    files = build_extension(
        all_dir, name=name, prefix=prefix, purpose=purpose,
        base_dir=base_dir, xml_version=xml_version,
        base_objects=all_objects, include_own=False,
        include_own_children=False, include_form=True,
        property_overrides=profile["matrixPropertyOverrides"],
        adopted_children=profile["matrixAdoptedChildren"],
        predefined_items=profile["matrixPredefined"],
        form_call_type="Before", model=model)
    written.extend(files)
    manifest["variants"].append({"id": "all_kinds", "files": len(files)})
    # 2. Все состояния PropertyState на Catalog (CodeLength/DescriptionLength).
    pstates = profile["matrixPropertyStateValues"].get(xml_version, ["Checked", "Extended", "Notify"])
    for state in pstates:
        vdir = root / ("property_state_%s" % state)
        overrides = {"Catalog": [
            {"property": "CodeLength", "value": "15", "state": state},
            {"property": "DescriptionLength", "value": "50", "state": state},
        ]}
        vfiles = build_extension(
            vdir, name=name, prefix=prefix, purpose=purpose,
            base_dir=base_dir, xml_version=xml_version,
            base_objects=[("Catalog", "БазCatalog")],
            include_own=False, include_own_children=False,
            include_form=False, property_overrides=overrides, model=model)
        written.extend(vfiles)
        manifest["variants"].append({"id": vdir.name, "propertyState": state, "files": len(vfiles)})
    # 3. Все callType перехватчиков событий BaseForm.
    for ct in profile["enums"]["HandlerCallType"]:
        vdir = root / ("form_events_%s" % ct)
        vfiles = build_extension(
            vdir, name=name, prefix=prefix, purpose=purpose,
            base_dir=base_dir, xml_version=xml_version,
            base_objects=[("Catalog", "БазCatalog")],
            include_own=False, include_own_children=False,
            include_form=True, form_call_type=ct, model=model)
        written.extend(vfiles)
        manifest["variants"].append({"id": vdir.name, "callType": ct, "files": len(vfiles)})
    # 4. Полное перечисление 5 свойств устойчивости 8.5.4 (только 2.22+).
    if versioning.at_least(xml_version, profile["resilienceSince"]):
        for rspec in profile["resilienceVariants"]:
            vdir = root / rspec["id"]
            vfiles = build_extension(
                vdir, name=name, prefix=prefix, purpose=purpose,
                base_dir=base_dir, xml_version=xml_version,
                base_objects=[("CommonForm", "БазCommonForm"), ("CommonTemplate", "БазCommonTemplate")],
                include_own=False, include_own_children=False,
                include_form=False, resilience=rspec, model=model)
            written.extend(vfiles)
            manifest["variants"].append({"id": rspec["id"], "files": len(vfiles)})
    manifest_path = root / "matrix_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    written.append(manifest_path)
    return written
