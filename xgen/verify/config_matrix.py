"""Сравнение вариантов корня: base против каждого свойства через /CompareCfg."""

from __future__ import annotations

import json
from pathlib import Path

from ..platform import compare_report
from ..proof import digest
from . import pair


def read_manifest(set_dir: Path) -> dict:
    path = Path(set_dir) / "_manifest.json"
    if not path.is_file():
        raise FileNotFoundError("нет _manifest.json: %s" % path)
    return json.loads(path.read_text(encoding="utf-8"))


def _stored_external_saved(set_dir: Path, item: dict,
                           case_work: Path) -> bool:
    root_files = list(item.get("root_files") or [
        "Ext/StandaloneConfigurationContent.bin"])
    platform_root = Path(case_work) / "right_platform"
    if not platform_root.is_dir():
        raise ValueError("нет платформенной выгрузки: %s" % platform_root)
    for relative in root_files:
        source = set_dir / item["name"] / relative
        exported = platform_root / relative
        if not source.is_file() or not exported.is_file():
            return False
        if digest.file_sha256(source) != digest.file_sha256(exported):
            return False
    return True


def verify_matrix(ibcmd, designer_exe, set_dir, work, *,
                  property_name: str | None = None,
                  report_type: str = "Brief") -> dict:
    """Сравнить base с вариантами; вернуть отчёт по каждому свойству."""
    set_dir = Path(set_dir).resolve()
    work = Path(work).resolve()
    document = read_manifest(set_dir)
    cases = [item for item in document["cases"]
             if item.get("property") is not None]
    if property_name:
        cases = [item for item in cases
                 if item["property"] == property_name]
    base = next((item for item in document["cases"]
                 if item.get("property") is None), None)
    if base is None:
        raise ValueError("в матрице нет базовой конфигурации")

    entries = []
    for item in cases:
        case_work = work / item["name"]
        entry = {
            "name": item["name"],
            "property": item["property"],
            "value": item.get("value"),
            "expected": item.get("expected", "stored"),
            "root_field": item.get("root_field"),
            "root_files": list(item.get("root_files") or []),
            "status": "error",
            "properties": [],
        }
        try:
            pair.compare_sides(
                ibcmd, designer_exe, set_dir / base["name"],
                set_dir / item["name"], case_work,
                report_name="compare.txt", report_type=report_type)
            report = compare_report.read_report(case_work / "compare.txt")
            root = report.get("configuration") or {}
            properties = root.get("properties") or []
            entry["properties"] = [
                {"name": prop["name"], "state": prop.get("state")}
                for prop in properties
            ]
            if properties:
                entry["status"] = "changed"
            elif item.get("value") == "empty" or entry["expected"] == "absent":
                entry["status"] = "equal"
            elif entry["expected"] == "stored_external":
                entry["status"] = (
                    "stored_external"
                    if _stored_external_saved(set_dir, item, case_work)
                    else "ignored")
            elif entry["expected"] in ("dropped", "input_only"):
                entry["status"] = entry["expected"]
            else:
                # /CompareCfg не показал разницы, хотя XML варианта
                # отличается: свойство платформой не сравнивается.
                entry["status"] = "ignored"
        except Exception as error:  # noqa: BLE001 - отчёт по каждому кейсу
            entry["status"] = "error"
            entry["error"] = str(error)
        entries.append(entry)

    result = {
        "schema_version": 1,
        "kind": "configuration-pairs",
        "set": str(set_dir),
        "base": base["name"],
        "cases": entries,
        "changed": sum(1 for item in entries
                       if item["status"] == "changed"),
        "equal": sum(1 for item in entries if item["status"] == "equal"),
        "ignored": sum(1 for item in entries
                       if item["status"] == "ignored"),
        "dropped": sum(1 for item in entries
                       if item["status"] == "dropped"),
        "input_only": sum(1 for item in entries
                          if item["status"] == "input_only"),
        "stored_external": sum(1 for item in entries
                               if item["status"] == "stored_external"),
        "errors": sum(1 for item in entries if item["status"] == "error"),
    }
    (set_dir / "compare.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return result
