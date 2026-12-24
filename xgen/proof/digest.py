"""Диджесты для доказательств: файлы, деревья, входы набора."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from pathlib import Path

DUMP_INFO = "ConfigDumpInfo.xml"
_BOM = b"\xef\xbb\xbf"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path) -> str:
    return sha256(Path(path).read_bytes())


def is_coverage_report_data(data: bytes) -> bool:
    """Содержимое отчёта `coverage --set` независимо от расширения."""
    if not data.lstrip(_BOM + b" \t\r\n").startswith(b"{"):
        return False
    if not all(key in data for key in
               (b'"mode"', b'"statuses"', b'"rows"')):
        return False
    try:
        document = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        return False
    return (isinstance(document, dict)
            and document.get("mode") == "set"
            and isinstance(document.get("statuses"), dict)
            and isinstance(document.get("rows"), list))


def is_coverage_report(path) -> bool:
    path = Path(path)
    if not path.is_file():
        return False
    try:
        with path.open("rb") as handle:
            head = handle.read(4096)
            if not head.lstrip(_BOM + b" \t\r\n").startswith(b"{"):
                return False
            data = head + handle.read()
    except OSError:
        return False
    return is_coverage_report_data(data)


def files_digest(files: dict[str, bytes]) -> str:
    """sha256 по `путь NUL байты` для набора файлов."""
    digest = hashlib.sha256()
    for relative, data in sorted(files.items()):
        digest.update(relative.encode() + b"\0" + data)
    return digest.hexdigest()


def tree_paths(root, exclude=(DUMP_INFO,)) -> set[str]:
    """Относительные пути файлов дерева без служебных имён и отчётов."""
    root = Path(root)
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.name not in exclude
        and not is_coverage_report(path)
    }


def tree_files(root, exclude=(DUMP_INFO,)) -> dict[str, bytes]:
    """Файлы дерева: относительный путь (posix) -> байты."""
    root = Path(root)
    result = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name in exclude:
            continue
        data = path.read_bytes()
        if is_coverage_report_data(data):
            continue
        result[path.relative_to(root).as_posix()] = data
    return result


def tree_digest(root, exclude=(DUMP_INFO,)) -> str:
    """sha256 по `путь NUL байты` — как в 1c-fixtures."""
    return files_digest(tree_files(root, exclude))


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
