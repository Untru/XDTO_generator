"""Варианты корня конфигурации: одна отдельная конфигурация на свойство.

Для видов-объектов варианты живут в одной конфигурации. Для `Configuration`
так нельзя: свойства корня меняют всю конфигурацию. Поэтому каждый вариант —
свой каталог; для ссылочных свойств в него добавляются минимальные объекты-
адресаты (формы, хранилища, роли, стиль, состав плана обмена).
"""

from __future__ import annotations

import json
from pathlib import Path

from .. import identity, paths, textio, values, versioning
from ..errors import XgenError
from . import variants

# Свойства-ссылки на объекты в минимальной конфигурации не удовлетворить:
# в наборе только Configuration и Language. Для них создаётся пустое
# состояние; списки значений (URL, разрешения, функциональности) заполняются
# ниже.
REFERENCE_TYPES = frozenset({"MDObjectRef", "MDListType", "FieldList",
                             "RequiredPermissions", "UsedFunctionality"})

FORMS = (("CommonForm", "ОбщаяФорма_UpdateDBCfg"),
         ("CommonForm", "ОбщаяФорма2_UpdateDBCfg"))
CONTENT = (("Catalog", "Справочник_UpdateDBCfg"),
           ("Catalog", "Справочник2_UpdateDBCfg"),
           ("Document", "Документ_UpdateDBCfg"),
           ("Document", "Документ2_UpdateDBCfg"))
STORAGE = (("SettingsStorage", "ХранилищеНастроек_Конфигурация"),)
ROLES = (("Role", "Роль_Конфигурация"), ("Role", "Роль2_Конфигурация"))
STYLE = (("Style", "Стиль_Конфигурация"),)
COMMON_TEMPLATES = (("CommonTemplate", "Макет_Конфигурация"),)
CONSTANTS = (("Constant", "Константа_Конфигурация"),
             ("Constant", "Константа2_Конфигурация"))
INTERFACES = (("Interface", "Интерфейс_Конфигурация"),)
STORAGE_PROPERTIES = frozenset({
    "CommonSettingsStorage", "ReportsUserSettingsStorage",
    "ReportsVariantsStorage", "FormDataSettingsStorage",
    "DynamicListsUserSettingsStorage", "URLExternalDataStorage",
})
ROLE_PROPERTIES = frozenset({
    "DefaultRoles", "StandaloneConfigurationRestrictionRoles",
})
ALL_HELPERS = tuple(dict.fromkeys(
    FORMS + CONTENT + STORAGE + ROLES + STYLE
    + COMMON_TEMPLATES + CONSTANTS + INTERFACES))

EXPECTED = {
    "Content": "stored_external",
    "RequiredMobileApplicationPermissions": "input_only",
    "DatabaseTablespacesUseMode": "dropped",
    "DefaultConstantsForm": "stored_in_section_header",
    "DefaultConstantForm": "stored_in_section_header",
}
EXTENSION_ONLY = frozenset({
    "ConfigurationExtensionPurpose",
    "KeepMappingToExtendedConfigurationObjectsByIDs",
    "SynchronousExtensionAndAddInCallUseMode",
    "DefaultConstantForm",
})


def _expected(prop) -> str:
    return EXPECTED.get(prop.name, "stored")


def _root_fields() -> dict:
    path = paths.DATA / "root_fields.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("fields") or {}




class ConfigurationCaseError(XgenError):
    """Вариант корня не собрался."""


def _markup(inner: str) -> dict:
    return {"attrs": {}, "inner": inner}


def _ref_items(kind: str, names) -> str:
    return "".join(
        '<xr:Item xsi:type="xr:MDObjectRef">%s.%s</xr:Item>' % (kind, name)
        for name in names)


def _form_states(model, prop, rules: dict) -> list[dict]:
    """Пусто и формы-адресаты: в наборе есть минимальные CommonForm."""
    ctx = variants.context("Configuration", "Конфигурация", rules)
    domain = list(values.domains(model, prop, ctx))
    result = []
    for value in domain[:3]:
        result.append({"value": value, "described": values.describe(value)})
    return result or [{"value": _markup(""), "described": "empty"}]


def _content_states(limit: int | None = None) -> list[dict]:
    """Состав автономной конфигурации — внешнее тело, не XML-тег."""
    from ..bodies import files as body_files

    states = []
    for state in ("empty", "minimal", "filled", "varied"):
        files = {}
        if state != "empty":
            files["Ext/StandaloneConfigurationContent.bin"] = (
                body_files.standalone_content_bytes(state))
        states.append({"value": _markup(""), "described": state,
                       "root_files": files})
    if limit is not None:
        states = states[:max(0, limit)]
    return states


