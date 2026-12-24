"""Безопасные имена и пути индексов пар."""

from __future__ import annotations

import re
from pathlib import Path

BACKSLASH = chr(92)
SAFE_COMPONENT = re.compile(r'^[^<>:"/|?*\x00-\x1f]+$')


class PairIndexError(ValueError):
    """Индекс пары содержит недопустимое имя или путь."""


def resolve_within(root, path, label: str = "путь") -> Path:
    """Разрешить путь и убедиться, что symlink/junction не вывел из root."""
    root_resolved = Path(root).resolve()
    try:
        resolved = Path(path).resolve()
    except (OSError, RuntimeError) as error:
        raise PairIndexError("%s не разрешается: %s" % (label, error)) from error
    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise PairIndexError(
            "%s вне разрешённого корня %s: %s"
            % (label, root, path))
    return resolved


def safe_component(value) -> bool:
    if not isinstance(value, str) or value in ("", ".", ".."):
        return False
    if value != value.strip() or value.endswith("."):
        return False
    if BACKSLASH in value:
        return False
    return SAFE_COMPONENT.fullmatch(value) is not None


def safe_relative(value) -> bool:
    if not isinstance(value, str) or not value:
        return False
    if value.startswith(("/", BACKSLASH)) or BACKSLASH in value \
            or ":" in value:
        return False
    return all(safe_component(part) for part in value.split("/"))


def validate_cases(cases, *, allow_empty: bool = False,
                   paths: bool = False) -> None:
    if not isinstance(cases, list):
        raise PairIndexError("cases должен быть списком")
    if not cases and not allow_empty:
        raise PairIndexError("в наборе нет кейсов")
    names = set()
    for item in cases:
        if not isinstance(item, dict):
            raise PairIndexError("кейс должен быть объектом")
        name = item.get("name")
        if not safe_component(name):
            raise PairIndexError("недопустимое имя кейса: %r" % (name,))
        if name in names:
            raise PairIndexError("повторяющееся имя кейса: %s" % name)
        names.add(name)
        if paths:
            for side in ("left", "right"):
                relative = item.get(side)
                if relative is None:
                    continue
                if not safe_relative(relative) \
                        or relative.split("/", 1)[0] != name:
                    raise PairIndexError(
                        "недопустимый путь %s кейса %s: %r"
                        % (side, name, relative))
            for field in ("left_files", "right_files"):
                relatives = item.get(field)
                if relatives is None:
                    continue
                if not isinstance(relatives, list) \
                        or any(not safe_relative(value)
                               for value in relatives):
                    raise PairIndexError(
                        "недопустимый список файлов %s кейса %s: %r"
                        % (field, name, relatives))


def validate_matrix_index(document: dict) -> dict:
    if not isinstance(document, dict) \
            or document.get("case") != "matrix/pair":
        raise PairIndexError("это не манифест парной матрицы")
    validate_cases(document.get("cases"), allow_empty=True)
    declaration = document.get("configuration")
    if declaration is not None:
        if not isinstance(declaration, dict):
            raise PairIndexError("configuration должен быть объектом")
        path = declaration.get("path")
        if not safe_relative(path):
            raise PairIndexError(
                "недопустимый configuration.path: %r" % (path,))
        if "cases" in declaration:
            validate_cases(declaration["cases"], allow_empty=True, paths=True)
    return document


def validate_configuration_index(document: dict) -> dict:
    if not isinstance(document, dict) \
            or document.get("case") != "configuration/pair":
        raise PairIndexError("это не пары Configuration")
    validate_cases(document.get("cases"), paths=True)
    return document
