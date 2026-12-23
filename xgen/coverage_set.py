"""Покрытие по фактическому набору: что реально собрано и доказано.

Модельный режим `coverage` отвечает «что умеем»: у внешнего свойства есть
продюсер. Этот режим отвечает «что проверено»: в наборе есть кейс тела,
файл на месте, набор доказан платформой (`manifest.json`).

Статусы тела:

* `proven` — кейс есть, файл есть, набор доказан;
* `generated` — кейс и файл есть, доказательства нет;
* `absent` — кейс в состоянии «файла нет» (control);
* `case_without_file` — кейс заявлен, файла нет (дефект генерации);
* `producer` — продюсер умеет, кейса в наборе нет;
* `optional` — сознательно не пишем, причина в данных;
* `unknown` — ни продюсера, ни кейса.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from xml.sax.saxutils import unescape

from . import paths
from .bodies import files as body_files

MARKER = re.compile(r"<v8:content>(\{.*?\})</v8:content>", re.S)

# Свойство внешнего тела -> файлы относительно каталога объекта.
PROPERTY_FILES = {
    "AdditionalIndexes": ("Ext/AdditionalIndexes.xml",),
    "Rights": ("Ext/Rights.xml",),
    "Picture": ("Ext/Picture.xml", "Ext/Picture/Picture.zip"),
    "Template": ("Ext/Template.xml",),
    "Schedule": ("Ext/Schedule.xml",),
    "Content": ("Ext/Content.xml", "Ext/StandaloneConfigurationContent.bin"),
    "WSDefinition": ("Ext/WSDefinition.xml",),
    "Predefined": ("Ext/Predefined.xml",),
    "Help": ("Ext/Help.xml",),
    "Form": ("Ext/Form.xml", "Ext/Form.bin"),
    "Style": ("Ext/Style.xml",),
    "CommandInterface": ("Ext/CommandInterface.xml",),
    "Package": ("Ext/Package.bin",),
    "Aggregates": ("Ext/Aggregates.xml",),
    "Flowchart": ("Ext/Flowchart.xml",),
    "ParentConfigurations": ("Ext/ParentConfigurations.bin",),
    "MobileClientSignature": ("Ext/MobileClientSignature.bin",),
    "MobileClientSign": ("Ext/MobileClientSignature.bin",),
    "HomePageWorkArea": ("Ext/HomePageWorkArea.xml",),
    "StartPageWorkingArea": ("Ext/HomePageWorkArea.xml",),
    "MainSectionCommandInterface": ("Ext/MainSectionCommandInterface.xml",),
    "MainSectionPicture": ("Ext/MainSectionPicture.xml",
                           "Ext/MainSectionPicture/Picture.png"),
    "ClientApplicationInterface": ("Ext/ClientApplicationInterface.xml",),
    "Logo": ("Ext/Logo.xml", "Ext/Logo/Picture.png"),
    "Splash": ("Ext/Splash.xml", "Ext/Splash/Picture.png"),
    "Interface": ("Ext/Interface.bin",),
}


def collections() -> dict[str, str]:
    path = paths.DATA / "kinds" / "collections.json"
    return json.loads(path.read_text(encoding="utf-8"))["collections"]


def _markers(object_xml: Path) -> dict:
    if not object_xml.is_file():
        return {}
    text = object_xml.read_text(encoding="utf-8-sig", errors="replace")
    match = MARKER.search(text)
    if match is None:
        return {}
    try:
        return json.loads(unescape(match.group(1)))
    except ValueError:
        return {}


def _expected_files(property_name: str) -> tuple[str, ...]:
    if property_name.endswith("Module"):
        return ("Ext/%s.bsl" % property_name,)
    return PROPERTY_FILES.get(property_name, ())


def _producer(kind: str, property_name: str) -> bool:
    if property_name.endswith("Module"):
        return True
    producers = dict(body_files.PRODUCERS)
    if property_name == "AdditionalIndexes":
        owners = body_files.additional_indexes_settings().get("owners") or {}
        return kind in owners
    return property_name in producers


def _optional(property_name: str) -> bool:
    return property_name in (body_files.settings().get("optional") or [])


def _proven(set_dir: Path) -> bool:
    from .proof import manifest

    path = set_dir / "manifest.json"
    if not path.is_file():
        return False
    try:
        document = manifest.read(path)
        manifest.verify_files(set_dir, document)
    except (OSError, ValueError, KeyError):
        return False
    return document.get("evidence", {}).get("status") == "platform_proven"


def scan(set_dir) -> dict:
    """Собрать факты набора: коллекции, кейсы тел, файлы тел."""
    set_dir = Path(set_dir)
    result = {"collections": {}, "cases": {}, "files": set()}
    for collection in sorted(p for p in set_dir.iterdir() if p.is_dir()):
        if collection.name in ("Ext", "Languages"):
            continue
        objects = sorted(collection.glob("*.xml"))
        if not objects:
            continue
        result["collections"][collection.name] = [path.stem for path in objects]
        for path in objects:
            marker = _markers(path)
            if marker.get("role") != "body":
                continue
            prop = str(marker.get("property") or "")
            if not prop.startswith("Body."):
                continue
            key = (marker.get("kind"), prop[5:])
            result["cases"].setdefault(key, set()).add(
                str(marker.get("value") or ""))
            for relative in _expected_files(prop[5:]):
                target = collection / path.stem / relative
                if target.is_file():
                    result["files"].add((marker.get("kind"), prop[5:]))
                    break
    return result


def report(model, set_dir) -> dict:
    set_dir = Path(set_dir)
    facts = scan(set_dir)
    proven = _proven(set_dir)
    kind_by_collection = {value: key for key, value in collections().items()}
    statuses = {"proven": 0, "generated": 0, "absent": 0,
                "case_without_file": 0, "producer": 0, "optional": 0,
                "unknown": 0}
    rows = []
    for collection, names in sorted(facts["collections"].items()):
        kind = kind_by_collection.get(collection)
        if kind is None:
            continue
        row = {"kind": kind, "collection": collection,
               "objects": len(names), "external": {}}
        for prop in model.properties(kind):
            if prop.type_name != "ExternalProperty":
                continue
            name = prop.name
            cases = facts["cases"].get((kind, name)) or set()
            has_file = (kind, name) in facts["files"]
            non_absent = cases - {"absent"}
            if non_absent and has_file:
                status = "proven" if proven else "generated"
            elif non_absent and not has_file:
                status = "case_without_file"
            elif cases:
                status = "absent"
            elif _producer(kind, name):
                status = "producer"
            elif _optional(name):
                status = "optional"
            else:
                status = "unknown"
            statuses[status] += 1
            row["external"][name] = {
                "producer": _producer(kind, name),
                "cases": sorted(cases),
                "file": has_file,
                "status": status,
            }
        rows.append(row)
    total = sum(statuses.values())
    return {
        "schema_version": 1,
        "mode": "set",
        "set": str(set_dir),
        "proven": proven,
        "external_total": total,
        "statuses": statuses,
        "rows": rows,
        "notes": [] if proven else
        ["набор не доказан: manifest.json отсутствует или не сходится"],
    }


def summary_lines(document: dict) -> list[str]:
    statuses = document["statuses"]
    lines = [
        "набор: %s, доказан: %s" % (
            document["set"], "да" if document["proven"] else "нет"),
        "внешних свойств в наборе: %d" % document["external_total"],
        "  proven %(proven)d, generated %(generated)d, absent %(absent)d"
        % statuses,
        "  producer %(producer)d, optional %(optional)d, unknown %(unknown)d"
        "  (case_without_file %(case_without_file)d)" % statuses,
    ]
    for note in document.get("notes") or []:
        lines.append(note)
    for row in document["rows"]:
        gaps = [name for name, item in row["external"].items()
                if item["status"] in ("producer", "case_without_file",
                                      "unknown")]
        if gaps:
            lines.append("  %-26s %s" % (row["kind"], ", ".join(gaps[:6])))
    return lines
