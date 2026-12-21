"""Безопасное удаление рабочих каталогов после прогонов.

Удаление разрешено только внутри заранее известных корней (по умолчанию
`scratch/` проекта и системный временный каталог), только для каталога,
который не является защищённым (набор, `out/`, корень проекта). Иначе —
сообщение и отказ; молча ничего не удаляется.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from . import paths


def default_roots() -> tuple[Path, ...]:
    roots = [paths.PROJECT_ROOT / "scratch", Path(tempfile.gettempdir())]
    # Рабочие каталоги можно вынести на RAM-диск/другой том.
    external = os.environ.get("XGEN_WORK_ROOT")
    if external:
        roots.append(Path(external))
    return tuple(roots)


def is_safe(path, roots=None, protect=()) -> tuple[bool, str]:
    """Можно ли удалять `path`: внутри корня и не защищён."""
    path = Path(path).resolve()
    roots = [Path(root).resolve() for root in (roots or default_roots())]
    if not path.exists():
        return False, "нет каталога: %s" % path
    if not path.is_dir():
        return False, "не каталог: %s" % path
    for guarded in protect:
        guarded = Path(guarded).resolve()
        if path == guarded or guarded in path.parents:
            return False, "защищённый путь: %s" % path
    for root in roots:
        if path == root:
            return False, "корень удалять нельзя: %s" % path
        if path.is_relative_to(root):
            return True, ""
    return False, "вне разрешённых корней (%s): %s" % (
        ", ".join(str(root) for root in roots), path)


def remove(path, *, roots=None, protect=(), keep: bool = False,
           label: str = "рабочий каталог") -> bool:
    """Удалить каталог, если это безопасно. Возвращает факт удаления."""
    path = Path(path)
    if keep:
        print("%s сохранён: %s" % (label, path))
        return False
    allowed, reason = is_safe(path, roots=roots, protect=protect)
    if not allowed:
        print("%s не удалён: %s" % (label, reason))
        return False
    shutil.rmtree(path)
    print("%s удалён: %s" % (label, path))
    return True
