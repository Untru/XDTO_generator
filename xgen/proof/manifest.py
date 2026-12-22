"""Манифест набора: доказательство, проверяемое офлайн."""

from __future__ import annotations

import datetime
import json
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


def read(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def verify_files(set_dir, document: dict) -> None:
    """Офлайн-проверка: каждый файл манифеста на месте и не изменён."""
    from ..proof.digest import file_sha256

    set_dir = Path(set_dir)
    for item in document.get("files", []):
        path = set_dir / item["path"]
        if not path.is_file():
            raise ValueError("нет файла: %s" % item["path"])
        if file_sha256(path) != item["sha256"]:
            raise ValueError("изменён файл: %s" % item["path"])
