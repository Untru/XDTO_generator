"""Карта покрытия по XDTO: что покрыто, что нельзя покрыть и почему.

Считает по XDTO-модели, нашим данным и шаблонам:

* свойства: есть ли домен значений и слот в шаблоне;
* структура: есть ли слот для блочного свойства;
* отказы: какие значения платформа не принимает (`data/refused.json`);
* не тестируемое: списки, XML-атрибуты, идентификаторы;
* дети: какие коллекции вид реально поддерживает (по шаблону);
* тела: какие внешние свойства покрыты продюсерами.

Это тот же разбор, что `skip_reason` в исходном генераторе: каждое свойство
XDTO получает статус, а не молча выпадает. Контекст доменов — как у
генератора: пул ссылок `matrix_rules.json` уже содержит адресатов по видам.

Отчёт — машинный JSON и краткая сводка. `unknown` — это дефект, а не норма
(`GOAL.md` §3).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from . import children as child_data
from . import defaults, paths, values

CHILD_LOOP = re.compile(r"\{\{#each\s+(\w+)\.(\w+)\}\}")

# Почему свойство не тестируется — как `EXCLUDED` в `gen_xdto_matrix`.
EXCLUDED = {
    "Name": "идентификатор",
    "Comment": "не свойство метаданных",
    "Synonym": "поле-маркер",
    "ObjectBelonging": "только для расширений",
    "ExtendedConfigurationObject": "только для расширений",
    "ActionOnConfigurationObjectMissing": "только для расширений (8.5.4)",
    "ActionOnConfigurationExtensionChangeError": "только для расширений (8.5.4)",
    "ActionOnExtendedConfigurationObjectsMissing": "только для расширений (8.5.4)",
    "DefaultExtensionPropertyCheckAction": "только для расширений (8.5.4)",
    "TypeReductionByConfigurationExtensionMode": "только для расширений (8.5.4)",
}

EXCLUDED_BY_KIND = {
    ("CommonModule", "Client"): "устаревшее свойство 8.2 (исключено в matrix_rules.json)",
}

# Типы, которым нужен пул адресатов, а не новый провайдер.
POOL_TYPES = frozenset({
    "MDObjectRef", "MDListType", "FieldList", "Picture",
    "CommonAttributeContent", "FuncOptionContentType",
    "IncludeInCommandCategoriesType", "ChoiceParameters",
})

# Блочные свойства: скалярного домена у них нет, нужен слот в шаблоне.
STRUCTURED_NAMES = frozenset({
    "StandardAttributes", "StandardTabularSections", "ChoiceParameterLinks",
    "Characteristics", "Columns", "ChildObjects", "Content",
    "Recalculation", "Aggregates", "Events", "BasedOn", "Owners",
    "RegisterRecords", "InputByString", "DataLockFields",
    "RequiredMobileApplicationPermissions",
    "UsedMobileApplicationFunctionalities",
    "Headers",
})

STRUCTURED_TYPES = frozenset({
    "TypeLink", "RequiredPermissions", "UsedFunctionality",
    "StandardAttributeDescriptions", "StandardTabularSections",
    "CharacteristicsDescriptions",
})


def unknown_reason(prop) -> str:
    if prop.name in STRUCTURED_NAMES or prop.type_name in STRUCTURED_TYPES:
        return "structured"
    if prop.type_name in POOL_TYPES:
        return "needs_pool"
    return "no_provider"


@lru_cache(maxsize=None)
def refused_values() -> dict:
    """(вид, свойство) -> {значение: причина отказа платформы}."""
    path = paths.DATA / "refused.json"
    if not path.is_file():
        return {}
    document = json.loads(path.read_text(encoding="utf-8"))
    result: dict = {}
    for item in document.get("refused", []):
        key = (item["kind"], item["property"])
        result.setdefault(key, {})[str(item["value"])] = item["reason"]
    return result


@lru_cache(maxsize=None)
def template_paths(kind: str) -> tuple[Path, ...]:
    """Шаблоны вида: свой и шаблоны детей `*<Kind>_template.xml`."""
    own = paths.TEMPLATES / ("%s_template.xml" % kind)
    found = [own] if own.is_file() else sorted(
        paths.TEMPLATES.rglob("%s_template.xml" % kind))
    found += [path for path in sorted(paths.TEMPLATES.rglob(
        "*%s_template.xml" % kind)) if path not in found]
    return tuple(found)


@lru_cache(maxsize=None)
def template_texts(kind: str) -> tuple[str, ...]:
    return tuple(path.read_text(encoding="utf-8") for path in template_paths(kind))


def template_text(kind: str) -> str:
    texts = template_texts(kind)
    return texts[0] if texts else ""


def child_collections(kind: str) -> list[str]:
    """Коллекции детей, которые вид рендерит циклами."""
    return sorted({name for text in template_texts(kind)
                   for _, name in CHILD_LOOP.findall(text)})


def structural_support(kind: str, name: str) -> bool:
    """Есть ли у блочного свойства слот: тег `<Name>` или partial-файл."""
    tag = re.compile(r"<(?:xr:)?%s[ />]" % re.escape(name))
    partial = "%s%s_template.xml" % (kind, name)
    partial_exists = any(path.is_file() for path in
                         paths.TEMPLATES.rglob(partial))
    for text in template_texts(kind):
        if tag.search(text):
            return True
        if partial in text and partial_exists:
            return True
    return False


INLINE_BODIES = {
    "Catalog": ("Predefined",),
    "ChartOfAccounts": ("Predefined",),
    "ChartOfCalculationTypes": ("Predefined",),
    "ChartOfCharacteristicTypes": ("Predefined",),
    "Template": ("Template",),
}


def body_producers(kind: str | None = None) -> dict:
    from .bodies import files

    producers = dict(files.PRODUCERS)
    # Тела, которые пишут матрица/сборщик, а не `bodies.files`. Учёт по виду:
    # `Template` есть у CommonTemplate и у ребёнка Template, но тело пишется
    # только для ребёнка.
    producers.update((name, "inline")
                     for name in INLINE_BODIES.get(kind, ()))
    # `AdditionalIndexes` пишется не для всех видов: у Sequence платформа
    # выбрасывает поле индекса, поэтому вид остаётся пробелом.
    if kind and not files.additional_indexes_settings()["owners"].get(kind):
        producers.pop("AdditionalIndexes", None)
    return producers


def _without_refused(kind: str, prop, domain: list, refused: list) -> list:
    """Убрать значения, которые платформа отвергает; отказы — в список."""
    table = refused_values().get((kind, prop.name)) or {}
    if not table:
        return domain
    kept = []
    for value in domain:
        described = values.describe(value)
        if described in table:
            refused.append({"property": prop.name, "value": described,
                            "reason": table[described]})
        else:
            kept.append(value)
    return kept


def kind_report(model, kind: str) -> dict:
    # Контекст — тот же, что у генератора: пул ссылок `matrix_rules.json`
    # (`refPool`/`refTargets`) уже содержит адресатов по видам. Без него все
    # ссылочные свойства выглядели бы как «нужен пул».
    from .cases import variants

    from .cases import bodies as body_cases

    ctx = variants.context(kind, "Coverage", variants.load_rules())
    with_domain, unknown = [], []
    needs_pool, structured, gaps, refused = [], [], [], []
    excluded, lists, attributes = [], [], []
    external, covered_bodies, excluded_bodies = [], [], []
    excluded_body_reasons = {
        item["property"]: item["reason"]
        for item in body_cases.excluded(model, kind)}
    producers = body_producers(kind)
    for prop in model.properties(kind):
        if prop.name in EXCLUDED:
            excluded.append({"name": prop.name,
                             "reason": EXCLUDED[prop.name]})
            continue
        if (kind, prop.name) in EXCLUDED_BY_KIND:
            excluded.append({"name": prop.name,
                             "reason": EXCLUDED_BY_KIND[(kind, prop.name)]})
            continue
        if prop.type_name == "ExternalProperty":
            external.append(prop.name)
            if prop.name in excluded_body_reasons:
                excluded_bodies.append({
                    "name": prop.name,
                    "reason": excluded_body_reasons[prop.name]})
                continue
            # «Покрыто» — только если есть продюсер тела, а не потому, что
            # имя знакомо: `Predefined`/`Content`/`Recalculation` пока не
            # пишутся `bodies/files.py` и должны быть видны как пробел.
            if prop.name.endswith("Module") or prop.name in producers:
                covered_bodies.append(prop.name)
            continue
        if prop.is_list:
            lists.append(prop.name)
            continue
        if prop.is_xml_attribute:
            attributes.append(prop.name)
            continue
        domain = _without_refused(
            kind, prop, list(values.domains(model, prop, ctx)), refused)
        if domain:
            # Домен без слота в шаблоне — не покрытие: правку некуда писать.
            if variants.present(kind, prop):
                with_domain.append(prop.name)
            else:
                gaps.append({"name": prop.name,
                             "reason": "нет слота в шаблоне"})
            continue
        reason = unknown_reason(prop)
        if reason == "needs_pool":
            needs_pool.append(prop.name)
        elif reason == "structured":
            if structural_support(kind, prop.name):
                structured.append(prop.name)
            else:
                gaps.append({"name": prop.name, "reason": "нет слота в шаблоне"})
        elif any(item["property"] == prop.name for item in refused):
            # Все значения свойства отвергнуты платформой — это `refused`,
            # а не пробел «нет провайдера типа».
            continue
        else:
            unknown.append({"name": prop.name, "reason": "нет провайдера типа"})
    collections = child_collections(kind)
    covered_children = [name for name in collections
                        if name in child_data.LISTS.values()]
    return {
        "kind": kind,
        "has_defaults": bool(defaults.kind_properties(kind)),
        "properties": len(list(model.properties(kind))),
        "with_domain": len(with_domain),
        "unknown": unknown,
        "needs_pool": needs_pool,
        "structured": structured,
        "structured_gap": gaps,
        "excluded": excluded,
        "lists": lists,
        "xml_attributes": attributes,
        "refused": refused,
        "child_collections": collections,
        "child_collections_covered": covered_children,
        "external": external,
        "external_covered": covered_bodies,
        "external_excluded": excluded_bodies,
        "external_unknown": [name for name in external
                             if name not in covered_bodies
                             and name not in excluded_body_reasons],
    }


def known_kinds() -> set:
    """Виды, которые мы реально умеем собирать (дескриптор или шаблон ребёнка)."""
    from . import generate

    return (set(generate.descriptors()) | set(child_data.LISTS)
            | {"Configuration", "Recalculation"})


def gaps_of(rows: list[dict]) -> dict:
    """Всё, что не покрыто: нет провайдера, нет слота, отказ платформы."""
    result = {}
    for row in rows:
        items = [dict(item) for item in row["unknown"]]
        items += [dict(item) for item in row["structured_gap"]]
        if items:
            result[row["kind"]] = items
    return result


def report(model, kinds=None) -> dict:
    selected = kinds or sorted(set(model.kinds) & known_kinds())
    rows = [kind_report(model, kind) for kind in selected]
    gaps = gaps_of(rows)
    unknown_bodies = {row["kind"]: row["external_unknown"]
                      for row in rows if row["external_unknown"]}
    excluded_bodies = {row["kind"]: row["external_excluded"]
                       for row in rows if row["external_excluded"]}
    return {
        "schema_version": 3,
        "kinds": len(rows),
        "kinds_with_defaults": sum(1 for row in rows if row["has_defaults"]),
        "properties": sum(row["properties"] for row in rows),
        "properties_with_domain": sum(row["with_domain"] for row in rows),
        "properties_needs_pool": sum(len(row["needs_pool"]) for row in rows),
        "properties_structured": sum(len(row["structured"]) for row in rows),
        "properties_structured_gap": sum(len(row["structured_gap"])
                                         for row in rows),
        "properties_without_provider": sum(len(row["unknown"]) for row in rows),
        "properties_refused": sum(len(row["refused"]) for row in rows),
        "properties_excluded": sum(len(row["excluded"]) for row in rows),
        "properties_lists": sum(len(row["lists"]) for row in rows),
        "properties_xml_attributes": sum(len(row["xml_attributes"])
                                         for row in rows),
        "kinds_with_children": sum(1 for row in rows if row["child_collections"]),
        "gaps": gaps,
        "unknown_bodies": unknown_bodies,
        "excluded_bodies": excluded_bodies,
        "rows": rows,
    }


def summary_lines(document: dict) -> list[str]:
    lines = [
        "видов: %d, с дефолтами: %d"
        % (document["kinds"], document["kinds_with_defaults"]),
        "свойств XDTO: %d" % document["properties"],
        "  с доменом и слотом: %d" % document["properties_with_domain"],
        "  структурных со слотом: %d" % document["properties_structured"],
        "  отказано платформой: %d" % document["properties_refused"],
        "  не тестируется: списки %d, XML-атрибуты %d, исключено %d"
        % (document["properties_lists"], document["properties_xml_attributes"],
           document["properties_excluded"]),
        "  пробелов: %d"
        % (document["properties_structured_gap"]
           + document["properties_without_provider"]),
    ]
    if document["gaps"]:
        lines.append("пробелы:")
        for kind, items in sorted(document["gaps"].items()):
            detail = ", ".join("%s (%s)" % (item["name"], item["reason"])
                               for item in items[:6])
            lines.append("  %-28s %s" % (kind, detail))
    if document["unknown_bodies"]:
        lines.append("тела без продюсера:")
        for kind, names in sorted(document["unknown_bodies"].items()):
            lines.append("  %-28s %s" % (kind, ", ".join(names[:6])))
    if document.get("excluded_bodies"):
        lines.append("тела исключены:")
        for kind, items in sorted(document["excluded_bodies"].items()):
            detail = ", ".join("%s (%s)" % (item["name"], item["reason"])
                               for item in items[:6])
            lines.append("  %-28s %s" % (kind, detail))
    return lines


def write(document: dict, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path
