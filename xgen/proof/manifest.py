"""Манифест набора: доказательство, проверяемое офлайн."""

from __future__ import annotations

import datetime
import json
import os
from pathlib import Path

SCHEMA = 1


def build(set_name: str, collection: str, *, platform_version: str,
          xml_version: str, ibcmd_sha256: str | None,
          inputs_sha256: str,
          files: list[dict], cf: dict | None, variants: list[dict],
          status: str = "platform_proven", rounds: str = "",
          refusal: str | None = None) -> dict:
    """Собрать документ манифеста `files` — [{path,size,sha256}]."""
    evidence = {
        "status": status,
        "created_on": datetime.date.today().isoformat(),
        "platform_version": platform_version,
        "source_version": xml_version,
        "database_kind": "isolated_file_infobase",
        "rounds": rounds,
        "refusal": refusal,
    }
    if ibcmd_sha256 is not None:
        evidence["ibcmd_sha256"] = ibcmd_sha256
    return {
        "schema_version": SCHEMA,
        "kind": "round_trip",
        "set": set_name,
        "collection": collection,
        "evidence": evidence,
        "inputs_sha256": inputs_sha256,
        "configuration_cf": cf,
        "variants": variants,
        "files": files,
    }


def write(path, document: dict) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path


def _is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if is_junction is not None:
        try:
            if is_junction():
                return True
        except OSError:
            pass
    try:
        attributes = getattr(os.lstat(path), "st_file_attributes", 0)
    except OSError:
        return False
    return bool(attributes & 0x400)


def safe_target(base, path) -> Path:
    """Проверить, что целевой файл записи физически внутри `base`."""
    base = Path(base)
    target = Path(path)
    base_resolved = base.resolve()
    parent = target.parent.resolve()
    if parent != base_resolved and base_resolved not in parent.parents:
        raise ValueError("цель записи вне набора: %s" % target)
    if os.path.lexists(str(target)):
        if _is_link(target):
            raise ValueError("цель записи является ссылкой: %s" % target)
        if target.is_dir():
            raise ValueError("цель записи является каталогом: %s" % target)
    resolved = target.resolve()
    if resolved != base_resolved and base_resolved not in resolved.parents:
        raise ValueError("цель записи вне набора: %s" % target)
    return target


def write_within(base, path, document: dict) -> Path:
    return write(safe_target(base, path), document)


def copy_within(base, source, target) -> Path:
    import shutil

    target = safe_target(base, target)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return target


def read(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def collect_files(set_dir, exclude=("manifest.json",)) -> list[dict]:
    """Файлы набора для `files`: путь, размер, sha256."""
    from . import digest

    excluded = set(exclude)
    return [
        {"path": path, "size": len(data), "sha256": digest.sha256(data)}
        for path, data in digest.tree_files(set_dir).items()
        if path not in excluded
    ]


def _verify_file_records(base: Path, document: dict) -> None:
    from ..proof.digest import file_sha256

    for item in document.get("files", []):
        relative = Path(str(item["path"]))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("недопустимый путь файла: %s" % item["path"])
        path = base / relative
        if not path.is_file():
            raise ValueError("нет файла: %s" % item["path"])
        if file_sha256(path) != item["sha256"]:
            raise ValueError("изменён файл: %s" % item["path"])
        if item.get("size") is not None \
                and path.stat().st_size != item["size"]:
            raise ValueError("неверный размер файла: %s" % item["path"])


def verify_files(set_dir, document: dict) -> None:
    """Офлайн-проверка: файлы манифеста и вложенного `configuration`."""
    set_dir = Path(set_dir)
    _verify_file_records(set_dir, document)
    configuration = document.get("configuration")
    if isinstance(configuration, dict) and configuration.get("files"):
        relative = Path(str(configuration.get("path") or "Configuration"))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("недопустимый путь configuration: %s" % relative)
        _verify_file_records(set_dir / relative, configuration)
