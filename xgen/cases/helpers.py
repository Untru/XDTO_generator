"""Служебные объекты: адресаты ссылок и движения регистров.

Пул ссылок `matrix_rules.json` (`refPool`) называет объекты вида
`Catalog.Справочник_UpdateDBCfg`. Эти объекты — не часть матрицы, но без них
ссылки висят в пустоте, а `UpdateDBCfg` не проходит. Их состав и имена —
данные `data/templates/update_dbcfg.json` (перенесены из исходного проекта).

`specs(objects)` возвращает короткие описания; `children(spec)` разворачивает
их в данные шаблона (`cases/expand.py`). Регистр, у которого
`WriteMode=Independent`, не может быть движением документа и в
`registerRecords` не попадает.
"""

from __future__ import annotations

import json
from functools import lru_cache

from .. import paths, values
from . import expand

RULES_FILE = "update_dbcfg.json"


@lru_cache(maxsize=None)
def load_rules(template_root=None) -> dict:
    root = template_root or paths.TEMPLATES
    return json.loads((root / RULES_FILE).read_text(encoding="utf-8"))


def helper_name(kind: str, rules: dict | None = None) -> str:
    rules = rules or load_rules()
    return ((rules.get("helperNames") or {}).get(kind)
            or kind + rules.get("nameSuffix", "_UpdateDBCfg"))


@lru_cache(maxsize=None)
def names() -> dict:
    """Вид → имя служебного объекта (для `refPool` и проверок ссылок)."""
    rules = load_rules()
    result = {kind: helper_name(kind, rules) for kind in rules.get("helpers", [])}
    for extra in rules.get("extraHelpers", []):
        result.setdefault(extra["kind"], extra["name"])
    return result


def ref_names() -> set:
    """Все имена служебных объектов как ссылки `Kind.Name`."""
    rules = load_rules()
    result = {"%s.%s" % (kind, helper_name(kind, rules))
              for kind in rules.get("helpers", [])}
    result.update("%s.%s" % (extra["kind"], extra["name"])
                  for extra in rules.get("extraHelpers", []))
    return result


def _mode(kind: str, item, rules: dict) -> str | None:
    """WriteMode спецификации: значение или overrides (как в `helper_specs`).

    Независимый регистр сведений не может быть движением документа, поэтому
    `Independent` исключается из `RegisterRecords`.
    """
    prop = rules.get("writeModeProperty")
    if not prop or kind not in set(rules.get("writeModeKinds") or []):
        return None
    if not isinstance(item, dict):
        return rules.get("writeModeDefault")
    for override in item.get("overrides") or []:
        if isinstance(override, dict):
            if override.get("property") == prop and not override.get("owner"):
                return values.describe(override["value"])
        elif len(override) >= 2 and override[0] == prop:
            # Спецификация объекта хранит пары `(свойство, значение)`.
            return values.describe(override[1])
    return item.get("mode",
                    item.get(values.camel(prop), rules.get("writeModeDefault")))


def _register_records(objects, rules: dict, extra=()) -> list[str]:
    """Все регистры, которым нужен регистратор: объекты + служебные.

    Регистр валиден только если он есть в `RegisterRecords` документа
    (`xdto_matrix`/`helper_specs`): список строится по **всем** объектам
    конфигурации, включая варианты и служебные регистры.
    """
    without = set(rules.get("writeModeValuesWithoutRegistrar") or [])
    kinds = set(rules.get("registerKinds") or [])
    records, seen = [], set()
    for item in list(objects) + list(extra):
        kind = item["kind"] if isinstance(item, dict) else item[0]
        name = item["name"] if isinstance(item, dict) else item[1]
        if kind not in kinds:
            continue
        if _mode(kind, item, rules) in without:
            continue
        reference = "%s.%s" % (kind, name)
        if reference not in seen:
            seen.add(reference)
            records.append(reference)
    # Платформа хранит `RegisterRecords` в порядке uuid регистров, а не в
    # порядке объявления видов (проверено выгрузкой: uuid по возрастанию).
    # Если объекту задан явный uuid (пара/план), берём его, иначе — расчётный.
    given = {}
    for item in list(objects) + list(extra):
        if isinstance(item, dict) and item.get("uuid"):
            given[(item["kind"], item["name"])] = str(item["uuid"]).lower()
    return sort_records(records, given)


def sort_records(records: list[str], given: dict | None = None) -> list[str]:
    """Порядок `RegisterRecords` как у платформы: uuid по возрастанию."""
    from ..render import det_uuid

    given = given or {}

    def key(reference: str):
        kind, name = reference.split(".", 1)
        return (given.get((kind, name)) or det_uuid(kind, name).lower(),
                reference)

    return sorted(records, key=key)


