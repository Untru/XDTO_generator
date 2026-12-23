"""Кейсы внешних тел (`F4`/`F5`): отсутствует / пусто / минимум / заполнено.

Тела не пишутся ни у одного объекта по умолчанию (`generate.build_object`,
`external=False`). Они появляются только у кейсов этого семейства:
матрица — отдельный объект на состояние, пара — один объект, где стороны
отличаются ровно одним телом.

Состояния и содержимое — данные `data/pairs/bodies.json`; продюсеры не
дублируются, `AdditionalIndexes` берётся у `bodies.files`.
"""

from __future__ import annotations

import json

from .. import paths
from ..bodies import files as body_files
from ..errors import XgenError


class BodyCaseError(XgenError):
    """Кейс тела не собрался."""


# Тела, которые пишутся отдельными продюсерами `bodies.files`; остальные
# (Rights, Picture, ...) добавляются отдельными волнами.
EXTRA_BODIES = frozenset({
    "Style", "CommandInterface", "Package", "Aggregates", "Flowchart",
    "Rights", "Picture", "Template", "Schedule", "Content", "WSDefinition",
    "Form", "ParentConfigurations", "MobileClientSignature",
    "MobileClientSign", "HomePageWorkArea", "StartPageWorkingArea",
    "MainSectionCommandInterface", "MainSectionPicture",
    "ClientApplicationInterface", "Logo", "Splash", "Interface",
})


def rules() -> dict:
    path = paths.DATA / "pairs" / "bodies.json"
    if not path.is_file():
        raise BodyCaseError("нет данных кейсов тел: %s" % path)
    return json.loads(path.read_text(encoding="utf-8"))


def properties(model, kind: str) -> list[str]:
    """Внешние свойства вида, для которых есть продюсер тела."""
    excluded = set((rules().get("excluded_by_kind") or {}).get(kind) or [])
    supported = []
    for name in body_files.external_properties(model, kind):
        if name in excluded:
            continue
        if name.endswith("Module") or name == "Help":
            supported.append(name)
        elif name == "AdditionalIndexes":
            owners = body_files.additional_indexes_settings().get("owners") or {}
            if kind in owners:
                supported.append(name)
        elif name in EXTRA_BODIES:
            supported.append(name)
    return supported


def _help_extra(extra: str) -> str:
    """Дописать содержимое справки так, как его сохраняет платформа.

    Платформа оборачивает текст после готового HTML-документа в отдельный
    `<html>`: первая строка текста — в `<p>`, дальше разметка как есть.
    Поэтому «заполненная» справка пишется сразу в этом виде.
    """
    if not extra:
        return ""
    lines = extra.splitlines()
    head = lines[0] if lines else ""
    rest = "\n".join(lines[1:]).strip("\n")
    return "<html><p>%s\n</p>%s</html>" % (head, rest)


def content(model, kind: str, name: str, prop: str,
            state: str, config_name: str = "Конфигурация") \
        -> dict[str, str | bytes] | None:
    """Файлы тела: относительный путь → содержимое; `absent` → None."""
    data = rules()
    if state not in data["states"] and not (
            prop == "Form" and state in ("ordinary", "managed")):
        raise BodyCaseError("неизвестное состояние тела: %s" % state)
    if state == "absent":
        return None
    if prop == "AdditionalIndexes":
        owners = body_files.additional_indexes_settings().get("owners") or {}
        config = owners.get(kind)
        if config is None:
            raise BodyCaseError("нет настроек индексов для %s" % kind)
        # Индекс строится по реальным полям объекта: у непериодического
        # регистра `Period` нет, и платформа отвергает индекс. Минимальные
        # дети (ресурс/измерение) как раз дают такое поле.
        from . import variants

        children = variants._minimal_children(kind, name, variants.load_rules())
        fields = [item["name"] for key in ("attributes", "dimensions",
                                           "resources")
                  for item in children.get(key) or []
                  if isinstance(item, dict) and item.get("name")]
        text = body_files.additional_indexes_xml(
            kind, name, fields or list(config["fields"]), config["name"])
        return {"Ext/AdditionalIndexes.xml": text}
    if prop == "Help":
        files = dict(body_files.help_files("ru"))
        if state == "empty":
            return {path: "" for path in files}
        if state == "minimal":
            return files
        extra = ((data.get("content") or {}).get("help") or {}).get(state, "")
        return {path: (text + _help_extra(extra) if path.endswith(".html")
                       else text)
                for path, text in files.items()}
    if prop == "Style":
        return {"Ext/Style.xml": body_files.style_xml(state)}
    if prop == "Rights":
        content = ((data.get("content") or {}).get("rights") or {})
        return {"Ext/Rights.xml":
                body_files.rights_xml(config_name, content.get(state))}
    if prop == "Picture":
        return body_files.picture_files(state)
    if prop == "Template":
        return {"Ext/Template.xml": body_files.template_bytes(state)}
    if prop == "Schedule":
        return {"Ext/Schedule.xml": body_files.schedule_xml_bytes(state)}
    if prop == "Content":
        return {"Ext/Content.xml": body_files.content_body_bytes(state)}
    if prop == "WSDefinition":
        return {"Ext/WSDefinition.xml":
                body_files.wsdefinition(name, state)}
    if prop == "CommandInterface":
        content = ((data.get("content") or {}).get("commandInterface") or {})
        return {"Ext/CommandInterface.xml":
                body_files.command_interface_xml(content.get(state))}
    if prop == "Package":
        content = ((data.get("content") or {}).get("package") or {})
        return {"Ext/Package.bin":
                body_files.package_bytes(items=content.get(state))}
    if prop == "Aggregates":
        content = ((data.get("content") or {}).get("aggregates") or {})
        values = content.get(state) or {}
        return {"Ext/Aggregates.xml": body_files.aggregates_xml(
            name, use=values.get("use", "Auto"),
            periodicity=values.get("periodicity", "Auto"))}
    if prop == "Flowchart":
        return {"Ext/Flowchart.xml": body_files.flowchart_xml(name, state)}
    if prop == "Form":
        if state not in ("ordinary", "managed"):
            raise BodyCaseError("нет состояния формы: %s" % state)
        form_type = "Ordinary" if state == "ordinary" else "Managed"
        asset, body = body_files.form_asset(form_type, kind)
        suffix = ".bin" if asset.endswith(".bin") else ".xml"
        return {"Ext/Form" + suffix: body}
    if prop == "ParentConfigurations":
        return {"Ext/ParentConfigurations.bin":
                body_files.parent_configurations_bytes()}
    if prop in ("MobileClientSignature", "MobileClientSign"):
        return body_files.mobile_signature_files(state)
    if prop in ("HomePageWorkArea", "StartPageWorkingArea"):
        return body_files.home_page_work_area_files(state)
    if prop == "MainSectionCommandInterface":
        return {"Ext/MainSectionCommandInterface.xml":
                body_files.main_section_command_interface_xml(state)}
    if prop in ("MainSectionPicture", "Logo", "Splash"):
        return body_files.config_picture_files(prop, state)
    if prop == "ClientApplicationInterface":
        return {"Ext/ClientApplicationInterface.xml":
                body_files.client_application_interface_xml(state)}
    if prop == "Interface":
        return {"Ext/Interface.bin": body_files.interface_bytes(state)}
    if prop.endswith("Module"):
        templates = (data.get("content") or {}).get("module") or {}
        if state not in templates:
            raise BodyCaseError("нет содержимого module/%s" % state)
        return {"Ext/%s.bsl" % prop: templates[state]}
    raise BodyCaseError("нет продюсера тела для %s.%s" % (kind, prop))


