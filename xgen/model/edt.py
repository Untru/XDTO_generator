"""Альтернативный источник XDTO-модели: ресурсы EDT ``*.xdto``.

В поставке EDT файлы XDTO лежат в JAR-плагинах
``com._1c.g5.v8.dt.platform_v<версия>_*.jar`` по пути
``resources/v<версия>/xdto/``. Их формат совпадает с ``model.xdto`` из
``*_root.res`` установленной платформы. Каталог EDT задаётся ``edt_dir``
(CLI ``--edt-dir``) или окружением ``XGEN_EDT_DIR``.
"""

from __future__ import annotations

import os
import re
import zipfile
from pathlib import Path

from ..errors import XgenError

ENV_DIR = "XGEN_EDT_DIR"
PREFIX = "com._1c.g5.v8.dt.platform_v"
MODEL_FILES = ("backend.xdto", "xdto.xdto", "enums.xdto", "mngcore.xdto")
_JAR_RE = re.compile(r"^com\._1c\.g5\.v8\.dt\.platform_v(.+?)_[^/\\]*\.jar$")


class EdtError(XgenError):
    """Ресурсы EDT не найдены, не читаются или не содержат XDTO."""


def _version_key(text: str) -> tuple:
    return tuple(int(part) if part.isdigit() else -1
                 for part in text.split("."))


def family(version: str) -> str:
    """Семейство версии платформы: ``8.3.27.2170`` -> ``8.3.27``."""
    parts = str(version or "").strip().split(".")
    if len(parts) < 3 or not all(part.isdigit() for part in parts[:3]):
        raise EdtError("версия должна быть вида X.Y.Z[.build]: %r" % (version,))
    return ".".join(parts[:3])


def plugins_dir(edt_dir=None) -> Path:
    """Каталог ``plugins`` EDT (принимает корень поставки, ``data``, ``plugins``)."""
    raw = edt_dir or os.environ.get(ENV_DIR)
    if not raw:
        raise EdtError("каталог EDT не задан: укажите --edt-dir или %s" % ENV_DIR)
    root = Path(raw)
    for candidate in (root / "data" / "plugins", root / "plugins", root):
        if candidate.is_dir() and any(
                _JAR_RE.match(path.name) for path in candidate.glob("*.jar")):
            return candidate
    raise EdtError("в %s нет JAR-плагинов EDT %s*" % (root, PREFIX))


def available_families(edt_dir=None) -> list[str]:
    """Семейства версий, для которых в EDT есть плагин платформы."""
    root = plugins_dir(edt_dir)
    families = {match.group(1) for path in root.glob(PREFIX + "*.jar")
                if (match := _JAR_RE.match(path.name))}
    return sorted(families, key=_version_key)


def latest_family(edt_dir=None) -> str:
    families = available_families(edt_dir)
    if not families:
        raise EdtError("в %s нет плагинов %s*"
                       % (plugins_dir(edt_dir), PREFIX))
    return families[-1]


def _jar_for(root: Path, family_name: str) -> Path:
    prefix = "%s%s_" % (PREFIX, family_name)
    jars = sorted(path for path in root.glob(prefix + "*.jar")
                  if path.is_file() and _JAR_RE.match(path.name))
    if not jars:
        available = ", ".join(available_families(root)) or "нет"
        raise EdtError("нет EDT-бандла для версии %s; доступны: %s"
                       % (family_name, available))
    return jars[-1]


def documents(edt_dir=None, version: str | None = None) -> list[tuple[str, bytes]]:
    """Четыре XDTO-документа из EDT-плагина: ``[(источник, байты), ...]``."""
    root = plugins_dir(edt_dir)
    family_name = family(version) if version else latest_family(edt_dir)
    jar = _jar_for(root, family_name)
    prefix = "resources/v%s/xdto/" % family_name
    result: list[tuple[str, bytes]] = []
    try:
        with zipfile.ZipFile(jar) as archive:
            names = set(archive.namelist())
            for filename in MODEL_FILES:
                entry = prefix + filename
                if entry not in names:
                    raise EdtError("в %s нет %s" % (jar.name, entry))
                result.append(("%s!%s" % (jar.name, entry), archive.read(entry)))
    except (OSError, zipfile.BadZipFile) as error:
        raise EdtError("не читается JAR EDT %s: %s" % (jar, error)) from error
    return result
