"""Парная матрица вида (вариант A, `PAIR_MODE.md` §7).

Один парный набор на вид: `left/` и `right/` — две конфигурации с одними
и теми же объектами (общий uuid, имя, дети), у каждого объекта отличается
значение ровно одного свойства. Один `/CompareCfg` по двум конфигурациям
обязан дать N изменённых объектов — по одному на свойство.

Почему A, а не пара конфигураций на каждое свойство: две сборки и одно
сравнение вместо 2N. Изоляция при расхождении — по имени объекта из
отчёта; полная бисекция (как `verify/round_trip.subset`) — следующий шаг.

Что не входит в M1: свойства-ссылки (`FieldList`, `MDObjectRef`,
`MDListType`) и `selfPaths` — их значение указывает на имя варианта, и
для пары его нужно строить заново. Такие свойства попадают в `excluded`
с причиной, а не пропадают молча.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from .. import versioning
from ..errors import XgenError
from ..proof import digest
from . import build as pair_build

SIDES = ("left", "right")


class MatrixError(XgenError):
    """Парная матрица не собралась."""


def skippable(model, kind: str, rules: dict) -> dict[str, str]:
    """Свойства, которые пара пока не выражает: причина для `excluded`.

    Ссылки (`MDObjectRef`, `MDListType`, `FieldList`) больше не исключаются
    целиком: для них строятся состояния «пусто → ссылка», а цель берётся из
    `refTargets`/`refPool` или создаётся как ребёнок владельца.
    """
    # selfPath теперь тоже строится парой: пустая ссылка → собственный
    # ребёнок (макет СКД или реквизит адресации).
    return {}


def group_states(specs, skip: dict[str, str] | None = None) -> list[dict]:
    """Варианты `variants.specs` → пары состояний одного свойства.

    Чистая функция без модели: одна пара на каждые два соседних состояния
    свойства. Дубли по описанному значению схлопываются, иначе пара с
    одинаковыми значениями дала бы пустую дельту.
    """
    skip = skip or {}
    groups: dict[tuple[str, str], list[dict]] = {}
    order: list[tuple[str, str]] = []
    for spec in specs:
        prop = spec.get("property")
        if not prop or prop in skip:
            continue
        key = (prop, spec.get("type") or "")
        if key not in groups:
            groups[key] = []
            order.append(key)
        described = (spec.get("synonym") or {}).get("value")
        states = groups[key]
        if any(item["described"] == described for item in states):
            continue
        states.append({"spec": spec, "described": described})
    result = []
    for key in order:
        states = groups[key]
        for left, right in zip(states, states[1:]):
            result.append({
                "property": left["spec"]["property"],
                "left": left["spec"]["value"],
                "right": right["spec"]["value"],
                "left_text": left["described"],
                "right_text": right["described"],
                "left_spec": left["spec"],
                "right_spec": right["spec"],
            })
    return result


def _rename(value, old: str, new: str):
    """Заменить имя варианта внутри структуры детей (владелец ребёнка).

    `_minimal_children` строит детей с именем варианта (`Resources1` и
    ссылки владельца), поэтому у двух состояний они различаются только
    именем. Для пары оба состояния получают имя пары.
    """
    if isinstance(value, str):
        return value.replace(old, new)
    if isinstance(value, tuple):
        return tuple(_rename(item, old, new) for item in value)
    if isinstance(value, list):
        return [_rename(item, old, new) for item in value]
    if isinstance(value, dict):
        return {key: _rename(item, old, new) for key, item in value.items()}
    return value


UUID = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def _normalize(value, name: str):
    """Нормализовать детей для сравнения: имя варианта и uuid → плейсхолдер.

    `child_data` выводит uuid ребёнка и его типов из имени владельца,
    поэтому у двух состояний детей можно сравнить только после такой
    нормализации: иначе различие всегда есть, хотя структура та же.
    """
    if isinstance(value, str):
        return UUID.sub("@", value.replace(name, "@"))
    if isinstance(value, tuple):
        return tuple(_normalize(item, name) for item in value)
    if isinstance(value, list):
        return [_normalize(item, name) for item in value]
    if isinstance(value, dict):
        return {key: _normalize(item, name) for key, item in value.items()}
    return value


def _bad_standard_refs(spec: dict, kind: str) -> list[str]:
    """Имена стандартных реквизитов, на которые ссылается вариант, но их нет.

    Варианты строятся из общего словаря XDTO; у регистра нет `Ref` и
    `DeletionMark`, поэтому такой путь платформа отвергает («Неверный путь
    к полю»). Кейс классифицируется, а не ломает весь набор.
    """
    from .. import generate

    allowed = {item["name"] for item in generate.standard_attributes(kind)}
    text = json.dumps(spec.get("overrides") or [], ensure_ascii=False)
    found = set(re.findall(r"StandardAttribute\.(\w+)", text))
    return sorted(found - allowed)


SKIP_PROPERTIES: dict[str, str] = {}


def cases(model, kind: str, *, rules: dict | None = None,
          limit: int | None = None, base_name: str | None = None,
          all_values: bool = False):
    """Парные кейсы вида и список исключённых свойств (с причиной)."""
    from .. import values
    from ..cases import variants

    rules = rules or variants.load_rules()
    if all_values:
        with values.use_all_values(True):
            specs = variants.specs(model, kind, base_name, rules, limit)
    else:
        specs = variants.specs(model, kind, base_name, rules, limit)
    skip = skippable(model, kind, rules)
    # Вариант с собственным телом/стилем — отдельный вид кейса: пара на
    # свойствах M1 его не выражает, поэтому классифицируем, а не теряем.
    for spec in specs:
        prop = spec.get("property")
        if prop and (spec.get("type") or spec.get("predefined")):
            skip.setdefault(prop, "вариант с телом/стилем: вне пары M1")
        if prop in SKIP_PROPERTIES:
            skip.setdefault(prop, SKIP_PROPERTIES[prop])
    items = group_states(specs, skip)
    excluded = [{"kind": kind, "property": name, "reason": reason}
                for name, reason in sorted(skip.items())]
    kept = []
    for item in items:
        bad = (_bad_standard_refs(item["right_spec"], kind)
               or _bad_standard_refs(item["left_spec"], kind))
        if bad:
            excluded.append({
                "kind": kind, "property": item["property"],
                "reason": "нет стандартного реквизита: %s" % ", ".join(bad)})
            continue
        # Дети должны совпадать: иначе отличие не сводится к свойству и
        # delta окажется шире заявленной. Имена вариантов внутри детей
        # нормализуем — они уйдут в имя пары при сборке.
        left_children = _normalize(item["left_spec"].get("children") or {},
                                   item["left_spec"]["name"])
        right_children = _normalize(item["right_spec"].get("children") or {},
                                    item["right_spec"]["name"])
        if left_children != right_children:
            # `RegisterType` платформа выражает ещё и набором стандартных
            # реквизитов. Для пары берём надмножество на обе стороны: тогда
            # отличие остаётся только в проверяемом свойстве.
            keys = set(left_children) | set(right_children)
            changed = {key for key in keys
                       if left_children.get(key) != right_children.get(key)}
            # Набор стандартных реквизитов и собственный макет/реквизит
            # меняются вместе со свойством, но для пары обе стороны должны
            # содержать один и тот же набор детей.
            if changed <= {"standardAttributes", "templates",
                           "addressingAttributes"}:
                left_raw = item["left_spec"].get("children") or {}
                right_raw = item["right_spec"].get("children") or {}
                # Стандартные реквизиты платформа выводит из самого свойства
                # (`RegisterType`): у остатков `RecordType` есть, у оборотов
                # нет. Уравнивать их нельзя — выгрузка разойдётся; сверяем
                # стороны без этого ключа.
                platform_derived = "standardAttributes" in changed
                for key in changed:
                    if key == "standardAttributes":
                        continue
                    left_value = left_raw.get(key) or []
                    right_value = right_raw.get(key) or []
                    rich = (left_value if len(left_value) >= len(right_value)
                            else right_value)
                    for spec in (item["left_spec"], item["right_spec"]):
                        children = dict(spec.get("children") or {})
                        children[key] = rich
                        spec["children"] = children
                left_children = _normalize(
                    item["left_spec"].get("children") or {},
                    item["left_spec"]["name"])
                right_children = _normalize(
                    item["right_spec"].get("children") or {},
                    item["right_spec"]["name"])
                if platform_derived:
                    left_children = {key: value for key, value
                                     in left_children.items()
                                     if key != "standardAttributes"}
                    right_children = {key: value for key, value
                                      in right_children.items()
                                      if key != "standardAttributes"}
            if left_children != right_children:
                excluded.append({"kind": kind, "property": item["property"],
                                 "reason": "дети различаются между состояниями"})
                continue
        kept.append(item)
    return kept, excluded


def _described(value) -> str:
    from .. import values

    return values.describe(value)


def _override_text(overrides, prop: str) -> str | None:
    """Текст проверяемого свойства после переименования владельца."""
    for item in overrides or []:
        if isinstance(item, dict):
            if item.get("property") == prop:
                return _described(item.get("value"))
        elif isinstance(item, tuple) and len(item) == 2 and item[0] == prop:
            return _described(item[1])
    return None


def child_pairs(model, kind: str, *, rules: dict | None = None,
                limit: int | None = None,
                excluded: list | None = None) -> list[dict]:
    """Пары по свойствам дочерних объектов (вложенных в XML родителя).

    Правило то же, что у корня: обе стороны содержат одного и того же
    ребёнка, отличается ровно одно его свойство. Ребёнок рендерится внутри
    родителя, поэтому файл дельты — XML родителя.
    """
    from .. import children as child_data
    from .. import generate as generate_module
    from .. import identity
    from ..cases import children as child_cases
    from ..cases import variants
    from ..errors import XgenError

    from ..cases import nested as nested_cases

    rules = rules or variants.load_rules()
    result = []
    order = getattr(model, "child_object_order", lambda name: [])(kind)
    for child_kind in order:
        if child_kind not in child_data.LISTS:
            continue
        # Форма и макет живут отдельными файлами: их свойства проверяются
        # не в XML родителя, а отдельным кейсом.
        if child_kind in ("Form", "Template"):
            # Свойства формы/макета живут в отдельном файле. Форма
            # проверяется через свойства-ссылки владельца;
            # `TemplateType` меняет тип тела и в этой матрице не парится.
            continue
        if child_kind == "Form":
            continue
        if child_kind == "Form":
            continue
        try:
            specs = child_cases.specs(model, kind, child_kind, rules=rules,
                                      limit=limit)
        except (KeyError, ValueError, XgenError):
            continue
        base = specs[0] if specs else None
        if base is None:
            continue
        groups: dict[str, list[dict]] = {}
        order_props: list[str] = []
        for spec in specs:
            prop = spec.get("property")
            if not prop:
                continue
            described = _described(spec["value"])
            states = groups.setdefault(prop, [])
            if any(item["described"] == described for item in states):
                continue
            states.append({"spec": spec, "described": described})
            if prop not in order_props:
                order_props.append(prop)
        for prop in order_props:
            # `DocumentMap`/`RegisterRecordsMap` справка 1С относит только
            # к последовательностям («Используется для последовательностей»),
            # поэтому у измерений других видов их не парим даже если шаблон
            # когда-нибудь снова их получит.
            if prop in ("DocumentMap", "RegisterRecordsMap") \
                    and kind != "Sequence":
                continue


            states = groups[prop]
            for left, right in zip(states, states[1:]):
                left_text = left["described"]
                right_text = right["described"]
                bad = (_bad_standard_refs(left["spec"], kind)
                       or _bad_standard_refs(right["spec"], kind))
                if bad:
                    if excluded is not None:
                        excluded.append({
                            "kind": kind,
                            "property": "%s.%s" % (child_kind, prop),
                            "reason": "нет стандартного реквизита: %s"
                                      % ", ".join(bad)})
                    continue
                case = identity.pair(
                    kind, "Child.%s.%s" % (child_kind, prop),
                    left_text, right_text)
                parent = case["name"]
                data = child_data.child_data(child_kind, base["name"], kind,
                                             parent)
                mapping = child_data.children_map(child_kind, data)
                for key, entries in variants._minimal_children(
                        kind, parent, rules).items():
                    mapping.setdefault(key, entries)
                if prop in ("AccountingFlag", "ExtDimensionAccountingFlag") \
                        and kind == "AccountingRegister":
                    from .. import values

                    tail = ("AccountingFlag.ПризнакУчета1"
                            if prop == "AccountingFlag"
                            else "ExtDimensionAccountingFlag."
                                 "ПризнакУчетаСубконто1")
                    left_value = {"attrs": {}, "inner": ""}
                    right_value = values.text(
                        "ChartOfAccounts.ПланСчетов_UpdateDBCfg." + tail)
                    left_text = "empty"
                    right_text = _described(right_value)
                elif prop == "BinaryDataStorageLocationUseField":
                    from .. import values

                    flag_name = "ФлагХранения"
                    flag = child_data.child_data(
                        "Attribute", flag_name, kind, parent)
                    flag["type"] = values.fragment("type_boolean")
                    mapping.setdefault("attributes", []).append(flag)
                    left_value = {"attrs": {}, "inner": ""}
                    right_value = values.text(
                        "%s.%s.Attribute.%s" % (kind, parent, flag_name))
                    left_text = "empty"
                    right_text = _described(right_value)
                else:
                    left_value = _rename(left["spec"]["value"],
                                         "Родитель", parent)
                    right_value = _rename(right["spec"]["value"],
                                          "Родитель", parent)
                if kind == "DocumentJournal" and child_kind == "Column" \
                        and prop == "References":
                    # Графа ссылается на реквизиты документов журнала:
                    # оба документа должны быть зарегистрированы.
                    mapping["registeredDocuments"] = [
                        "Document.Документ_UpdateDBCfg",
                        "Document.Документ2_UpdateDBCfg"]
                owner = [{"tag": child_kind, "name": base["name"]}]
                extra_files = {}
                if child_kind == "Command":
                    from ..bodies import files as body_files

                    extra_files["Commands/%s/Ext/CommandModule.bsl"
                                % base["name"]] = body_files.settings()[
                                    "external"]["module"].format(
                                        property="CommandModule", kind=kind,
                                        name="%s.%s" % (parent, base["name"]))
                left_overrides = [{
                    "owner": owner, "property": prop, "value": left_value}]
                right_overrides = [{
                    "owner": owner, "property": prop, "value": right_value}]
                if kind == "AccumulationRegister" and prop == "UseInTotals":
                    # Для итогов регистр должен быть оборотным.
                    from .. import values

                    parent_override = {
                        "property": "RegisterType",
                        "value": values.text("Turnovers")}
                    left_overrides.append(parent_override)
                    right_overrides.append(parent_override)
                    # У оборотного регистра `RecordType` в выгрузке нет
                    # (у остатков — есть): платформа его не сохраняет.
                    mapping["standardAttributes"] = [
                        item for item in generate_module.standard_attributes(kind)
                        if item.get("name") != "RecordType"]
                result.append({
                    "family": "child",
                    "child": {
                        "kind": child_kind,
                        "name": base["name"],
                        "property": prop,
                        "left": left_text,
                        "right": right_text,
                    },
                    "name": parent,
                    "uuid": case["uuid"],
                    "marker": case["marker"],
                    "property": "%s.%s" % (child_kind, prop),
                    "children": mapping,
                    "left_overrides": left_overrides,
                    "right_overrides": right_overrides,
                    "extra_files": extra_files or None,
                })

    # Реквизиты табличной части: наличие (нет ↔ один ↔ два).
    if "TabularSection" in order:
        for mode, left_names, right_names in (
                ("absent-present", [], [nested_cases.ATTR_NAME]),
                ("1-2", [nested_cases.ATTR_NAME],
                 [nested_cases.ATTR_NAME, nested_cases.ATTR_NAME + "2"])):
            case = identity.pair(
                kind, "Child.TabularSection.Attribute.%s" % mode,
                mode.split("-")[0], mode.split("-")[-1])
            parent = case["name"]

            def ts_mapping(names: list[str]) -> dict:
                section = child_data.child_data(
                    "TabularSection", nested_cases.TS_NAME, kind, parent)
                section["attributes"] = [
                    child_data.child_data("Attribute", name,
                                          nested_cases.TS_NAME, parent)
                    for name in names]
                mapping = {"tabularSections": [section]}
                for key, entries in variants._minimal_children(
                        kind, parent, rules).items():
                    mapping.setdefault(key, entries)
                return mapping

            result.append({
                "family": "child",
                "mode": mode,
                "child": {
                    "kind": "Attribute",
                    "name": nested_cases.ATTR_NAME,
                    "property": None,
                    "left": mode.split("-")[0],
                    "right": mode.split("-")[-1],
                    "mode": mode,
                    "owner": "TabularSection",
                    "left_names": left_names,
                    "right_names": right_names,
                    "added_name": (right_names[len(left_names):] or
                                   right_names or [None])[0],
                },
                "name": parent,
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": "TabularSection.Attribute.%s" % mode,
                "children": None,
                "left_children": ts_mapping(left_names),
                "right_children": ts_mapping(right_names),
                "left_overrides": [],
                "right_overrides": [],
                "extra_files": None,
            })

    # Дети ExternalDataSource: таблицы, кубы, таблицы измерений и поля.
    if kind == "ExternalDataSource":
        from .. import values
        from ..cases import eds as eds_cases
        from ..render import det_uuid

        specs = eds_cases.specs(model, rules, limit)
        eds_groups: dict[str, list[dict]] = {}
        eds_order: list[str] = []
        for spec in specs:
            prop = spec.get("property")
            if not prop:
                continue
            described = _described(spec["value"])
            states = eds_groups.setdefault(prop, [])
            if any(item["described"] == described for item in states):
                continue
            states.append({"spec": spec, "described": described})
            if prop not in eds_order:
                eds_order.append(prop)
        for prop in eds_order:
            states = eds_groups[prop]
            for left, right in zip(states, states[1:]):
                case = identity.pair(
                    kind, "Child.EDS.%s" % prop,
                    left["described"], right["described"])
                parent = case["name"]
                _, left_files = eds_cases.render(parent, left["spec"])
                _, right_files = eds_cases.render(parent, right["spec"])
                left_overrides = []
                right_overrides = []
                if target := left["spec"].get("eds_target"):
                    if target == "Function":
                        owner = [{"tag": "Function",
                                  "name": eds_cases.FUNCTION}]
                        left_overrides = [{
                            "owner": owner,
                            "property": left["spec"]["eds_property"],
                            "value": _rename(left["spec"]["value"], "Родитель", parent)}]
                        right_overrides = [{
                            "owner": owner,
                            "property": right["spec"]["eds_property"],
                            "value": _rename(right["spec"]["value"], "Родитель", parent)}]
                target = left["spec"].get("eds_target", "")
                target_names = {
                    "Table": eds_cases.TABLE,
                    "Table.Field": eds_cases.FIELD,
                    "Table.Command": "Command_1",
                    "Table.Form": eds_cases.TABLE_FORM,
                    "Table.Template": eds_cases.TABLE_TEMPLATE,
                    "Cube": eds_cases.CUBE,
                    "Cube.Dimension": eds_cases.DIMENSION,
                    "Cube.Resource": eds_cases.RESOURCE,
                    "Cube.Command": "Command_1",
                    "Cube.Form": eds_cases.CUBE_FORM,
                    "Cube.Template": eds_cases.CUBE_TEMPLATE,
                    "Cube.DimensionTable": eds_cases.DIMTABLE,
                    "Cube.DimensionTable.Field": eds_cases.FIELD,
                    "Cube.DimensionTable.Command": "Command_1",
                    "Cube.DimensionTable.Form": eds_cases.DIMTABLE_FORM,
                    "Cube.DimensionTable.Template": eds_cases.DIMTABLE_TEMPLATE,
                    "Function": eds_cases.FUNCTION,
                }
                target_kinds = {
                    "Table": "Table",
                    "Table.Field": "Field",
                    "Table.Command": "Command",
                    "Table.Form": "Form",
                    "Table.Template": "Template",
                    "Cube": "Cube",
                    "Cube.Dimension": "Dimension",
                    "Cube.Resource": "Resource",
                    "Cube.Command": "Command",
                    "Cube.Form": "Form",
                    "Cube.Template": "Template",
                    "Cube.DimensionTable": "DimensionTable",
                    "Cube.DimensionTable.Field": "Field",
                    "Cube.DimensionTable.Command": "Command",
                    "Cube.DimensionTable.Form": "Form",
                    "Cube.DimensionTable.Template": "Template",
                    "Function": "Function",
                }
                mapping = {
                    "tables": [{"name": eds_cases.TABLE}],
                    "cubes": [{"name": eds_cases.CUBE}],
                    "functions": [{
                        "uuid": det_uuid("Function", parent,
                                         eds_cases.FUNCTION),
                        "name": eds_cases.FUNCTION,
                        "synonym": [{"lang": "ru",
                                     "content": eds_cases.FUNCTION}],
                        "type": values.fragment("string_type"),
                    }],
                }
                result.append({
                    "family": "child",
                    "child": {
                        "kind": target_kinds.get(target, "Table"),
                        "name": target_names.get(target, eds_cases.TABLE),
                        "property": left["spec"].get("eds_property"),
                        "eds": True,
                        "left": left["described"],
                        "right": right["described"],
                    },
                    "name": parent,
                    "uuid": case["uuid"],
                    "marker": case["marker"],
                    "property": prop,
                    "children": mapping,
                    "left_extra_files": left_files,
                    "right_extra_files": right_files,
                    "left_overrides": left_overrides,
                    "right_overrides": right_overrides,
                    "extra_files": None,
                })

    # Цепочки сервисов: шаблон URL → метод, операция → параметр.
    chain_specs = nested_cases.nested_chain_specs(model, kind, rules, limit)
    chain_groups: dict[str, list[dict]] = {}
    chain_order: list[str] = []
    for spec in chain_specs:
        prop = spec.get("property")
        if not prop:
            continue
        described = _described(spec["value"])
        states = chain_groups.setdefault(prop, [])
        if any(item["described"] == described for item in states):
            continue
        states.append({"spec": spec, "described": described})
        if prop not in chain_order:
            chain_order.append(prop)
    for prop in chain_order:
        states = chain_groups[prop]
        for left, right in zip(states, states[1:]):
            case = identity.pair(
                kind, "Child.Chain.%s" % prop,
                left["described"], right["described"])
            parent = case["name"]
            left_text = nested_cases.nested_chain_render(
                kind, parent, left["spec"], rules)
            right_text = nested_cases.nested_chain_render(
                kind, parent, right["spec"], rules)
            parts = prop.split(".")
            child_kind = parts[-2] if len(parts) >= 3 else parts[0]
            child_name = (parts[-2] + "_1" if len(parts) >= 3
                          else parts[0] + "_1")
            result.append({
                "family": "child",
                "child": {
                    "kind": child_kind,
                    "name": child_name,
                    "property": parts[-1],
                    "left": left["described"],
                    "right": right["described"],
                },
                "name": parent,
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": prop,
                "children": None,
                "left_xml": left_text,
                "right_xml": right_text,
                "left_overrides": [],
                "right_overrides": [],
                "extra_files": None,
            })

    # Наличие детей EDS: таблица/куб/таблица измерений.
    if kind == "ExternalDataSource":
        from .. import values as _values
        from ..cases import eds as eds_cases
        from ..render import det_uuid

        from .. import generate as generate_module

        probe = eds_cases.specs(model, rules, 2)[0]
        second_table = eds_cases.TABLE + "2"
        second_field = eds_cases.FIELD + "2"
        second_cube = eds_cases.CUBE + "2"

        def declaration(parent: str, tables: list[str],
                        cubes: list[str]) -> dict:
            return {
                "tables": [{"name": name} for name in tables],
                "cubes": [{"name": name} for name in cubes],
                "functions": [{
                    "uuid": det_uuid("Function", parent, eds_cases.FUNCTION),
                    "name": eds_cases.FUNCTION,
                    "synonym": [{"lang": "ru",
                                 "content": eds_cases.FUNCTION}],
                    "type": _values.fragment("string_type"),
                }],
            }

        def files_for(parent: str, tables: list[str],
                      cubes: list[str]) -> dict:
            full = eds_cases.render(parent, probe)[1]
            result = {}
            if eds_cases.TABLE in tables:
                result["Tables/%s.xml" % eds_cases.TABLE] = full[
                    "Tables/%s.xml" % eds_cases.TABLE]
            if eds_cases.CUBE in cubes:
                result["Cubes/%s.xml" % eds_cases.CUBE] = full[
                    "Cubes/%s.xml" % eds_cases.CUBE]
                result["Cubes/%s/DimensionTables/%s.xml"
                       % (eds_cases.CUBE, eds_cases.DIMTABLE)] = full[
                    "Cubes/%s/DimensionTables/%s.xml"
                    % (eds_cases.CUBE, eds_cases.DIMTABLE)]
            if second_table in tables:
                result["Tables/%s.xml" % second_table] = (
                    generate_module.render_child(
                        "ExternalDataSource", "Table",
                        eds_cases.table_variant(parent, second_table,
                                                second_field)))
            if second_cube in cubes:
                result["Cubes/%s.xml" % second_cube] = (
                    generate_module.render_child(
                        "ExternalDataSource", "Cube",
                        eds_cases.cube_variant(parent, second_cube)))
            return result

        presence_cases = (
            ("Table", (
                ("absent-present", [], [eds_cases.TABLE],
                 [eds_cases.CUBE], [eds_cases.CUBE]),
                ("1-2", [eds_cases.TABLE],
                 [eds_cases.TABLE, second_table],
                 [eds_cases.CUBE], [eds_cases.CUBE]),
            )),
            ("Cube", (
                ("absent-present", [eds_cases.TABLE], [eds_cases.TABLE],
                 [], [eds_cases.CUBE]),
                ("1-2", [eds_cases.TABLE], [eds_cases.TABLE],
                 [eds_cases.CUBE], [eds_cases.CUBE, second_cube]),
            )),
        )
        for target, variants in presence_cases:
            for mode, left_tables, right_tables, left_cubes, right_cubes in variants:
                added = (right_tables[-1] if target == "Table"
                         else right_cubes[-1])
                case = identity.pair(
                    kind, "Child.EDS.%s.%s" % (target, mode),
                    mode.split("-")[0], mode.split("-")[-1])
                parent = case["name"]
                left_files = files_for(parent, left_tables, left_cubes)
                right_files = files_for(parent, right_tables, right_cubes)
                result.append({
                    "family": "child",
                    "mode": mode,
                    "child": {
                        "kind": target,
                        "name": added,
                        "property": None,
                        "left": mode.split("-")[0],
                        "right": mode.split("-")[-1],
                        "mode": mode,
                        "eds": True,
                        "added_name": added,
                    },
                    "name": parent,
                    "uuid": case["uuid"],
                    "marker": case["marker"],
                    "property": "EDS.%s.%s" % (target, mode),
                    "children": None,
                    "left_children": declaration(parent, left_tables,
                                                 left_cubes),
                    "right_children": declaration(parent, right_tables,
                                                  right_cubes),
                    "left_extra_files": left_files,
                    "right_extra_files": right_files,
                    "left_overrides": [],
                    "right_overrides": [],
                    "extra_files": None,
                })

        # Поля таблицы и таблицы измерений: нет ↔ одно ↔ два.
        def field_items(kind: str, owner: str,
                        fields: list[str]) -> list[dict]:
            items = []
            for index, name in enumerate(fields):
                item = eds_cases._field(kind, owner, name)
                # Имя поля в источнике обязано быть уникальным: иначе
                # платформа зависает на реструктуризации.
                item["nameInDataSource"] = (
                    "UpdateDBCfg" if index == 0 else "UpdateDBCfg%d"
                    % (index + 1))
                items.append(item)
            return items

        def table_file(parent: str, fields: list[str]) -> str:
            data = eds_cases.table_variant(parent, eds_cases.TABLE)
            owner = "%s.%s" % (parent, eds_cases.TABLE)
            data["fields"] = field_items("Table", owner, fields)
            if not fields:
                data["keyFields"] = []
            return generate_module.render_child(
                "ExternalDataSource", "Table", data)

        def dimtable_file(parent: str, fields: list[str]) -> str:
            data = eds_cases._dimtable_data(parent)
            owner = "%s.%s.%s" % (parent, eds_cases.CUBE,
                                  eds_cases.DIMTABLE)
            data["fields"] = field_items("DimensionTable", owner, fields)
            return generate_module.render_child(
                "ExternalDataSource", "DimensionTable", data)

        second_field = eds_cases.FIELD + "2"
        for target in ("Table.Field", "Cube.DimensionTable.Field"):
            for mode, left_fields, right_fields in (
                    ("absent-present", [], [eds_cases.FIELD]),
                    ("1-2", [eds_cases.FIELD],
                     [eds_cases.FIELD, second_field])):
                # Таблица без полей недопустима: оставляем только 1 → 2.
                if mode == "absent-present":
                    if excluded is not None:
                        excluded.append({
                            "kind": kind,
                            "property": "EDS.%s.absent-present" % target,
                            "reason": "таблица без полей платформа отвергает"})
                    continue
                case = identity.pair(
                    kind, "Child.EDS.%s.%s" % (target, mode),
                    mode.split("-")[0], mode.split("-")[-1])
                parent = case["name"]
                _, base_files = eds_cases.render(parent, probe)
                left_files = dict(base_files)
                right_files = dict(base_files)
                if target == "Table.Field":
                    left_files["Tables/%s.xml" % eds_cases.TABLE] = (
                        table_file(parent, left_fields))
                    right_files["Tables/%s.xml" % eds_cases.TABLE] = (
                        table_file(parent, right_fields))
                else:
                    key = ("Cubes/%s/DimensionTables/%s.xml"
                           % (eds_cases.CUBE, eds_cases.DIMTABLE))
                    left_files[key] = dimtable_file(parent, left_fields)
                    right_files[key] = dimtable_file(parent, right_fields)
                added = right_fields[-1]
                result.append({
                    "family": "child",
                    "mode": mode,
                    "child": {
                        "kind": "Field",
                        "name": added,
                        "property": None,
                        "left": mode.split("-")[0],
                        "right": mode.split("-")[-1],
                        "mode": mode,
                        "eds": True,
                        "added_name": added,
                    },
                    "name": parent,
                    "uuid": case["uuid"],
                    "marker": case["marker"],
                    "property": "EDS.%s.%s" % (target, mode),
                    "children": None,
                    "left_children": declaration(
                        parent, [eds_cases.TABLE], [eds_cases.CUBE]),
                    "right_children": declaration(
                        parent, [eds_cases.TABLE], [eds_cases.CUBE]),
                    "left_extra_files": left_files,
                    "right_extra_files": right_files,
                    "left_overrides": [],
                    "right_overrides": [],
                    "extra_files": None,
                })

        # Таблица измерений: только «нет ↔ есть» (куб уже существует).
        for mode in ("absent-present",):
            case = identity.pair(
                kind, "Child.EDS.Cube.DimensionTable.%s" % mode,
                "absent", "present")
            parent = case["name"]
            _, files = eds_cases.render(parent, probe)
            left_files = dict(files)
            left_files.pop("Cubes/%s/DimensionTables/%s.xml"
                           % (eds_cases.CUBE, eds_cases.DIMTABLE), None)
            # Куб не должен объявлять удалённую таблицу измерений.
            cube_data = eds_cases.cube_variant(parent, eds_cases.CUBE)
            cube_data["dimensionTables"] = []
            left_files["Cubes/%s.xml" % eds_cases.CUBE] = (
                generate_module.render_child(
                    "ExternalDataSource", "Cube", cube_data))
            result.append({
                "family": "child",
                "mode": mode,
                "child": {
                    "kind": "DimensionTable",
                    "name": eds_cases.DIMTABLE,
                    "property": None,
                    "left": "absent",
                    "right": "present",
                    "mode": mode,
                    "eds": True,
                    "added_name": eds_cases.DIMTABLE,
                },
                "name": parent,
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": "EDS.Cube.DimensionTable.%s" % mode,
                "children": None,
                "left_children": declaration(parent, [eds_cases.TABLE],
                                             [eds_cases.CUBE]),
                "right_children": declaration(parent, [eds_cases.TABLE],
                                              [eds_cases.CUBE]),
                "left_extra_files": left_files,
                "right_extra_files": files,
                "left_overrides": [],
                "right_overrides": [],
                "extra_files": None,
            })

    # Цепочки сервисов: наличие методов/параметров.
    chains = (rules.get("nestedChains") or {}).get(kind) or []
    for chain in chains:
        parent_kind = chain["parent"]
        child_kind = chain["child"]
        service_name = parent_kind + "_1"
        for mode, left_names, right_names in (
                ("absent-present", [], [child_kind + "_1"]),
                ("1-2", [child_kind + "_1"],
                 [child_kind + "_1", child_kind + "_12"])):
            case = identity.pair(
                kind, "Child.Chain.%s.%s.%s"
                % (parent_kind, child_kind, mode),
                mode.split("-")[0], mode.split("-")[-1])
            root = case["name"]

            def service_child(name: str) -> dict:
                child = nested_cases._service_child(child_kind, name)
                if child_kind == "Method" and name.endswith("12"):
                    # HTTP-методы внутри шаблона обязаны быть разными.
                    child["httpMethod"] = "POST"
                return child

            def render_service(names: list[str]) -> str:
                child = service_child(child_kind + "_1")
                parent = nested_cases._service_parent(
                    parent_kind, service_name, child_kind, child)
                parent[chain["childKey"]] = [
                    service_child(name) for name in names]
                return generate_module.render_object(
                    kind, root, children={chain["key"]: [parent]})

            result.append({
                "family": "child",
                "mode": mode,
                "child": {
                    "kind": child_kind,
                    "name": child_kind + "_1",
                    "property": None,
                    "left": mode.split("-")[0],
                    "right": mode.split("-")[-1],
                    "mode": mode,
                    "added_name": right_names[-1],
                },
                "name": root,
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": "Chain.%s.%s.%s" % (parent_kind, child_kind,
                                                mode),
                "children": None,
                "left_xml": render_service(left_names),
                "right_xml": render_service(right_names),
                "left_overrides": [],
                "right_overrides": [],
                "extra_files": None,
            })

    # Родитель цепочки (URLTemplate/Operation): нет ↔ один ↔ два.
    for chain in chains:
        parent_kind = chain["parent"]
        child_kind = chain["child"]

        def parent_child(name: str) -> dict:
            child = nested_cases._service_child(child_kind, name)
            if child_kind == "Method" and name.endswith("12"):
                child["httpMethod"] = "POST"
            return child

        def render_parents(names: list[str]) -> str:
            entries = []
            for index, name in enumerate(names):
                suffix = "_1" if index == 0 else "_12"
                child = parent_child(child_kind + suffix)
                entry = nested_cases._service_parent(
                    parent_kind, name, child_kind, child)
                if parent_kind == "URLTemplate":
                    # Шаблоны URL обязаны быть разными.
                    entry["template"] = ("/matrix" if index == 0
                                         else "/matrix%d" % (index + 1))
                entries.append(entry)
            return generate_module.render_object(
                kind, root, children={chain["key"]: entries})

        for mode, left_names, right_names in (
                ("absent-present", [], [parent_kind + "_1"]),
                ("1-2", [parent_kind + "_1"],
                 [parent_kind + "_1", parent_kind + "_12"])):
            case = identity.pair(
                kind, "Child.Chain.%s.%s" % (parent_kind, mode),
                mode.split("-")[0], mode.split("-")[-1])
            root = case["name"]
            added = right_names[-1]
            result.append({
                "family": "child",
                "mode": mode,
                "child": {
                    "kind": parent_kind,
                    "name": parent_kind + "_1",
                    "property": None,
                    "left": mode.split("-")[0],
                    "right": mode.split("-")[-1],
                    "mode": mode,
                    "added_name": added,
                },
                "name": root,
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": "Chain.%s.%s" % (parent_kind, mode),
                "children": None,
                "left_xml": render_parents(left_names),
                "right_xml": render_parents(right_names),
                "left_overrides": [],
                "right_overrides": [],
                "extra_files": None,
            })

    # Формы и макеты: отдельные файлы, но свойства проверяются так же.
    from .. import paths
    from .. import values
    from ..bodies import files as body_files
    from ..render import template_set

    for child_kind in order:
        if child_kind not in ("Form", "Template"):
            continue
        base_name = child_cases.child_name(child_kind)
        try:
            template = template_set(paths.TEMPLATES).partials[
                generate_module.child_template(kind, child_kind)]
        except generate_module.GenerateError:
            continue
        for prop in values.testable(model, child_kind, rules):
            if not child_cases._in_template(template, prop):
                continue
            if child_kind == "Template" and prop.name == "TemplateType":
                if excluded is not None:
                    excluded.append({
                        "kind": kind,
                        "property": "Template.TemplateType",
                        "reason": "смена типа макета требует другого тела"})
                continue
            domain = variants._domain(
                model, child_kind, base_name, prop, rules,
                objects=[{"kind": kind, "name": "owner"}])
            if not domain:
                continue
            cap = limit if limit is not None else variants.limit_for(
                child_kind, prop, rules)
            states = []
            for value in domain[:cap]:
                described = _described(value)
                if any(item["described"] == described for item in states):
                    continue
                states.append({"value": value, "described": described})
            for left, right in zip(states, states[1:]):
                case = identity.pair(
                    kind, "Child.%s.%s" % (child_kind, prop.name),
                    left["described"], right["described"])
                parent = case["name"]

                def render_child_side(state) -> dict:
                    data = child_data.child_data(
                        child_kind, base_name, kind, parent)
                    text = generate_module.render_child(
                        kind, child_kind, data)
                    text = values.write_in_properties(
                        text, prop.name, state["value"])
                    form_type = ("Ordinary"
                                 if prop.name == "FormType"
                                 and state["described"] == "Ordinary"
                                 else "Managed")
                    if child_kind == "Form":
                        asset, body = body_files.form_asset(form_type, kind)
                        suffix = ".bin" if asset.endswith(".bin") else ".xml"
                        return {"Forms/%s.xml" % base_name: text,
                                "Forms/%s/Ext/Form%s" % (base_name, suffix):
                                    body}
                    body_path = (paths.BODIES / "sheets"
                                 / "Template_Spreadsheet.xml")
                    return {"Templates/%s.xml" % base_name: text,
                            "Templates/%s/Ext/Template.xml" % base_name:
                                body_path.read_bytes()}

                try:
                    left_files = render_child_side(left)
                    right_files = render_child_side(right)
                except values.ValuesError as error:
                    if excluded is not None:
                        excluded.append({
                            "kind": kind,
                            "property": "%s.%s" % (child_kind, prop.name),
                            "reason": str(error)})
                    break
                child_mapping = child_data.children_map(
                    child_kind, child_data.child_data(
                        child_kind, base_name, kind, parent))
                for key, entries in variants._minimal_children(
                        kind, parent, rules).items():
                    child_mapping.setdefault(key, entries)
                result.append({
                    "family": "child",
                    "child": {
                        "kind": child_kind,
                        "name": base_name,
                        "property": prop.name,
                        "left": left["described"],
                        "right": right["described"],
                    },
                    "name": parent,
                    "uuid": case["uuid"],
                    "marker": case["marker"],
                    "property": "%s.%s" % (child_kind, prop.name),
                    "children": child_mapping,
                    "left_extra_files": left_files,
                    "right_extra_files": right_files,
                    "left_overrides": [],
                    "right_overrides": [],
                    "extra_files": None,
                })

    # Второй уровень: реквизиты табличной части. Путь правки — ТЧ → реквизит.
    ts_specs = nested_cases.tabular_attribute_specs(model, kind, rules, limit)
    ts_groups: dict[str, list[dict]] = {}
    ts_order: list[str] = []
    for spec in ts_specs:
        prop = spec.get("property")
        if not prop:
            continue
        described = _described(spec["value"])
        states = ts_groups.setdefault(prop, [])
        if any(item["described"] == described for item in states):
            continue
        states.append({"spec": spec, "described": described})
        if prop not in ts_order:
            ts_order.append(prop)
    for prop in ts_order:
        states = ts_groups[prop]
        for left, right in zip(states, states[1:]):
            left_text = left["described"]
            right_text = right["described"]
            bad = (_bad_standard_refs(left["spec"], kind)
                   or _bad_standard_refs(right["spec"], kind))
            if bad:
                if excluded is not None:
                    excluded.append({
                        "kind": kind,
                        "property": "TabularSection.Attribute.%s" % prop,
                        "reason": "нет стандартного реквизита: %s"
                                  % ", ".join(bad)})
                continue
            case = identity.pair(
                kind, "Child.TabularSection.Attribute.%s" % prop,
                left_text, right_text)
            parent = case["name"]
            section = child_data.child_data(
                "TabularSection", nested_cases.TS_NAME, kind, parent)
            attribute = child_data.child_data(
                "Attribute", nested_cases.ATTR_NAME, nested_cases.TS_NAME,
                parent)
            section["attributes"] = [attribute]
            mapping = {"tabularSections": [section]}
            for key, entries in variants._minimal_children(
                    kind, parent, rules).items():
                mapping.setdefault(key, entries)
            owner = [{"tag": "TabularSection",
                      "name": nested_cases.TS_NAME},
                     {"tag": "Attribute",
                      "name": nested_cases.ATTR_NAME}]
            result.append({
                "family": "child",
                "child": {
                    "kind": "Attribute",
                    "name": nested_cases.ATTR_NAME,
                    "property": prop,
                    "left": left_text,
                    "right": right_text,
                    "owner": "TabularSection",
                },
                "name": parent,
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": prop,
                "children": mapping,
                "left_overrides": [{
                    "owner": owner, "property": prop.rsplit(".", 1)[-1],
                    "value": _rename(left["spec"]["value"], "Родитель", parent)}],
                "right_overrides": [{
                    "owner": owner, "property": prop.rsplit(".", 1)[-1],
                    "value": _rename(right["spec"]["value"], "Родитель", parent)}],
                "extra_files": None,
            })

    # Наличие детей: нет ребёнка ↔ один, один ↔ два того же вида.
    # Это отдельная ось: свойства не меняются, отличается состав детей.
    for child_kind in order:
        if child_kind not in child_data.LISTS:
            continue
        base_name = child_cases.child_name(child_kind)
        minimal = variants._minimal_children(kind, "presence", rules)

        def mapping_with(names: list[str], parent: str) -> dict:
            children_map = {key: list(entries)
                            for key, entries in minimal.items()}
            # Родитель объявляет ребёнка в `ChildObjects` (для формы и
            # макета — только имя), сам ребёнок лежит отдельным файлом.
            entries = [child_data.child_data(child_kind, name, kind, parent)
                       for name in names]
            children_map[child_data.LISTS[child_kind]] = entries
            # Регистр без измерений/ресурсов/реквизитов платформа отвергает:
            # для «нет ресурса» добавляем нейтральное измерение с двух сторон.
            if not any(children_map.get(key) for key in children_map):
                fallback = next(
                    (key for key in order
                     if key != child_kind and key in child_data.LISTS
                     and key not in ("Form", "Template", "Command")), None)
                if fallback is not None:
                    children_map[child_data.LISTS[fallback]] = [
                        child_data.child_data(
                            fallback, child_cases.child_name(fallback),
                            kind, parent)]
            return children_map

        def child_files(names: list[str], parent: str) -> dict:
            """Файлы внешнего ребёнка: форма/макет/команда."""
            from .. import generate as generate_module
            from .. import paths

            files: dict[str, str | bytes] = {}
            if child_kind == "Command":
                from ..bodies import files as body_files

                template = body_files.settings()["external"]["module"]
                for name in names:
                    files["Commands/%s/Ext/CommandModule.bsl" % name] = (
                        template.format(property="CommandModule", kind=kind,
                                        name="%s.%s" % (parent, name)))
            elif child_kind == "Form":
                from ..bodies import files as body_files

                _, body = body_files.form_asset("Managed", kind)
                for name in names:
                    data = child_data.child_data("Form", name, kind, parent)
                    files["Forms/%s.xml" % name] = generate_module.render_child(
                        kind, "Form", data)
                    files["Forms/%s/Ext/Form.xml" % name] = body
            elif child_kind == "Template":
                body_path = paths.BODIES / "sheets" / "Template_Spreadsheet.xml"
                body = body_path.read_bytes()
                for name in names:
                    data = child_data.child_data(
                        "Template", name, kind, parent)
                    files["Templates/%s.xml" % name] = generate_module.render_child(
                        kind, "Template", data)
                    files["Templates/%s/Ext/Template.xml" % name] = body
            return files

        for mode, left_names, right_names in (
                ("absent-present", [], [base_name]),
                ("1-2", [base_name], [base_name, base_name + "2"])):
            # У регистра накопления/бухгалтерии хотя бы один ресурс обязателен.
            if (child_kind == "Resource" and mode == "absent-present"
                    and kind in ("AccumulationRegister",
                                 "AccountingRegister")):
                if excluded is not None:
                    excluded.append({
                        "kind": kind, "property": "Resource.absent-present",
                        "reason": "регистр без ресурса платформа отвергает"})
                continue
            case = identity.pair(
                kind, "Child.%s.%s" % (child_kind, mode),
                mode.split("-")[0], mode.split("-")[-1])
            result.append({
                "family": "child",
                "mode": mode,
                "child": {
                    "kind": child_kind,
                    "name": base_name,
                    "property": None,
                    "left": mode.split("-")[0],
                    "right": mode.split("-")[-1],
                    "mode": mode,
                    "left_names": left_names,
                    "right_names": right_names,
                    "added_name": (right_names[len(left_names):] or
                                   right_names or [None])[0],
                },
                "name": case["name"],
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": "%s.%s" % (child_kind, mode),
                "children": None,
                "left_children": mapping_with(left_names, case["name"]),
                "right_children": mapping_with(right_names, case["name"]),
                "left_extra_files": child_files(left_names, case["name"]),
                "right_extra_files": child_files(right_names, case["name"]),
                "left_overrides": [],
                "right_overrides": [],
                "extra_files": None,
            })
    if kind == "CalculationRegister":
        result.extend(recalculation_pairs(
            model, kind, rules=rules, limit=limit, excluded=excluded))
    return result


def recalculation_pairs(model, kind: str, *, rules: dict | None = None,
                        limit: int | None = None,
                        excluded: list | None = None) -> list[dict]:
    """Пары свойств перерасчёта и измерения перерасчёта.

    Перерасчёт лежит отдельным файлом `Recalculations/<имя>.xml`; стороны
    отличаются только проверяемым свойством этого файла. Свойство с одним
    допустимым значением (`RegisterDimension`) явно попадает в `excluded`.
    """
    from ..cases import recalculations
    from ..cases import variants
    from .. import identity, values

    rules = rules or variants.load_rules()
    if kind != "CalculationRegister":
        return []
    specs = recalculations.specs(model, kind, rules, limit)
    groups: dict[str, list[dict]] = {}
    domain_sizes: dict[str, int] = {}
    order: list[str] = []
    for spec in specs[1:]:
        prop = spec.get("property")
        if not prop:
            continue
        described = str((spec.get("synonym") or {}).get("value")
                        or values.describe(spec.get("value")))
        states = groups.setdefault(prop, [])
        domain_sizes.setdefault(prop, int(spec.get("domain_size") or 0))
        if any(item["described"] == described for item in states):
            continue
        states.append({"spec": spec, "described": described})
        if prop not in order:
            order.append(prop)
    result = []
    for prop in order:
        states = groups[prop]
        if len(states) < 2:
            if excluded is not None:
                name = prop.rsplit(".", 1)[-1]
                if domain_sizes.get(prop, 0) <= 1:
                    reason = ("единственное допустимое значение: пара "
                              "невозможна (%s)" % name)
                elif limit is not None:
                    reason = ("ограничение limit=%s оставляет одно "
                              "значение: пара невозможна (%s)"
                              % (limit, name))
                else:
                    reason = ("выборка ограничена одним значением: пара "
                              "невозможна (%s)" % name)
                excluded.append({
                    "kind": kind, "property": prop,
                    "reason": reason,
                })
            continue
        for left, right in zip(states, states[1:]):
            left_marker = str(left["described"]).replace(
                values.OWNER_TOKEN, "Родитель")
            right_marker = str(right["described"]).replace(
                values.OWNER_TOKEN, "Родитель")
            case = identity.pair(kind, prop, left_marker, right_marker)
            parent = case["name"]
            left_text = str(left["described"]).replace(
                values.OWNER_TOKEN, parent)
            right_text = str(right["described"]).replace(
                values.OWNER_TOKEN, parent)
            dimension = prop.startswith("Recalculation.Dimension.")
            child_kind = "Dimension" if dimension else "Recalculation"
            child_name = (recalculations.DIM_NAME if dimension
                          else recalculations.RECALC_NAME)
            child_prop = prop.rsplit(".", 1)[-1]

            def recalc_text(state):
                raw = state["spec"]["value"]
                if dimension:
                    _, text = recalculations.render_case(
                        parent, child_prop, raw, rules,
                        uuid=case["uuid"], marker=case["marker"])
                else:
                    _, text = recalculations.render_case(
                        parent, None, raw, rules,
                        uuid=case["uuid"], marker=case["marker"],
                        recalc_prop=child_prop)
                return text

            mapping = variants._minimal_children(kind, parent, rules)
            mapping["recalculations"] = [{
                "name": recalculations.RECALC_NAME}]
            result.append({
                "family": "child",
                "child": {
                    "kind": child_kind,
                    "name": child_name,
                    "property": child_prop,
                    "left": left_text,
                    "right": right_text,
                    "recalculation": True,
                },
                "name": parent,
                "uuid": case["uuid"],
                "marker": case["marker"],
                "property": prop,
                "children": mapping,
                "left_extra_files": {
                    recalculations.RECALC_PATH: recalc_text(left)},
                "right_extra_files": {
                    recalculations.RECALC_PATH: recalc_text(right)},
                "left_overrides": [],
                "right_overrides": [],
                "extra_files": None,
            })
    return result


def _drop_side(side_dir: Path, collection: str, name: str) -> None:
    """Убрать объект из дерева стороны (файл и каталог тел)."""
    path = side_dir / collection / ("%s.xml" % name)
    if path.exists():
        path.unlink()
    directory = side_dir / collection / name
    if directory.is_dir():
        shutil.rmtree(directory)


def build(model, kind, dst, *, limit: int | None = None,
          version: str | None = None, xml_version: str = "2.20",
          bodies: bool = False, body_property: str | None = None,
          all_values: bool = False) -> dict:
    """Собрать парную матрицу одного или нескольких видов.

    `kind` — строка или список строк. В одном наборе каждый вид добавляет
    свои объекты в общий `Configuration.xml`; проверка остаётся одна.
    """
    from .. import values

    with versioning.use(xml_version), versioning.use_model(model), \
            values.use_all_values(all_values or values.all_values()):
        return _build(model, kind, dst, limit=limit, version=version,
                      xml_version=xml_version, bodies=bodies,
                      body_property=body_property)


def _build(model, kind, dst, *, limit: int | None = None,
           version: str | None = None, xml_version: str = "2.20",
           bodies: bool = False, body_property: str | None = None) -> dict:
    """Реализация `build` под активным форматом выгрузки."""
    from .. import generate
    from ..cases import bodies as body_cases

    kinds = [kind] if isinstance(kind, str) else list(kind)
    order = generate._child_order(xml_version, model)
    for source_kind in kinds:
        if source_kind not in order:
            raise MatrixError(
                "%s не входит в ConfigurationChildObjects: это не корневой вид"
                % source_kind)
    dst = Path(dst)
    for side in SIDES:
        directory = dst / side
        if directory.exists():
            shutil.rmtree(directory)

    planned = []
    excluded = []
    for source_kind in kinds:
        if not generate.has_template(source_kind):
            excluded.append({"kind": source_kind, "property": None,
                             "reason": "нет шаблона вида"})
            continue
        before = len(planned)
        items, part = cases(model, source_kind, limit=limit)
        excluded.extend(part)
        for item in items:
            try:
                data = pair_build.plan_case(
                    source_kind, item["property"], item["left"],
                    item["right"], model=model)
            except pair_build.PairError as error:
                excluded.append({"kind": source_kind,
                                 "property": item["property"],
                                 "reason": str(error)})
                continue
            identity = data["identity"]
            left_overrides = _rename(
                item["left_spec"].get("overrides") or [],
                item["left_spec"]["name"], identity["name"])
            right_overrides = _rename(
                item["right_spec"].get("overrides") or [],
                item["right_spec"]["name"], identity["name"])
            planned.append({
                "kind": source_kind,
                "name": identity["name"],
                "uuid": identity["uuid"],
                "marker": identity["marker"],
                "property": item["property"],
                "family": "property",
                "left_text": (_override_text(left_overrides, item["property"])
                              or data["left_text"]),
                "right_text": (_override_text(right_overrides,
                                              item["property"])
                               or data["right_text"]),
                "children": _rename(item["left_spec"].get("children") or {},
                                    item["left_spec"]["name"],
                                    identity["name"]) or None,
                # Дети сторон могут отличаться законно: `RegisterType`
                # меняет набор стандартных реквизитов, и платформа выводит
                # его сама. Каждой стороне — свой набор.
                "left_children": _rename(
                    item["left_spec"].get("children") or {},
                    item["left_spec"]["name"], identity["name"]) or None,
                "right_children": _rename(
                    item["right_spec"].get("children") or {},
                    item["right_spec"]["name"], identity["name"]) or None,
                "left_overrides": left_overrides,
                "right_overrides": right_overrides,
                "right_spec": item["right_spec"],
                "self_template": bool(item["right_spec"].get("self_template")),
            })
        # Дети: реквизиты, ТЧ, измерения, ресурсы, перечисления и т.д.
        children_cases = child_pairs(
            model, source_kind, limit=limit, excluded=excluded)
        for item in children_cases:
            item["kind"] = source_kind
        planned.extend(children_cases)
        if bodies:
            for case in body_cases.pair_cases(model, source_kind):
                if body_property and case["body"]["property"] != body_property:
                    continue
                planned.append({
                    "kind": source_kind,
                    "name": case["name"],
                    "uuid": case["uuid"],
                    "marker": case["marker"],
                    "property": case["property"],
                    "family": "body",
                    "expected": case.get("expected", "changed"),
                    "body": case["body"],
                    "left_files": case["left_files"],
                    "right_files": case["right_files"],
                    "children": None,
                    "left_overrides": [],
                    "right_overrides": [],
                })
            for item in body_cases.excluded(model, source_kind):
                if body_property and item["property"] != body_property:
                    continue
                excluded.append({
                    "kind": source_kind,
                    "property": "Body." + item["property"],
                    "reason": item["reason"],
                })
        if len(planned) == before:
            # У вида нет парных свойств: оставляем базовый объект, чтобы
            # он присутствовал в общей конфигурации.
            from .. import identity
            from ..cases import variants as variant_cases

            base = identity.variant(source_kind, None, None)
            planned.append({
                "kind": source_kind,
                "name": base["name"],
                "uuid": base["uuid"],
                "marker": base["marker"],
                "property": None,
                "family": "base",
                "children": variant_cases._minimal_children(
                    source_kind, base["name"], variant_cases.load_rules())
                or None,
                "left_overrides": [],
                "right_overrides": [],
            })
    if not planned:
        if limit is not None and limit < 2:
            raise MatrixError(
                "--limit %s оставляет меньше двух состояний свойства; "
                "для пары нужно >= 2 или уберите --limit" % limit)
        raise MatrixError("нет пригодных свойств для пары: %s"
                          % ", ".join(kinds))

    # Один проход обычно достаточен: свойство без слота в шаблоне ловится
    # `apply_overrides` и уходит в `excluded`; второй проход пересобирает
    # корень без отвергнутых объектов.
    for _ in range(2):
        from ..cases import helpers as helper_cases

        # Служебные объекты из `update_dbcfg.json` обязательны: ссылки
        # `refPool` и предопределённые элементы ведут на них, иначе импорт
        # падает «Неизвестный объект метаданных» (проверено прогоном).
        # Передаём объекты пары (имя пары), а overrides — из спеки варианта:
        # по ним помощники определяют WriteMode для RegisterRecords.
        helper_specs = helper_cases.specs([
            {"kind": item["kind"], "name": item["name"],
             "uuid": item["uuid"],
             "overrides": (item.get("right_spec") or {}).get("overrides")}
            for item in planned])
        objects = [(item["kind"], item["name"]) for item in planned]
        objects += [(spec["kind"], spec["name"]) for spec in helper_specs]
        uuids = {(item["kind"], item["name"]): item["uuid"]
                 for item in planned}
        synonyms = {(item["kind"], item["name"]): [
            {"lang": "ru", "content": item["marker"]}] for item in planned}
        markers = {(item["kind"], item["name"]): item["marker"]
                   for item in planned}
        children = {(item["kind"], item["name"]): item["children"]
                    for item in planned}
        side_children = {
            side: {(item["kind"], item["name"]): (
                item.get(side + "_children")
                if item.get(side + "_children") is not None
                else item.get("children"))
                for item in planned}
            for side in SIDES}
        options = {}
        for spec in helper_specs:
            key = (spec["kind"], spec["name"])
            # Маркер служебным не передаём: общий `UpdateDBCfg` дал бы
            # одинаковые генерируемые типы (как в `combine`).
            synonyms[key] = [{"lang": "ru",
                              "content": spec.get("marker") or spec["name"]}]
            children[key] = helper_cases.children(spec)
            write_items = [item for item in planned
                           if item.get("property") == "WriteMode"]
            for side in SIDES:
                side_data = children[key]
                if write_items and spec["kind"] == helper_cases.load_rules(
                        ).get("registerRecordsFor"):
                    side_data = dict(side_data)
                    records = list(side_data.get("registerRecords") or [])
                    without = set(helper_cases.load_rules().get(
                        "writeModeValuesWithoutRegistrar") or [])
                    for item in write_items:
                        ref = "%s.%s" % (item["kind"], item["name"])
                        mode = (item["left_text"] if side == "left"
                                else item["right_text"])
                        if mode in without:
                            records = [old for old in records if old != ref]
                        elif ref not in records:
                            records.append(ref)
                    # Добавление в конец ломает порядок uuid, в котором
                    # платформа хранит `RegisterRecords`: сортируем заново.
                    side_data["registerRecords"] = helper_cases.sort_records(
                        records, uuids)
                side_children[side][key] = side_data
            options[key] = {"modules": spec.get("modules", False),
                            "external": spec["kind"] != "CommonForm",
                            "indexes": False}
        # `FormType` задаёт формат тела: обычная форма — `Ext/Form.bin`,
        # управляемая — `Ext/Form.xml`. Без тел `/CompareCfg` смену типа
        # формы не видит (проверено выгрузкой платформы).
        from ..bodies import files as body_files

        for item in planned:
            if item["kind"] == "CommonTemplate" \
                    and item.get("property") == "TemplateType":
                # Тип макета меняет и формат тела: табличный XML или
                # текстовый `.txt` (BOM, как у платформенной выгрузки).
                item["left_files"] = {
                    "Ext/Template.xml": body_files.template_bytes("filled")}
                item["right_files"] = {"Ext/Template.txt": b"\xef\xbb\xbf"}
                continue
            if item["kind"] != "CommonForm" \
                    or item.get("property") != "FormType":
                continue
            for side in SIDES:
                asset, data = body_files.form_asset(
                    item.get(side + "_text"), item["kind"])
                suffix = ".bin" if asset.endswith(".bin") else ".xml"
                item[side + "_files"] = {"Ext/Form" + suffix: data}
        files = {
            side: {(item["kind"], item["name"]): (
                item.get(side + "_files")
                or item.get(side + "_extra_files")
                or item.get("extra_files") or {})
                for item in planned
                if item.get("family") == "body"
                or item.get(side + "_files")
                or item.get(side + "_extra_files")
                or item.get("extra_files")}
            for side in SIDES}
        # selfPath-ссылка требует отдельного макета/реквизита у ребёнка:
        # файлы макета одинаковы на обеих сторонах.
        from .. import children as child_data
        from .. import paths
        from ..cases import nested as nested_files

        for item in planned:
            if not item.get("self_template"):
                continue
            template = child_data.child_data(
                "Template", nested_files.TEMPLATE_NAME, item["kind"],
                item["name"])
            template["templateType"] = "DataCompositionSchema"
            metadata = generate.render_child(
                item["kind"], "Template", template)
            body = (paths.BODIES / "dcs_template.xml").read_text(
                encoding="utf-8-sig")
            extra = {
                "Templates/%s.xml" % nested_files.TEMPLATE_NAME: metadata,
                "Templates/%s/Ext/Template.xml"
                % nested_files.TEMPLATE_NAME: body,
            }
            for side in SIDES:
                target = files[side].setdefault(
                    (item["kind"], item["name"]), {})
                target.update(extra)
        from .. import textio

        from ..progress import stage

        # Дельты уходят в рендер объекта: `build_object` применяет их к
        # строке в памяти до записи. Отдельного прохода «прочитать файл →
        # поправить → записать» больше нет.
        overrides = {
            side: {(item["kind"], item["name"]): item[side + "_overrides"]
                   for item in planned
                   if item.get(side + "_overrides")
                   and item.get("left_xml") is None}
            for side in SIDES}
        failures: list[dict] = []
        for side in SIDES:
            with stage("генерация %s" % side):
                generate.build_configuration(
                    dst / side, objects, model=model, version=version,
                    xml_version=xml_version, object_uuids=uuids,
                    object_synonyms=synonyms, object_markers=markers,
                    object_children=side_children[side],
                    object_options=options, object_files=files[side],
                    object_overrides=overrides[side], failures=failures)
                for item in planned:
                    text = item.get(side + "_xml")
                    if text is None:
                        continue
                    textio.write_xml(
                        dst / side / generate.collection_of(item["kind"])
                        / ("%s.xml" % item["name"]), text)
        if not failures:
            break
        failed = {entry["name"] for entry in failures}
        rejected = [item for item in planned if item["name"] in failed]
        for item in rejected:
            reasons = [entry["reason"] for entry in failures
                       if entry["name"] == item["name"]]
            excluded.append({"kind": item["kind"],
                             "property": item["property"],
                             "reason": "; ".join(reasons)})
            for side in SIDES:
                _drop_side(dst / side,
                           generate.collection_of(item["kind"]),
                           item["name"])
        planned = [item for item in planned if item["name"] not in failed]
        if not planned:
            raise MatrixError("все свойства отвергнуты: %s" % ", ".join(kinds))

    result = []
    from ..progress import stamp

    total = len(planned)
    print("[%s] сводка кейсов: %d ..." % (stamp(), total), flush=True)
    for index, item in enumerate(planned, 1):
        if index % 500 == 0:
            print("[%s] сводка: %d/%d" % (stamp(), index, total), flush=True)
        if item.get("family") == "base":
            continue
        if item.get("family") == "body":
            relative = sorted(set(item.get("left_files") or {})
                              | set(item.get("right_files") or {}))
            differing = []
            for rel in relative:
                target = Path(generate.collection_of(item["kind"])) \
                    / item["name"] / rel
                left_file = dst / "left" / target
                right_file = dst / "right" / target
                left_bytes = (left_file.read_bytes()
                              if left_file.exists() else None)
                right_bytes = (right_file.read_bytes()
                               if right_file.exists() else None)
                if left_bytes != right_bytes:
                    differing.append(target.as_posix())
            if not differing:
                raise MatrixError("пустая дельта тела у %s.%s"
                                  % (item["kind"], item["property"]))
            prefix = (Path(generate.collection_of(item["kind"]))
                      / item["name"])
            left_expected = sorted(
                (prefix / relative).as_posix()
                for relative in (item.get("left_files") or {}))
            right_expected = sorted(
                (prefix / relative).as_posix()
                for relative in (item.get("right_files") or {}))
            result.append({
                "name": item["name"],
                "uuid": item["uuid"],
                "marker": item["marker"],
                "property": item["property"],
                "case_kind": item["kind"],
                "family": "body",
                "expected": item.get("expected", "changed"),
                "body": item["body"],
                "file": differing[0],
                "files": differing,
                "left_files": left_expected,
                "right_files": right_expected,
                "xml_path": differing[0],
                "left": item["body"]["left"],
                "right": item["body"]["right"],
            })
            continue
        file = Path(generate.collection_of(item["kind"])) / (
            "%s.xml" % item["name"])
        if item.get("family") == "child":
            child = item["child"]
            candidates = {file.as_posix()}
            for side, extra in (("left", item.get("left_extra_files")),
                                ("right", item.get("right_extra_files"))):
                for relative in (extra or {}):
                    candidates.add(
                        (file.with_suffix("") / relative).as_posix())
            differing = []
            for relative in sorted(candidates):
                left_bytes = (dst / "left" / relative).read_bytes() \
                    if (dst / "left" / relative).is_file() else None
                right_bytes = (dst / "right" / relative).read_bytes() \
                    if (dst / "right" / relative).is_file() else None
                if left_bytes != right_bytes:
                    differing.append(relative)
            if not differing:
                raise MatrixError("пустая дельта у %s.%s"
                                  % (item["kind"], item["property"]))
            if child.get("mode"):
                path = "%s/ChildObjects/%s" % (item["kind"], child["kind"])
            else:
                path = "%s/ChildObjects/%s/%s" % (
                    item["kind"], child["kind"], child["property"])
            result.append({
                "name": item["name"],
                "uuid": item["uuid"],
                "marker": item["marker"],
                "property": item["property"],
                "case_kind": item["kind"],
                "family": "child",
                "child": child,
                "file": differing[0],
                "files": differing,
                "xml_path": path,
                "left": child["left"],
                "right": child["right"],
            })
            continue
        left = (dst / "left" / file).read_bytes()
        right = (dst / "right" / file).read_bytes()
        if left == right:
            raise MatrixError("пустая дельта у %s.%s"
                              % (item["kind"], item["property"]))
        result.append({
            "name": item["name"],
            "uuid": item["uuid"],
            "marker": item["marker"],
            "property": item["property"],
            "case_kind": item["kind"],
            "family": "property",
            "form": item["property"].endswith("Form"),
            "file": file.as_posix(),
            "xml_path": "%s/Properties/%s" % (
                item["kind"], item["property"]),
            "left": item["left_text"],
            "right": item["right_text"],
        })

    multi = len(kinds) > 1
    print("[%s] сводка кейсов — %d" % (stamp(), len(result)), flush=True)
    for item in result:
        if multi:
            item["case_kind"] = item.get("case_kind") or item.get("kind")
    # Отпечаток входов читает и хэширует все файлы сторон (~19 тыс. на
    # `--kind all`); без метки это выглядит как зависание после генерации.
    from ..progress import stage

    with stage("отпечаток входов"):
        sides = {side: {"tree": side,
                        "inputs_sha256": digest.tree_digest(dst / side)}
                 for side in SIDES}
    document = {
        "schema_version": 1,
        "case": "matrix/pair",
        "kind": "mix" if multi else kinds[0],
        "collection": "mixed" if multi else generate.collection_of(kinds[0]),
        "objects": len(result),
        "cases": result,
        "excluded": excluded,
        "sides": sides,
    }
    (dst / "pairs.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return document


def read(path) -> dict:
    """Прочитать `pairs.json` для проверки."""
    from . import index as pair_index

    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if document.get("case") != "matrix/pair":
        raise MatrixError("это не манифест парной матрицы: %s" % path)
    try:
        pair_index.validate_matrix_index(document)
    except pair_index.PairIndexError as error:
        raise MatrixError(str(error)) from error
    return document
