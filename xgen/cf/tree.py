"""Дерево CF ↔ каталог: замена `v8unpack -P` / `-B` на Python."""

from __future__ import annotations

from pathlib import Path

from .write import build
from .container import parse_file


def unpack_file(path, target) -> None:
    """Разложить контейнер в каталог (вложенные — подкаталогами)."""
    tree = parse_file(str(path))
    _write(tree, Path(target))


def _write(tree: dict, root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for name, value in tree.items():
        safe = name.replace("\\", "/").strip("/")
        relative = Path(safe)
        if (not safe or relative.is_absolute() or relative.drive
                or ".." in relative.parts):
            raise ValueError("небезопасное имя элемента: %r" % name)
        path = root / relative
        if isinstance(value, dict):
            _write(value, path)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)


def tree_from_folder(root) -> dict:
    root = Path(root)
    tree: dict = {}
    for path in sorted(root.iterdir()):
        if path.is_dir():
            tree[path.name] = tree_from_folder(path)
        else:
            tree[path.name] = path.read_bytes()
    return tree


def pack_folder(root, target, fmt: int | None = None) -> None:
    """Собрать контейнер из каталога."""
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    Path(target).write_bytes(build(tree_from_folder(root), fmt=fmt))
