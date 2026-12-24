"""Кейсы внешних тел (`F4`/`F5`): отсутствует / пусто / минимум / заполнено.

Тела не пишутся ни у одного объекта по умолчанию (`generate.build_object`,
`external=False`). Они появляются только у кейсов этого семейства:
матрица — отдельный объект на состояние, пара — один объект, где стороны
отличаются ровно одним телом.

Состояния и содержимое — данные `data/pairs/bodies.json`; продюсеры
берутся из реестра обработчиков `bodies.files`.
"""

from __future__ import annotations

import json

from .. import paths
from ..bodies import files as body_files
from ..errors import XgenError


class BodyCaseError(XgenError):
    """Кейс тела не собрался."""


def rules() -> dict:
    path = paths.DATA / "pairs" / "bodies.json"
    if not path.is_file():
        raise BodyCaseError("нет данных кейсов тел: %s" % path)
    return json.loads(path.read_text(encoding="utf-8"))


def _excluded_by_kind(kind: str) -> dict[str, str]:
    raw = (rules().get("excluded_by_kind") or {}).get(kind) or {}
    if isinstance(raw, dict):
        return dict(raw)
    return {name: "платформа не печатает тело у вида (измерено)"
            for name in raw}


def excluded(model, kind: str) -> list[dict]:
    """Тела вида, которые платформа не сохраняет: свойство и причина."""
    skipped = _excluded_by_kind(kind)
    result = []
    for name in body_files.external_properties(model, kind):
        if name in skipped:
            result.append({"property": name, "reason": skipped[name]})
    return result


def properties(model, kind: str) -> list[str]:
    """Внешние свойства вида, для которых есть продюсер тела."""
    excluded = set(_excluded_by_kind(kind))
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
        elif body_files._producer_name(name) in body_files.HANDLERS:
            supported.append(name)
    return supported


def _additional_index_fields(kind: str, name: str) -> list[str]:
    from . import variants

    children = variants._minimal_children(
        kind, name, variants.load_rules())
    return [item["name"] for key in ("attributes", "dimensions",
                                     "resources")
            for item in children.get(key) or []
            if isinstance(item, dict) and item.get("name")]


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
    index_fields = (_additional_index_fields(kind, name)
                    if prop == "AdditionalIndexes" else None)
    try:
        return body_files.producer_content(
            prop, model=model, kind=kind, name=name, state=state,
            config_name=config_name, data=data, index_fields=index_fields)
    except body_files.BodyError as error:
        raise BodyCaseError(str(error)) from error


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
