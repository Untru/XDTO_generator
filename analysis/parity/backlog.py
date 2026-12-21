#!/usr/bin/env python3
"""Сборка backlog.csv и сводных таблиц из отчётов G*.json.

Агент-сборщик пишет прозу `FULL.md`, а машинную часть (дедуп, порядок по
impact, конфликты, циклы зависимостей, backlog) делает этот скрипт: так
`backlog.csv` воспроизводим, а не собран руками.

Запуск (из корня проекта):
    python analysis/parity/backlog.py              # записать backlog.csv + сводку
    python analysis/parity/backlog.py --print      # только напечатать, не писать
    python analysis/parity/backlog.py --check      # ненулевой код при конфликтах

Правила:
* impact P0 → P1 → P2, внутри — по estimate S → M → L, затем по id;
* дубль — совпадение (old.path, old.symbol, capability) у разных id;
* цикл в depends_on — конфликт, а не молчание;
* `missing` без proposal, `skip` без reason и т.п. проверяет validate.py,
  здесь они только помечаются в сводке.
"""

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IMPACT_ORDER = {"P0": 0, "P1": 1, "P2": 2}
ESTIMATE_ORDER = {"S": 0, "M": 1, "L": 2}
COLUMNS = [
    "id", "owner", "priority", "capability", "proposal", "target",
    "estimate", "tests", "platform_proof", "registry_id", "depends_on",
    "direction", "status", "old",
]


def load_findings():
    """Читает все G*.json; битый файл — причина остановиться."""
    findings, errors = [], []
    for path in sorted(ROOT.glob("G*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{path.name}: {exc}")
            continue
        if not isinstance(raw, list):
            errors.append(f"{path.name}: ожидался массив")
            continue
        findings.extend(item for item in raw if isinstance(item, dict))
    return findings, errors


def sort_key(item):
    return (
        IMPACT_ORDER.get(item.get("impact"), 9),
        ESTIMATE_ORDER.get(item.get("estimate"), 9),
        item.get("id") or "",
    )


def old_ref(item):
    old = item.get("old") or {}
    path = old.get("path") or ""
    symbol = old.get("symbol") or ""
    return f"{path}:{symbol}" if symbol else path


def duplicates(findings):
    """Дубли одной возможности: ключ по старому коду и формулировке."""
    seen, dups = {}, []
    for item in findings:
        old = item.get("old") or {}
        key = (old.get("path"), old.get("symbol"), item.get("capability"))
        if key[0] is None:
            continue
        if key in seen:
            dups.append((seen[key], item.get("id"), item.get("capability")))
        else:
            seen[key] = item.get("id")
    return dups


def cycles(findings):
    """Циклы в depends_on: A→B→A делает порядок переноса невозможным."""
    graph = {f.get("id"): list(f.get("depends_on") or []) for f in findings}
    found, state = [], {}

    def walk(node, trail):
        if state.get(node) == 1:
            start = trail.index(node)
            found.append(trail[start:] + [node])
            return
        if state.get(node) == 2 or node not in graph:
            return
        state[node] = 1
        for dep in graph[node]:
            walk(dep, trail + [node])
        state[node] = 2

    for node in graph:
        walk(node, [])
    return found


def write_csv(findings):
    path = ROOT / "backlog.csv"
    ordered = sorted(findings, key=sort_key)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(COLUMNS)
        for item in ordered:
            writer.writerow([
                item.get("id"),
                item.get("owner"),
                item.get("impact"),
                item.get("capability"),
                item.get("proposal"),
                item.get("target") or "",
                item.get("estimate"),
                ";".join(item.get("tests") or []),
                "true" if item.get("platform_proof") else "false",
                item.get("registry_id") or "",
                ";".join(item.get("depends_on") or []),
                item.get("direction"),
                item.get("status"),
                old_ref(item),
            ])
    return path, len(ordered)


def print_summary(findings):
    print("## Направления\n")
    print("| direction | находок | P0 | P1 | P2 |")
    print("|---|---:|---:|---:|---:|")
    by_dir = defaultdict(list)
    for item in findings:
        by_dir[item.get("direction")].append(item)
    for direction in sorted(by_dir, key=lambda d: (-len(by_dir[d]), str(d))):
        items = by_dir[direction]
        print(f"| {direction} | {len(items)} "
              f"| {sum(i.get('impact') == 'P0' for i in items)} "
              f"| {sum(i.get('impact') == 'P1' for i in items)} "
              f"| {sum(i.get('impact') == 'P2' for i in items)} |")

    print("\n## Статусы\n")
    print("| status | находок |")
    print("|---|---:|")
    for status, count in sorted(Counter(
            item.get("status") for item in findings).items()):
        print(f"| {status} | {count} |")

    print("\n## P0\n")
    for item in sorted(
            (i for i in findings if i.get("impact") == "P0"), key=sort_key):
        print(f"* {item.get('id')} — {item.get('capability')} "
              f"({item.get('old', {}).get('path')}, proposal "
              f"{item.get('proposal')}, {item.get('owner')})")

    print("\n## Предложения\n")
    print("| proposal | находок |")
    print("|---|---:|")
    for proposal, count in sorted(Counter(
            item.get("proposal") for item in findings).items()):
        print(f"| {proposal} | {count} |")


def main(argv):
    findings, errors = load_findings()
    if errors:
        for line in errors:
            print(f"ОШИБКА {line}")
        return 1
    if not findings:
        print("нет находок: сначала отчёты групп")
        return 1

    dups = duplicates(findings)
    loops = cycles(findings)

    print(f"находок: {len(findings)}\n")
    print_summary(findings)

    print("\n## Конфликты\n")
    if not dups and not loops:
        print("нет")
    for first, second, capability in dups:
        print(f"ОШИБКА дубль {first} и {second}: {capability}")
    for loop in loops:
        print("ОШИБКА цикл зависимостей: " + " -> ".join(loop))

    if "--print" not in argv:
        path, count = write_csv(findings)
        print(f"\nзаписано {count} строк в {path.name}")
    if "--check" in argv and (dups or loops):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
