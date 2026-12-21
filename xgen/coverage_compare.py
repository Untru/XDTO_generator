"""Сравнение покрытия с эталонной матрицей (аналог `coverage_compare`).

Старая матрица помечает каждый объект JSON-маркером в `<Synonym>`:
`{"kind", "property", "value"}`. По нему считается, какие свойства и виды
покрыты. Здесь тот же отчёт, но новая сторона берётся не из манифеста, а из
`cases.variants.specs` — то есть из того, что мы реально умеем собрать.

Отчёт отвечает на два вопроса:

* каких свойств эталона у нас нет (`missing`);
* что мы покрываем сверх эталона (`extra`).
"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path

ROOT_TAG = re.compile(r"<MetaDataObject[^>]*>\s*<(\w+)")
MARKER = re.compile(
    r'"kind"\s*:\s*"([^"]+)"\s*,\s*"property"\s*:\s*"([^"]*)"')


def reference_index(root) -> tuple[collections.Counter, dict]:
    """(kind, property) из XML эталонной матрицы."""
    objects = collections.Counter()
    properties = collections.defaultdict(set)
    for path in sorted(Path(root).rglob("*.xml")):
        if path.name == "ConfigDumpInfo.xml":
            continue
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        tag = ROOT_TAG.search(text)
        marker = MARKER.search(text)
        if not tag:
            continue
        kind = tag.group(1)
        objects[kind] += 1
        if marker and marker.group(2):
            properties[kind].add(marker.group(2))
    return objects, properties


def our_index(model, rules: dict) -> tuple[collections.Counter, dict]:
    """То же из нашего генератора: объектные, стандартные и детские варианты."""
    from . import generate

    objects = collections.Counter()
    properties = collections.defaultdict(set)
    for kind in sorted(generate.descriptors()):
        pairs = generate.matrix(model, kind, kind + "_Base", rules=rules)
        objects[kind] += len(pairs)
        for spec, _ in pairs:
            if spec.get("property"):
                properties[kind].add(spec["property"])
    return objects, properties


def _missing(old_set: set, new_set: set) -> list[str]:
    """Свойства эталона, которых нет у нас (с учётом префиксов владельца)."""
    return sorted(
        prop for prop in old_set
        if prop not in new_set
        and not any(key.endswith("." + prop) for key in new_set)
        and not any(key.startswith(prop + ".") for key in new_set))


def compare(model, reference, rules=None) -> dict:
    from .cases import variants

    rules = rules or variants.load_rules()
    old_count, old_props = reference_index(reference)
    new_count, new_props = our_index(model, rules)
    kinds = sorted(set(old_count) | set(new_count))
    rows = []
    for kind in kinds:
        old_set = old_props.get(kind, set())
        new_set = new_props.get(kind, set())
        rows.append({
            "kind": kind,
            "old_objects": old_count.get(kind, 0),
            "new_objects": new_count.get(kind, 0),
            "old_properties": len(old_set),
            "new_properties": len(new_set),
            "missing": _missing(old_set, new_set),
            "extra": sorted(new_set - old_set),
        })
    return {
        "schema_version": 1,
        "reference": str(reference),
        "summary": {
            "old_objects": sum(old_count.values()),
            "new_objects": sum(new_count.values()),
            "old_properties": sum(len(value) for value in old_props.values()),
            "new_properties": sum(len(value) for value in new_props.values()),
            "behind_objects": [row["kind"] for row in rows
                               if row["new_objects"] < row["old_objects"]],
            "behind_properties": [row["kind"] for row in rows
                                  if row["missing"]],
        },
        "kinds": rows,
    }


def summary_lines(report: dict) -> list[str]:
    summary = report["summary"]
    lines = [
        "объектов: эталон %d, у нас %d"
        % (summary["old_objects"], summary["new_objects"]),
        "свойств: эталон %d, у нас %d"
        % (summary["old_properties"], summary["new_properties"]),
        "видов с меньшим числом объектов: %d"
        % len(summary["behind_objects"]),
        "видов с непокрытыми свойствами: %d"
        % len(summary["behind_properties"]),
    ]
    missing_total = sum(len(row["missing"]) for row in report["kinds"])
    lines.append("непокрытых свойств: %d" % missing_total)
    return lines


def markdown(report: dict) -> str:
    lines = ["# Покрытие: эталон vs xgen", ""]
    lines.append("| Вид | Эталон | У нас | Свойств эталона | "
                 "Свойств у нас | Не покрыто |")
    lines.append("|---|---:|---:|---:|---:|---|")
    for row in report["kinds"]:
        lines.append("| %s | %d | %d | %d | %d | %s |" % (
            row["kind"], row["old_objects"], row["new_objects"],
            row["old_properties"], row["new_properties"],
            ", ".join(row["missing"][:8]) +
            (" …" if len(row["missing"]) > 8 else "") or "—"))
    return "\n".join(lines) + "\n"


def write(report: dict, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path