def excluded_kinds(object_kinds) -> set[str]:
    """Helper-виды, которые нельзя сочетать с матрицей на формате 2.5.

    В 8.3.11 таблица ExternalDataSource затирает имя 8-го GeneratedType
    у ChartOfCalculationTypes helper-объекта. CalculationRegister ссылается
    на ChartOfCalculationTypes, поэтому для матрицы EDS исключаем оба.
    """
    from .. import versioning

    if (versioning.key(versioning.current())[:2] == (2, 5)
            and "ExternalDataSource" in set(object_kinds or ())):
        return {"ChartOfCalculationTypes", "CalculationRegister"}
    return set()


def _raw_specs(rules: dict) -> list[dict]:
    result = []
    for kind in rules.get("helpers", []):
        spec = {"kind": kind, "name": helper_name(kind, rules),
                "marker": rules.get("marker"), "modules": kind in
                (rules.get("helperModules") or [])}
        spec.update((rules.get("helperFields") or {}).get(kind) or {})
        result.append(spec)
    for extra in rules.get("extraHelpers", []):
        spec = dict(extra)
        spec.setdefault("marker", rules.get("marker"))
        spec.setdefault("modules", False)
        result.append(spec)
    return result


def references_of_kinds(kinds, rules: dict | None = None) -> set[str]:
    """Полные ссылки helper-объектов указанных видов (`Kind.Name`)."""
    rules = rules or load_rules()
    blocked = set(kinds or ())
    return {"%s.%s" % (spec["kind"], spec["name"])
            for spec in _raw_specs(rules) if spec["kind"] in blocked}


def referenced_names(contents) -> set[str]:
    """Имена helper-объектов, на которые ссылается текущая сборка.

    `contents` — тексты объектов, собранных в этом вызове. Чужие файлы в
    целевом каталоге не учитываются: повторная сборка в тот же `dst` не
    должна зависеть от прошлого результата.
    """
    import json

    if isinstance(contents, str):
        contents = [contents.encode("utf-8")]
    elif isinstance(contents, (bytes, bytearray)):
        contents = [bytes(contents)]
    rules = load_rules()
    specs = _raw_specs(rules)
    names = {spec["name"] for spec in specs}
    blob = b"".join(
        item if isinstance(item, bytes) else str(item).encode("utf-8")
        for item in contents or ())
    selected = {name for name in names if name.encode("utf-8") in blob}
    changed = True
    while changed:
        changed = False
        for spec in specs:
            if spec["name"] not in selected:
                continue
            payload = json.dumps(spec, ensure_ascii=False).encode("utf-8")
            for name in names - selected:
                if name.encode("utf-8") in payload:
                    selected.add(name)
                    changed = True
    return selected


def specs(objects, rules: dict | None = None,
          excluded: set[str] | None = None,
          only: set[str] | None = None) -> list[dict]:
    """Короткие описания служебных объектов для конфигурации.

    `objects` — все объекты конфигурации (база, варианты, дети), а не только
    базовые: иначе `RegisterRecords` не покроет регистры.
    """
    rules = rules or load_rules()
    excluded = excluded or set()
    result = []
    for spec in _raw_specs(rules):
        if spec["kind"] in excluded:
            continue
        if only is not None and spec["name"] not in only:
            continue
        result.append(spec)
    # Служебные регистры тоже должны быть чьими-то движениями; имена
    # вариантов приходят из `objects` и добавляются к ним.
    records = _register_records(objects, rules,
                                [(s["kind"], s["name"]) for s in result])
    for spec in result:
        if spec["kind"] == rules.get("registerRecordsFor"):
            spec["registerRecords"] = records
    return result


def children(spec: dict) -> dict:
    """Данные шаблона для служебного объекта."""
    kind, name = spec["kind"], spec["name"]
    result = {}
    for key, value in spec.items():
        if key in ("kind", "name", "marker", "modules", "synonym", "help"):
            continue
        if key == "registerRecords":
            result[key] = list(value or [])
        elif isinstance(value, list):
            child_kind = expand.CHILD_KINDS.get(key)
            if child_kind:
                result[key] = [expand.child_data(child_kind, item, kind, name)
                               for item in value]
            else:
                # Список ссылок (например, BaseCalculationTypes): шаблон
                # сам оборачивает элементы в xr:Item.
                result[key] = list(value)
        elif isinstance(value, str) and value.startswith(
                ("<v8:Type>", "cfg:", "ChartOf")):
            result[key] = value
        else:
            result[values.camel(key)] = expand.text_value(value)
    if spec.get("type"):
        result["type"] = spec["type"]
    return result


def build(dst, model, objects, version: str | None = None) -> list:
    """Собрать служебные объекты в дерево выгрузки."""
    from .. import generate

    written = []
    for spec in specs(objects):
        # Маркер общий (`UpdateDBCfg`), поэтому в типы он не идёт: иначе
        # генерируемые типы двух объектов одного вида совпадут.
        written.extend(generate.build_object(
            spec["kind"], spec["name"], dst, model=model, version=version,
            synonym=[{"lang": "ru", "content": spec.get("marker") or
                      spec["name"]}],
            children=children(spec),
            modules=spec.get("modules", False), help=False))
    return written