def states_for(prop: str) -> list[str]:
    """Состояния тела: у продюсера с одним содержимым их меньше."""
    data = rules()
    table = data.get("states_by_body") or {}
    if prop in table:
        return list(table[prop])
    return list(data["states"])


def transitions_for(prop: str) -> list[list[str]]:
    data = rules()
    table = data.get("transitions_by_body") or {}
    if prop in table:
        return list(table[prop])
    return list(data["transitions"])


def matrix_specs(model, kind: str, base_name: str | None = None,
                 config_name: str = "Конфигурация") -> list[dict]:
    """Спецификации для матрицы: объект на каждое состояние каждого тела."""
    from .. import identity

    from . import variants

    result = []
    for prop in properties(model, kind):
        for state in states_for(prop):
            case = identity.variant(kind, "Body.%s" % prop, state, role="body")
            found = content(model, kind, case["name"], prop, state,
                            config_name=config_name)
            children = variants._minimal_children(
                kind, case["name"], variants.load_rules()) or None
            spec = {
                "kind": kind,
                "name": case["name"],
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": None,
                "value": None,
                "family": "body",
                "body": {"property": prop, "state": state},
                "children": children,
                "synonym": {"kind": kind, "property": prop,
                            "value": state, "role": "body"},
            }
            if prop == "Form" and state in ("ordinary", "managed"):
                spec["overrides"] = [{
                    "property": "FormType",
                    "value": {"attrs": {},
                              "inner": "Ordinary"
                              if state == "ordinary" else "Managed"},
                }]
            if found is not None:
                spec["extra_files"] = found
            result.append(spec)
    return result


def pair_cases(model, kind: str) -> list[dict]:
    """Пары состояний тела: left/right отличаются ровно одним файлом."""
    from .. import identity

    result = []
    equal_all = {tuple(pair) for pair in rules().get("equal") or []}
    # 8.5.4/2.22: пустой `Queue.ManagerModule` платформа не нормализует в
    # отсутствие файла — /CompareCfg печатает «Модуль менеджера - Изменено».
    # У остальных модулей (проверено `CommonModule`) absent->empty по-прежнему
    # равенство.
    not_equal = {prop: {tuple(pair) for pair in pairs}
                 for prop, pairs in ((rules().get("not_equal_bodies") or {})
                                     .get(kind) or {}).items()}
    for prop in properties(model, kind):
        equal = equal_all - not_equal.get(prop, set())
        for left_state, right_state in transitions_for(prop):
            case = identity.pair(kind, "Body.%s" % prop,
                                 left_state, right_state)
            left = content(model, kind, case["name"], prop, left_state)
            right = content(model, kind, case["name"], prop, right_state)
            result.append({
                "name": case["name"],
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": "Body.%s" % prop,
                "family": "body",
                "expected": ("equal"
                             if (left_state, right_state) in equal
                             else "changed"),
                "body": {"property": prop,
                         "left": left_state, "right": right_state},
                "left_files": left or {},
                "right_files": right or {},
            })
    return result
