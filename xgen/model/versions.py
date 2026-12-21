"""Профили версий: платформа → формат выгрузки и XDTO-модель из ресурсов.

Таблица `data/versions.json` — единственное место, куда добавляется строка
при выходе новой платформы. Всё остальное (виды, свойства, перечисления)
читается из `bin/*_root.res` установленной платформы.
"""

from __future__ import annotations

import json
from functools import lru_cache

from .. import paths
from . import platform, xdto


@lru_cache(maxsize=None)
def table() -> list[dict]:
    path = paths.DATA / "versions.json"
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8")).get("versions") or []


def xml_version(platform_version: str) -> str | None:
    """Формат выгрузки для версии платформы (по самому длинному префиксу)."""
    best = None
    for item in table():
        prefix = item.get("platform") or ""
        if platform_version == prefix or platform_version.startswith(prefix + "."):
            if best is None or len(prefix) > len(best[0]):
                best = (prefix, item.get("xml"))
    return best[1] if best else None


def by_xml(xml_version: str) -> dict:
    for item in table():
        if item.get("xml") == xml_version:
            return item
    return {}


def compatibility(xml_version: str) -> tuple[str | None, str | None]:
    item = by_xml(xml_version)
    return item.get("compatibility"), item.get("extension_compatibility")


def profile(platform_version: str, *, source: str = "platform",
            edt_dir=None) -> dict:
    """Модель и формат выгрузки для установленной платформы или EDT."""
    model = xdto.XDToModel.from_source(
        platform_version, source=source, edt_dir=edt_dir)
    return {
        "platform": platform_version,
        "xml": xml_version(platform_version),
        "kinds": len(model.kinds),
        "child_order": model.child_object_order("Configuration"),
        "sources": model.sources,
        "model": model,
    }


def installed(*, source: str = "platform", edt_dir=None) -> list[dict]:
    """Все установленные платформы (или семейства EDT) с профилем."""
    if source == "edt":
        from . import edt

        try:
            versions = list(reversed(edt.available_families(edt_dir)))
        except edt.EdtError as error:
            return [{"platform": "EDT", "xml": None, "error": str(error)}]
        result = []
        for version in versions:
            try:
                result.append(profile(version, source="edt",
                                      edt_dir=edt_dir))
            except Exception as error:  # noqa: BLE001 - показать, а не упасть
                result.append({"platform": version,
                               "xml": xml_version(version),
                               "error": str(error)})
        return result
    result, seen = [], set()
    for item in platform.describe():
        version = item["version"]
        if version in seen:
            continue
        seen.add(version)
        try:
            result.append(profile(version))
        except Exception as error:  # noqa: BLE001 - показать, а не упасть
            result.append({"platform": version, "xml": xml_version(version),
                           "error": str(error)})
    return result
