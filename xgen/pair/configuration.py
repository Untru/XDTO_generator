"""Парная матрица корня конфигурации.

Свойство `Configuration` меняет всю конфигурацию, поэтому одна общая пара
на все свойства невозможна: для каждого свойства строится отдельный каталог
`<case>/left|right`. Внутри обеих сторон один и тот же набор объектов, а
`Configuration.xml` отличается ровно проверяемым свойством.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .. import generate, textio, values, versioning
from ..cases import configuration as configuration_cases


CONFIGURATION_LABELS = ("AllowedIncomingShareRequestTypes",)


def build(dst, model, *, version: str | None = None,
          xml_version: str = "2.20", limit: int | None = None,
          compatibility: str | None = None,
          properties: list[str] | None = None) -> dict:
    root = Path(dst)
    if root.exists():
        shutil.rmtree(root)
    with versioning.use(xml_version), versioning.use_model(model):
        specs = configuration_cases.specs(model, limit=limit)
        base = specs[0]
        wanted = set(properties or CONFIGURATION_LABELS)
        cases = []
        for spec in specs[1:]:
            if spec.get("property") not in wanted:
                continue
            case = spec["name"]
            case_dir = root / case
            for side in ("left", "right"):
                objects = list(spec["helpers"])
                options = {(kind, name): {"modules": False, "help": False,
                                          "external": kind == "Role"}
                           for kind, name in objects}
                generate.build_configuration(
                    case_dir / side, objects, name="Конфигурация", model=model,
                    version=version, xml_version=xml_version,
                    compatibility_mode=compatibility,
                    object_options=options)
            if spec["overrides"]:
                path = case_dir / "right" / "Configuration.xml"
                text = path.read_text(encoding="utf-8-sig")
                try:
                    text = values.apply_overrides(text, spec["overrides"])
                except values.ValuesError as error:
                    cases.append({"name": case, "property": spec["property"],
                                  "error": str(error)})
                    continue
                textio.write_xml(path, text)
            for relative, data in (spec.get("root_files") or {}).items():
                textio.write_binary(case_dir / "right" / relative, data)
            text = (case_dir / "right" / "Configuration.xml").read_text(
                encoding="utf-8-sig")
            left = (case_dir / "left" / "Configuration.xml").read_text(
                encoding="utf-8-sig")
            if text == left:
                cases.append({"name": case, "property": spec["property"],
                              "error": "пустая дельта"})
                continue
            cases.append({
                "name": case,
                "property": spec["property"],
                "value": spec.get("described"),
                "left": (case_dir / "left").relative_to(root).as_posix(),
                "right": (case_dir / "right").relative_to(root).as_posix(),
            })
    excluded = [item for item in cases if item.get("error")]
    document = {
        "schema_version": 1,
        "kind": "Configuration",
        "case": "configuration/pair",
        "objects": len(cases) - len(excluded),
        "cases": cases,
        "excluded": excluded,
        "base": base["name"],
    }
    (root / "pairs.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return document