def _special_states(prop) -> list[dict] | None:
    """Значения списков, которые можно заполнить без дочерних объектов."""
    empty = _markup("")
    if prop.name == "DefaultLanguage":
        return [_markup("Language.Русский")]
    if prop.name == "AdditionalFullTextSearchDictionaries":
        one = _markup(_ref_items("Constant", ["Константа_Конфигурация"]))
        two = _markup(_ref_items(
            "Constant", ["Константа_Конфигурация", "Константа2_Конфигурация"]))
        return [empty, one, two]
    if prop.name == "DefaultInterface":
        return [empty, _markup("Interface.Интерфейс_Конфигурация")]
    if prop.name == "DefaultReportAppearanceTemplate":
        return [empty, _markup("CommonTemplate.Макет_Конфигурация")]
    if prop.name in STORAGE_PROPERTIES:
        return [empty, _markup("SettingsStorage.ХранилищеНастроек_Конфигурация")]
    if prop.name in ROLE_PROPERTIES:
        one = _markup(_ref_items("Role", ["Роль_Конфигурация"]))
        two = _markup(_ref_items(
            "Role", ["Роль_Конфигурация", "Роль2_Конфигурация"]))
        return [empty, one, two]
    if prop.name == "DefaultStyle":
        return [empty, _markup("Style.Стиль_Конфигурация")]
    if prop.name == "MobileApplicationURLs":
        one = _markup(
            '<v8:Value xsi:type="app:MobileApplicationURL">'
            "<app:baseUrl>https://example.org</app:baseUrl>"
            "<app:useAndroid>true</app:useAndroid>"
            "<app:useIOS>false</app:useIOS>"
            "<app:useWindows>false</app:useWindows>"
            "</v8:Value>")
        four = _markup(
            one["inner"]
            + '<v8:Value xsi:type="app:MobileApplicationURL">'
              "<app:baseUrl>https://example.org/mobile</app:baseUrl>"
              "<app:useAndroid>false</app:useAndroid>"
              "<app:useIOS>true</app:useIOS>"
              "<app:useWindows>false</app:useWindows>"
              "</v8:Value>"
            + '<v8:Value xsi:type="app:MobileApplicationURL">'
              "<app:baseUrl>https://example.org/windows</app:baseUrl>"
              "<app:useAndroid>false</app:useAndroid>"
              "<app:useIOS>false</app:useIOS>"
              "<app:useWindows>true</app:useWindows>"
              "</v8:Value>"
            + '<v8:Value xsi:type="app:MobileApplicationURL">'
              "<app:baseUrl>https://example.org/all</app:baseUrl>"
              "<app:useAndroid>true</app:useAndroid>"
              "<app:useIOS>true</app:useIOS>"
              "<app:useWindows>true</app:useWindows>"
              "</v8:Value>")
        return [empty, one, four]
    if prop.name == "AllowedIncomingShareRequestTypes":
        one = _markup(
            '<v8:Value xsi:type="app:AllowedIncomingShareRequestType">'
            "<app:mime>text/plain</app:mime>"
            "<app:uti>public.text</app:uti>"
            "<app:ext>txt</app:ext>"
            '<app:processingVariant xsi:type="xs:decimal">0</app:processingVariant>'
            "<app:isCustom>false</app:isCustom>"
            "</v8:Value>")
        two = _markup(
            one["inner"]
            + '<v8:Value xsi:type="app:AllowedIncomingShareRequestType">'
              "<app:mime>image/png</app:mime>"
              "<app:uti>public.png</app:uti>"
              "<app:ext>png</app:ext>"
              '<app:processingVariant xsi:type="xs:decimal">1</app:processingVariant>'
              "<app:isCustom>true</app:isCustom>"
              "</v8:Value>")
        return [empty, one, two]
    if prop.name == "RequiredMobileApplicationPermissions":
        one = _markup(
            "<app:permission>"
            "<app:permission>Camera</app:permission>"
            "<app:use>true</app:use>"
            "</app:permission>")
        two = _markup(
            one["inner"]
            + "<app:permission>"
              "<app:permission>Location</app:permission>"
              "<app:use>true</app:use>"
              "</app:permission>")
        return [empty, one, two]
    if prop.name == "UsedMobileApplicationFunctionalities":
        one = _markup(
            "<app:functionality>"
            "<app:functionality>Biometrics</app:functionality>"
            "<app:use>true</app:use>"
            "</app:functionality>")
        two = _markup(
            one["inner"]
            + "<app:functionality>"
              "<app:functionality>Location</app:functionality>"
              "<app:use>true</app:use>"
              "</app:functionality>")
        return [empty, one, two]
    return None



