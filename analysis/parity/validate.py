#!/usr/bin/env python3
"""Валидатор находок аудита паритета (analysis/parity/G*.json).

Проверяет инварианты §4 PARITY_PLAN.md. Только стандартная библиотека:
внешний `jsonschema` проекту недоступен (правило «ноль зависимостей»),
поэтому схема `finding.schema.json` нужна редакторам и людям, а машинная
проверка живёт здесь.

Запуск:
    python analysis/parity/validate.py            # все G*.json рядом
    python analysis/parity/validate.py G2.json G3.json
    python analysis/parity/validate.py --strict   # предупреждения = ошибка

Код возврата: 0 — чисто, 1 — есть ошибки (или предупреждения при --strict).
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent

STATUSES = {"ported", "partial", "missing", "replaced", "not_applicable"}
IMPACTS = {"P0", "P1", "P2"}
PROPOSALS = {"migrate", "rewrite", "data", "skip", "decide"}
ESTIMATES = {"S", "M", "L"}
OWNERS = {f"G{n}" for n in range(1, 10)}

# Обязательные поля находки. Значение может быть null, поля — нет:
# «нет ответа» отличается от «забыл поле».
REQUIRED = (
    "id", "direction", "owner", "old", "new", "status", "capability",
    "evidence", "impact", "proposal", "target", "data", "tests",
    "platform_proof", "rules_check", "estimate", "risks", "reason",
    "registry_id", "depends_on",
)

ID_RE = re.compile(r"^G([1-9])-(\d{3})$")
FILE_RE = re.compile(r"^G([1-9])\.json$")
RULES_RE = re.compile(r"^(не нарушает|violates: .+|не проверено: .+)$")


class Report:
    """Накопитель ошибок и предупреждений по одному файлу."""

    def __init__(self, name):
        self.name = name
        self.errors = []
        self.warnings = []

    def error(self, fid, text):
        self.errors.append(f"{self.name}:{fid}: {text}")

    def warn(self, fid, text):
        self.warnings.append(f"{self.name}:{fid}: {text}")


def load(path):
    """Читает массив находок; любое отклонение — ошибка файла целиком."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"{path.name}: не читается как JSON: {exc}"
    if not isinstance(raw, list):
        return None, f"{path.name}: ожидался массив находок"
    return raw, None


def check_shape(item, rep, idx):
    """Проверяет состав и типы полей; возвращает id для сообщений."""
    if not isinstance(item, dict):
        rep.error(f"#{idx}", "находка должна быть объектом")
        return f"#{idx}"
    fid = item.get("id") or f"#{idx}"
    for key in REQUIRED:
        if key not in item:
            rep.error(fid, f"нет обязательного поля {key!r}")
    old, new = item.get("old"), item.get("new")
    for key, subs, value in (
        ("old", ("path", "symbol", "lines"), old),
        ("new", ("path", "symbol"), new),
    ):
        if value is not None and not isinstance(value, dict):
            rep.error(fid, f"{key} должен быть объектом или null")
        elif isinstance(value, dict):
            for sub in subs:
                if sub not in value:
                    rep.error(fid, f"{key}.{sub} отсутствует")
    for key in ("direction", "capability", "evidence", "risks", "target",
                "reason", "registry_id"):
        value = item.get(key)
        if value is not None and not isinstance(value, str):
            rep.error(fid, f"{key} должен быть строкой или null")
    for key in ("data", "tests", "depends_on"):
        value = item.get(key)
        if value is not None and not isinstance(value, list):
            rep.error(fid, f"{key} должен быть массивом")
        elif isinstance(value, list) and not all(isinstance(x, str) for x in value):
            rep.error(fid, f"{key} должен содержать только строки")
    if not isinstance(item.get("platform_proof"), bool):
        rep.error(fid, "platform_proof должен быть true/false")
    return fid


def check_enums(item, fid, rep):
    """Перечисления и префикс id: самые частые ошибки агентов."""
    status, impact = item.get("status"), item.get("impact")
    proposal, estimate = item.get("proposal"), item.get("estimate")
    if status not in STATUSES:
        rep.error(fid, f"status={status!r} вне {sorted(STATUSES)}")
    if impact not in IMPACTS:
        rep.error(fid, f"impact={impact!r} вне {sorted(IMPACTS)}")
    if proposal not in PROPOSALS:
        rep.error(fid, f"proposal={proposal!r} вне {sorted(PROPOSALS)}")
    if estimate not in ESTIMATES:
        rep.error(fid, f"estimate={estimate!r} вне {sorted(ESTIMATES)}")
    owner = item.get("owner")
    if owner not in OWNERS:
        rep.error(fid, f"owner={owner!r} вне G1..G9")
    rules = item.get("rules_check")
    if isinstance(rules, str) and not RULES_RE.match(rules):
        rep.error(fid, "rules_check: ожидалось «не нарушает» / "
                       "«violates: причина» / «не проверено: причина»")


