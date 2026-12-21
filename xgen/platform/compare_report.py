"""Разбор отчёта `/CompareCfg` (Brief, txt).

Формат платформы (UTF-16, отступы табами):

    \t- ***Конфигурация.Конфигурация
    \t\t- ***Справочник.CovPair
    \t\t\t- Иерархический - Изменено

Корень (`Конфигурация`) — уровень 1, объекты — уровень 2, свойства — 3+.
Маркеры: `***` изменён, `-->` только в основной, `<---` только в файле,
`^` изменён порядок. Имена классов русские; перевод — `data/kinds/class_names.json`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import paths

MARKS = re.compile(r"^(?P<marks>[*\->^<]*)\s*(?P<rest>.+)$")
SEPARATOR = re.compile(r"^(?P<name>.+?)\s+-\s+(?P<state>.+)$")

STATE_BY_MARK = (
    # Вложенный добавленный объект платформа помечает `<--` (три символа),
    # а не `<---`: без этого он выглядел бы как «изменён» без свойств.
    ("<---", "only_in_second"),
    ("<--", "only_in_second"),
    ("-->", "only_in_first"),
    ("***", "changed"),
    ("^", "order_changed"),
)


def class_names() -> dict[str, str]:
    path = paths.DATA / "kinds" / "class_names.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("classes", {})


def state_of(marks: str) -> str:
    for mark, state in STATE_BY_MARK:
        if mark in marks:
            return state
    return "changed"


def indentation(line: str) -> int:
    return len(line) - len(line.lstrip("\t "))


def parse(text: str) -> dict:
    """Разобрать отчёт: корень, объекты со свойствами, сводка."""
    root = None
    objects: list[dict] = []
    current = None
    current_depth = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        depth = indentation(line)
        body = line.strip()
        if not body.startswith("-"):
            continue
        body = body[1:].strip()
        if body.startswith("Объект ") or body.startswith("Порядок объекта"):
            continue
        matched = MARKS.match(body)
        if matched is None:
            continue
        marks, rest = matched.group("marks"), matched.group("rest").strip()
        if current is not None and depth > current_depth:
            prop = SEPARATOR.match(rest)
            if prop is not None:
                current["properties"].append({
                    "name": prop.group("name").strip(),
                    "state": prop.group("state"),
                    "depth": depth,
                })
                continue
            # Платформа иногда помечает группу целиком (`***Характеристики`),
            # не разворачивая лист: для вида с одним изменением это и есть
            # свойство, и терять его нельзя. Строка с точкой — это объект,
            # а не свойство корня.
            if "***" in marks and "." not in rest:
                current["properties"].append({
                    "name": rest,
                    "state": "changed",
                    "depth": depth,
                })
                continue
        if "." not in rest:
            continue
        # Название группы свойств («Основная форма выб. группы») тоже
        # содержит точку, но это не объект метаданных.
        if " " in rest:
            continue
        kind_ru, name = rest.rsplit(".", 1)
        record = {
            "full_name": rest,
            "class_ru": kind_ru,
            "kind": class_names().get(kind_ru),
            "name": name,
            "state": state_of(marks),
            "properties": [],
        }
        if depth <= 1:
            root = record
            current = record
            current_depth = depth
        else:
            objects.append(record)
            current = record
            current_depth = depth
    summary: dict[str, int] = {}
    for item in objects:
        summary[item["state"]] = summary.get(item["state"], 0) + 1
    # Исходный текст нужен для кейсов, которые платформа печатает без
    # строки свойства (вложенный ребёнок меняется, а лист не выводится).
    return {"configuration": root, "objects": objects, "summary": summary,
            "raw": text}


def read_report(path) -> dict:
    """Прочитать отчёт платформы (UTF-16 с BOM) и разобрать."""
    raw = Path(path).read_bytes()
    for encoding in ("utf-16", "utf-8-sig"):
        try:
            return parse(raw.decode(encoding))
        except UnicodeError:
            continue
    raise ValueError("не удалось прочитать отчёт: %s" % path)