def specs(model, *, limit: int | None = 2, rules: dict | None = None) -> list[dict]:
    """Спецификации: база + по одному значению на проверяемое свойство."""
    rules = rules or variants.load_rules()
    base = identity.variant("Configuration", None, None, role="default")
    result = [{
        "kind": "Configuration",
        "name": base["name"],
        "uuid": base["uuid"],
        "property": None,
        "value": None,
        "overrides": [],
        "described": "default",
        "marker": base["marker"],
        "helpers": list(ALL_HELPERS),
        "expected": "stored",
        "root_field": None,
        "root_files": {},
    }]
    name = "Конфигурация"
    for prop in values.testable(model, "Configuration", rules):
        if not variants.present("Configuration", prop):
            continue
        special = _special_states(prop)
        if prop.name == "Content":
            states = _content_states(limit)
        elif special is not None:
            values_for_prop = list(special)
            if limit is not None:
                values_for_prop = values_for_prop[:max(0, limit)]
            states = [{"value": value, "described": values.describe(value)}
                      for value in values_for_prop]
        elif prop.name.endswith("Form"):
            states = _form_states(model, prop, rules)
            if limit is not None:
                states = states[:max(0, limit)]
        elif prop.type_name in REFERENCE_TYPES:
            states = ([{"value": _markup(""), "described": "empty"}]
                      if limit is None or limit > 0 else [])
        else:
            states = variants._states(model, "Configuration", name, prop,
                                      rules, limit)
        for state in states:
            described = state.get("described") or values.describe(state["value"])
            case = identity.variant("Configuration", prop.name, described,
                                    role="property")
            result.append({
                "kind": "Configuration",
                "name": case["name"],
                "uuid": case["uuid"],
                "property": prop.name,
                "value": state["value"],
                "described": described,
                "overrides": ([] if prop.name == "Content" else
                              [{"property": prop.name,
                                "value": state["value"]}]),
                "marker": case["marker"],
                "helpers": list(ALL_HELPERS),
                "expected": _expected(prop),
                "root_field": _root_fields().get(prop.name),
                "root_files": dict(state.get("root_files") or {}),
            })
    return result


def build_matrix(dst, model, *, version: str | None = None,
                 xml_version: str = "2.20", limit: int | None = 2,
                 compatibility: str | None = None) -> dict:
    """Собрать по каталогу на каждый вариант корня."""
    from .. import versioning

    with versioning.use(xml_version):
        return _build_matrix(dst, model, version=version,
                             xml_version=xml_version, limit=limit,
                             compatibility=compatibility)


def _build_matrix(dst, model, *, version: str | None = None,
                  xml_version: str = "2.20", limit: int | None = 2,
                  compatibility: str | None = None) -> dict:
    """Реализация `build_matrix` под активным форматом выгрузки."""
    from .. import generate

    root = Path(dst)
    items = specs(model, limit=limit)
    for item in items:
        case_dir = root / item["name"]
        if case_dir.exists():
            import shutil
            shutil.rmtree(case_dir)
        objects = list(item.get("helpers") or [])
        options = {(kind, name): {"modules": False, "help": False,
                                  "external": kind == "Role"}
                   for kind, name in objects}
        generate.build_configuration(
            case_dir, objects, name="Конфигурация", model=model,
            version=version, xml_version=xml_version,
            compatibility_mode=compatibility,
            object_options=options)
        if item["overrides"] and not (
                item["property"] in EXTENSION_ONLY
            and not versioning.at_least(xml_version, "2.21")):
            path = case_dir / "Configuration.xml"
            text = path.read_text(encoding="utf-8-sig")
            try:
                text = values.apply_overrides(text, item["overrides"])
            except values.ValuesError as error:
                raise ConfigurationCaseError(
                    "%s: %s" % (item["property"], error)) from error
            textio.write_xml(path, text)
        for relative, data in (item.get("root_files") or {}).items():
            textio.write_binary(case_dir / relative, data)
    document = {
        "schema_version": 1,
        "kind": "Configuration",
        "objects": len(items),
        "compatibility": compatibility,
        "cases": [
            {"name": item["name"], "property": item["property"],
             "value": item["described"], "expected": item["expected"],
             "root_field": item["root_field"],
             "root_files": sorted(item.get("root_files") or {})}
            for item in items
        ],
    }
    root.mkdir(parents=True, exist_ok=True)
    (root / "_manifest.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return document
