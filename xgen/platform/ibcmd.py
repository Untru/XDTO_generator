"""Вызовы `ibcmd`: создание ИБ, импорт дерева, экспорт, сохранение `.cf`.

Каждый вызов идёт со своим `--data`, иначе параллельные прогоны блокируют
общий каталог. Отказы складываются в `refusals.jsonl` рядом с рабочей папкой.
"""

from __future__ import annotations

import atexit
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ERROR_LINE = re.compile(r"^\[ERROR\]\s*(.*)$")

# Optional service-data root. A RAM disk must be a real volume `ibcmd` can
# canonicalize; the ImDisk one is not (it fails with `canonical: ...`), so the
# default stays beside the work directory. Set IBCMD_DATA_ROOT to a working
# RAM disk path when one is available.
# Читаем переменные при каждом вызове: `--ram` выставляет их уже после
# импорта модуля.
def _data_root() -> str | None:
    return os.environ.get("IBCMD_DATA_ROOT")


def _session_root() -> Path:
    # 64 MB сессионных логов — основная часть service data. Их можно
    # держать на RAM-диске даже когда `--data` остаётся на обычном томе.
    value = os.environ.get("IBCMD_SESSION_DATA")
    return Path(value) if value else (
        Path(tempfile.gettempdir()) / "ibcmd-session")


def _data_directory(work: Path) -> Path:
    root_value = _data_root()
    if root_value:
        root = Path(root_value)
        try:
            root.mkdir(parents=True, exist_ok=True)
            return root
        except OSError:
            pass
    return work / "ibcmd-data"


_SESSION_CLEAN_REGISTERED = False


def cleanup_session() -> None:
    """Очистить сессионный каталог `ibcmd`, не удаляя сам корень.

    Файлы `.dat` занимают сотни мегабайт и не нужны после завершения
    процесса. Чистим при выходе; при параллельных прогонах очистку лучше
    отключить через `IBCMD_SESSION_CLEAN=0`.
    """
    root = _session_root()
    if not root.is_dir():
        return
    for item in root.iterdir():
        try:
            if item.is_dir():
                shutil.rmtree(item, ignore_errors=True)
            else:
                item.unlink(missing_ok=True)
        except OSError:
            pass


def _session_directory() -> Path | None:
    global _SESSION_CLEAN_REGISTERED

    root = _session_root()
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    if not _SESSION_CLEAN_REGISTERED \
            and os.environ.get("IBCMD_SESSION_CLEAN", "1") != "0":
        atexit.register(cleanup_session)
        _SESSION_CLEAN_REGISTERED = True
    return root


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(ibcmd, work, *command) -> tuple[bool, str]:
    work = Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    data = _data_directory(work)
    session = _session_directory()
    extras = ["--data=%s" % data]
    if session is not None:
        extras.append("--session-data=%s" % session)
    base = [str(ibcmd), *map(str, command)]
    timeout = int(os.environ.get("XGEN_IBCMD_TIMEOUT", "900"))
    attempts = [base + extras, base] if extras else [base]
    for index, argv in enumerate(attempts):
        try:
            done = subprocess.run(
                argv, capture_output=True, text=True, encoding="utf-8",
                errors="replace", env=dict(os.environ, LANG="ru_RU.UTF-8"),
                timeout=timeout)
        except subprocess.TimeoutExpired as error:
            message = ("[ERROR] ibcmd timeout %s с: %s"
                       % (timeout, " ".join(argv)))
            with (work / "refusals.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps({"command": argv, "code": "timeout",
                                      "timeout": timeout,
                                      "stdout": (error.stdout or ""),
                                      "stderr": (error.stderr or "")},
                                     ensure_ascii=False) + "\n")
            return False, message
        output = (done.stdout + done.stderr).strip()
        legacy = done.returncode and index == 0 and (
            "Ошибка разбора параметра" in output
            or "Unknown parameter" in output)
        if legacy:
            continue
        break
    if done.returncode:
        with (work / "refusals.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps({"command": argv, "code": done.returncode,
                                  "stdout": done.stdout, "stderr": done.stderr},
                                 ensure_ascii=False) + "\n")
    return done.returncode == 0, output


def first_error(output: str) -> str:
    """Самая конкретная строка отказа: последний `[ERROR]`."""
    errors = [match.group(1).strip()
              for match in (ERROR_LINE.match(line) for line in output.splitlines())
              if match]
    if errors:
        return errors[-1][:300]
    lines = [line for line in output.splitlines() if line.strip()]
    return (lines[-1] if lines else "")[:300]


def create_from_tree(ibcmd, work, tree, database, locale="ru_RU"):
    return run(ibcmd, work, "infobase", "create",
               "--db-path=%s" % database, "--create-database",
               "--locale=%s" % locale, "--import=%s" % tree,
               "--apply", "--force")


def create_empty(ibcmd, work, database, locale="ru_RU"):
    """Пустая файловая ИБ без импорта (для загрузки Конфигуратором)."""
    return run(ibcmd, work, "infobase", "create",
               "--db-path=%s" % database, "--create-database",
               "--locale=%s" % locale)


def create_from_file(ibcmd, work, cf, database, locale="ru_RU"):
    return run(ibcmd, work, "infobase", "create",
               "--db-path=%s" % database, "--create-database",
               "--locale=%s" % locale, "--load=%s" % cf,
               "--apply", "--force")


def export_config(ibcmd, work, database, target):
    return run(ibcmd, work, "infobase", "config", "export",
               "--db-path=%s" % database, target)


def save_config(ibcmd, work, database, target):
    return run(ibcmd, work, "infobase", "config", "save",
               "--db-path=%s" % database, target)