def check_invariants(item, fid, rep, file_group):
    """Правила §4: чем статус обязан быть подтверждён."""
    match = ID_RE.match(fid)
    if not match:
        rep.error(fid, "id должен иметь вид G<N>-<NNN>")
    elif match.group(1) != file_group:
        rep.error(fid, f"id не совпадает с группой файла G{file_group}")
    # Чужой owner допустим (§6), но тогда находка должна ссылаться на
    # запись владельца, иначе при сборке потеряется контекст.
    if item.get("owner") != f"G{file_group}" and not item.get("depends_on"):
        rep.warn(fid, f"owner={item.get('owner')} без depends_on на запись владельца")

    status = item.get("status")
    proposal = item.get("proposal")
    old = item.get("old") or {}
    new = item.get("new") or {}
    tests = item.get("tests") or []
    data = item.get("data") or []

    if status == "missing" and proposal is None:
        rep.error(fid, "missing без proposal запрещён")
    if status in {"missing", "partial"} and not item.get("target"):
        rep.error(fid, f"{status} требует target (куда переносить)")
    if status in {"ported", "replaced"}:
        if not new.get("path"):
            rep.error(fid, f"{status} требует new.path")
        if not tests:
            rep.error(fid, f"{status} требует tests")
    if status in {"skip", "not_applicable"} and not item.get("reason"):
        rep.error(fid, f"{status} требует reason")
    if proposal == "data" and not data:
        rep.error(fid, "proposal=data требует непустой data")
    if proposal in {"migrate", "rewrite"} and not old.get("path"):
        rep.error(fid, "migrate/rewrite требует old.path")

    evidence = item.get("evidence")
    if isinstance(evidence, str):
        if len(evidence) > 400:
            rep.warn(fid, f"evidence {len(evidence)} символов — нужна цитата, не эссе")
        if evidence.count("\n") > 2:
            rep.warn(fid, "evidence длиннее 3 строк")
    if status == "ported" and not item.get("platform_proof"):
        rep.warn(fid, "ported без platform_proof: проверено ли платформой?")


def check_cross(items, rep):
    """Уникальность id и дубли возможностей внутри файла."""
    seen_ids, seen_caps = {}, {}
    for item in items:
        if not isinstance(item, dict):
            continue
        fid = item.get("id")
        if fid in seen_ids:
            rep.error(fid, "повтор id")
        old = item.get("old") or {}
        key = (old.get("path"), old.get("symbol"), item.get("capability"))
        if key in seen_caps and key[0] is not None:
            rep.warn(fid, f"дубль возможности с {seen_caps[key]}")
        else:
            seen_caps[key] = fid


def check_global(files):
    """Межфайловые проверки: id уникальны, depends_on разрешается.

    Ссылка на чужую группу законна: id ищется и в уже сданных файлах рядом
    с валидатором. Ошибка — если файл группы есть, а id в нём нет; если
    группа ещё не сдана, это предупреждение, а не поломка сборки.
    """
    ids = Counter()
    for rep, items in files:
        for item in items:
            if isinstance(item, dict) and item.get("id"):
                ids[item["id"]] += 1
    known = set(ids)
    validated = {rep.name for rep, _ in files}
    on_disk = {path.name for path in ROOT.glob("G*.json")}
    for path in ROOT.glob("G*.json"):
        if path.name in validated:
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(raw, list):
            known.update(item["id"] for item in raw
                         if isinstance(item, dict) and item.get("id"))
    problems, notes = [], []
    for fid, count in ids.items():
        if count > 1:
            problems.append(f"id {fid} встречается {count} раз(а) во всех отчётах")
    for rep, items in files:
        for item in items:
            if not isinstance(item, dict):
                continue
            for dep in item.get("depends_on") or []:
                if dep in known:
                    continue
                group_file = f"{dep.split('-')[0]}.json"
                if group_file in on_disk:
                    problems.append(f"{rep.name}:{item.get('id')}: "
                                    f"depends_on {dep} не найден в {group_file}")
                else:
                    notes.append(f"{rep.name}:{item.get('id')}: "
                                 f"depends_on {dep} — группа {group_file} не сдана")
    return problems, notes


def group_of(path):
    match = FILE_RE.match(path.name)
    return match.group(1) if match else None


def main(argv):
    strict = "--strict" in argv
    names = [a for a in argv if not a.startswith("--")]
    if names:
        paths = []
        for arg in names:
            path = Path(arg)
            if not path.is_absolute():
                # Имя без пути ищется сначала рядом с валидатором: агенты
                # запускают его из корня проекта с аргументом "G5.json".
                beside = ROOT / arg
                path = beside if beside.exists() else Path.cwd() / arg
            paths.append(path)
    else:
        paths = sorted(p for p in ROOT.glob("G*.json") if FILE_RE.match(p.name))
    if not paths:
        print("нет файлов G*.json для проверки")
        return 1

    files, fatal, totals = [], [], Counter()
    for path in paths:
        group = group_of(path)
        rep = Report(path.name)
        if group is None:
            fatal.append(f"{path.name}: имя файла должно быть G<N>.json")
            continue
        items, error = load(path)
        if error:
            fatal.append(error)
            continue
        for idx, item in enumerate(items):
            fid = check_shape(item, rep, idx)
            check_enums(item, fid, rep)
            check_invariants(item, fid, rep, group)
        check_cross(items, rep)
        totals.update(
            f"{item.get('impact')}/{item.get('status')}"
            for item in items if isinstance(item, dict)
        )
        files.append((rep, items))

    for line in fatal:
        print(f"ОШИБКА {line}")
    for rep, items in files:
        print(f"\n{rep.name}: находок {len(items)}")
        for line in rep.errors:
            print(f"  ОШИБКА {line}")
        for line in rep.warnings:
            print(f"  ПРЕДУПРЕЖДЕНИЕ {line}")
    problems, notes = check_global(files)
    for line in problems:
        print(f"ОШИБКА {line}")
    for line in notes:
        print(f"ПРИМЕЧАНИЕ {line}")

    errors = len(fatal) + sum(len(rep.errors) for rep, _ in files)
    errors += len(problems)
    warnings = sum(len(rep.warnings) for rep, _ in files) + len(notes)
    print("\nИтого по всем отчётам:")
    for key in sorted(totals):
        print(f"  {key}: {totals[key]}")
    print(f"\nошибок {errors}, предупреждений {warnings}")
    if errors or (strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
