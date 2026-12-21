"""Поиск установленной платформы 1С: каталог `bin` с ресурсными бандлами.

Абсолютных литералов нет: корни берутся из окружения (`ProgramFiles`,
`ProgramFiles(x86)`) либо из `XGEN_PLATFORM_BIN`. Версия — параметр, а не
константа (`GOAL.md`, F7).
"""

from __future__ import annotations

import os
from pathlib import Path

MARKER = "backend_root.res"
IBCMD = "ibcmd.exe"
DESIGNER = "1cv8.exe"


class PlatformError(ValueError):
    """Платформа не найдена или неполна."""


def _as_bin(path: Path) -> Path:
    return path if (path / MARKER).is_file() else path / "bin"


def version_key(text: str) -> tuple:
    parts = []
    for chunk in text.split("."):
        parts.append(int(chunk) if chunk.isdigit() else -1)
    return tuple(parts)


def candidates() -> list[Path]:
    """Каталоги `bin`, где есть ресурсные бандлы платформы."""
    roots: list[Path] = []
    env = os.environ.get("XGEN_PLATFORM_BIN")
    if env:
        roots.append(Path(env))
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(variable)
        if not base:
            continue
        folder = Path(base) / "1cv8"
        if folder.is_dir():
            roots.extend(sorted(path for path in folder.iterdir() if path.is_dir()))
    found = []
    for root in roots:
        try:
            binary = _as_bin(root)
        except OSError:
            continue
        if (binary / MARKER).is_file():
            found.append(binary)
    # По убыванию версии: первым идёт самый свежий установленный билд.
    return sorted(set(found), key=lambda path: version_key(path.parent.name),
                  reverse=True)


def find(version: str | None = None) -> Path:
    """Каталог `bin` выбранной (или самой свежей) платформы."""
    bins = candidates()
    if not bins:
        raise PlatformError(
            "платформа 1С не найдена: задайте XGEN_PLATFORM_BIN или --version")
    if version:
        for path in bins:
            if path.parent.name == version:
                return path
        available = ", ".join(path.parent.name for path in bins)
        raise PlatformError("нет платформы %s; установлены: %s" % (version, available))
    return bins[0]


def _profiles() -> list[tuple[str, str]]:
    """Пары `(формат выгрузки, версия платформы)` из `data/versions.json`."""
    import json

    from .. import paths

    document = json.loads(
        (paths.DATA / "versions.json").read_text(encoding="utf-8"))
    return [(item["xml"], item["platform"])
            for item in document["versions"]]


def version_for_xml(xml_version: str | None = None) -> str:
    """Установленный билд платформы, чья выгрузка даёт `xml_version`.

    «Самая свежая» платформа не годится: 8.5.1 выгружает 2.21, и набор
    в 2.20 после re-export перестаёт совпадать. Формат — свойство
    платформы, поэтому версию берём из `data/versions.json`.
    """
    wanted = xml_version or "2.20"
    profiles = _profiles()
    for xml, platform_version in profiles:
        if xml != wanted:
            continue
        for path in candidates():
            name = path.parent.name
            if name == platform_version or name.startswith(platform_version + "."):
                return name
        available = ", ".join(path.parent.name for path in candidates())
        raise PlatformError(
            "нет платформы %s для формата %s; установлены: %s"
            % (platform_version, wanted, available))
    raise PlatformError("формат %s не описан в data/versions.json" % wanted)


def executable(binary: Path, name: str) -> Path:
    path = Path(binary) / name
    if not path.is_file():
        raise PlatformError("нет %s в %s" % (name, binary))
    return path


def _find_executable(version: str | None, name: str) -> Path:
    """Исполняемый файл в любом установленном корне версии.

    `find()` может вернуть `Program Files (x86)`, где есть XDTO-ресурсы,
    но нет `ibcmd.exe`; тогда берём тот же билд из `Program Files`.
    """
    bins = [path for path in candidates()
            if not version or path.parent.name == version]
    for binary in bins:
        candidate = binary / name
        if candidate.is_file():
            return candidate
    if not bins:
        find(version)  # поднимет понятную ошибку «нет платформы»
    return executable(find(version), name)


def ibcmd(version: str | None = None) -> Path:
    """`ibcmd.exe` выбранного билда; без версии — билд текущего формата.

    Умолчание «самая свежая» здесь опасно: `gen pair` без `--version`
    собирал бы `.cf` на 8.5.1, а набор — в 2.20, и re-export платформы
    давал бы 2.21 (все файлы «different»).
    """
    return _find_executable(version or version_for_xml(), IBCMD)


def designer(version: str | None = None) -> Path:
    """`1cv8.exe` выбранного билда; без версии — билд текущего формата."""
    return _find_executable(version or version_for_xml(), DESIGNER)


def describe() -> list[dict]:
    return [{"version": path.parent.name, "bin": str(path)} for path in candidates()]
