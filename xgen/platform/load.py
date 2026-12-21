"""Загрузка XML-дерева в ИБ: `ibcmd`, при тихом сбое — Конфигуратор.

`ibcmd --import` на отдельных наборах завершается кодом 1 без `[ERROR]`
(процесс умирает на разборе). `/LoadConfigFromFiles` то же дерево принимает,
поэтому используется как fallback: пустая ИБ + загрузка Конфигуратором.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from . import designer
from . import ibcmd as platform


def load_tree(ibcmd, designer_exe, work, tree,
              database=None) -> tuple[bool, str]:
    """Загрузить дерево; вернуть (успех, вывод последней попытки)."""
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    database = Path(database) if database else work / "ib"
    ok, output = platform.create_from_tree(ibcmd, work, tree, database)
    if ok:
        return True, output
    if "[ERROR]" in output or designer_exe is None:
        return False, output
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    database = Path(database)
    ok, output = platform.create_empty(ibcmd, work, database)
    if not ok:
        return False, output
    designer.run(designer_exe, work / "designer", database,
                 "/LoadConfigFromFiles", str(Path(tree).resolve()))
    return True, ""
