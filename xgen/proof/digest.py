"""Диджесты для доказательств: файлы, деревья, входы набора."""

from __future__ import annotations

import hashlib
import unicodedata
from pathlib import Path

DUMP_INFO = "ConfigDumpInfo.xml"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path) -> str:
    return sha256(Path(path).read_bytes())


def tree_paths(root, exclude=(DUMP_INFO,)) -> set[str]:
    """Относительные пути файлов дерева без служебных имён."""
    root = Path(root)
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.name not in exclude
    }


def tree_files(root, exclude=(DUMP_INFO,)) -> dict[str, bytes]:
    """Файлы дерева: относительный путь (posix) -> байты."""
    root = Path(root)
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and path.name not in exclude
    }


def tree_digest(root, exclude=(DUMP_INFO,)) -> str:
    """sha256 по `путь NUL байты` — как в 1c-fixtures."""
    digest = hashlib.sha256()
    for relative, data in sorted(tree_files(root, exclude).items()):
        digest.update(relative.encode() + b"\0" + data)
    return digest.hexdigest()


def inputs_digest(set_dir) -> str:
    """Диджест входов набора: `input/**` с NFC-нормализацией имён."""
    set_dir = Path(set_dir)
    digest = hashlib.sha256()
    files = sorted(
        (unicodedata.normalize("NFC", path.relative_to(set_dir).as_posix()),
         path.read_bytes())
        for path in (set_dir / "input").rglob("*") if path.is_file()
    )
    for relative, data in files:
        digest.update(relative.encode() + b"\0" + data)
    return digest.hexdigest()
