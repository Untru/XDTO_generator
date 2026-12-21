"""Digest матрицы: регресс-эталон без записи выгрузки на диск.
Матрица считается в памяти (`generate.matrix`), тексты кодируются политикой
`textio` и хешируются. На диск пишется только JSON-эталон и только по
`xgen digest --write`.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from . import generate, textio
SCHEMA = 1
def _payload(spec: dict, text: str) -> bytes:
    """Канонический поток варианта: спецификация + байты файлов."""
    digest = hashlib.sha256()
    meta = {key: spec.get(key) for key in
            ("name", "property", "marker", "uuid", "synonym", "type")}
    digest.update(json.dumps(meta, sort_keys=True, ensure_ascii=False,
                             default=str).encode("utf-8"))
    digest.update(b"\0")
    digest.update(textio.encode_xml(text))
    for relative, body in sorted((spec.get("extra_files") or {}).items()):
        digest.update(relative.encode("utf-8") + b"\0")
        digest.update(body if isinstance(body, bytes)
                      else textio.encode_body(relative, body))
        digest.update(b"\0")
    return digest.digest()
def kind_digest(model, kind: str, rules: dict, limit: int | None = None):
    """(count, sha256, {case: sha256}) для одного вида."""
    cases = generate.matrix(model, kind, kind + "_Base", rules=rules,
                            limit=limit)
    aggregate, hashes = hashlib.sha256(), {}
    for spec, text in cases:
        case_hash = _payload(spec, text).hex()
        name = spec.get("name") or "?"
        if name in hashes:
            name = "%s#%d" % (name, len(hashes))
        hashes[name] = case_hash
        aggregate.update(name.encode("utf-8") + b"\0" + bytes.fromhex(case_hash))
    return len(cases), aggregate.hexdigest(), hashes
def compute(model, kinds, *, limit: int | None, rules: dict,
            platform_version: str, xml_version: str) -> dict:
    document = {"schema_version": SCHEMA, "platform_version": platform_version,
                "xml_version": xml_version, "kinds": {}, "errors": {}}
    for kind in kinds:
        try:
            count, sha, hashes = kind_digest(model, kind, rules, limit)
        except Exception as error:  # noqa: BLE001 - эталон фиксирует и отказы
            document["errors"][kind] = "%s: %s" % (type(error).__name__, error)
            continue
        document["kinds"][kind] = {"count": count, "sha256": sha,
                                   "cases": hashes}
    return document
def write(document: dict, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path
def read(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
def compare(stored: dict, current: dict, limit: int = 10,
            only=None) -> dict:
    """Сравнить эталон и текущую матрицу; вернуть отчёт."""
    report = {
        "version_mismatch": (
            stored.get("platform_version") != current.get("platform_version")
            or stored.get("xml_version") != current.get("xml_version")),
        "stored_version": stored.get("platform_version"),
        "current_version": current.get("platform_version"),
        "kinds": {}, "ok": True,
    }
    old_kinds = stored.get("kinds") or {}
    new_kinds = current.get("kinds") or {}
    selected = sorted(set(old_kinds) | set(new_kinds))
    if only is not None:
        selected = [kind for kind in selected if kind in set(only)]
    for kind in selected:
        old, new = old_kinds.get(kind), new_kinds.get(kind)
        if old is None or new is None:
            report["ok"] = False
            report["kinds"][kind] = {
                "status": "added" if old is None else "removed"}
            continue
        old_cases, new_cases = old.get("cases") or {}, new.get("cases") or {}
        changed = [name for name in sorted(set(old_cases) & set(new_cases))
                   if old_cases[name] != new_cases[name]]
        added = sorted(set(new_cases) - set(old_cases))
        removed = sorted(set(old_cases) - set(new_cases))
        if (old.get("sha256") == new.get("sha256")
                and old.get("count") == new.get("count")
                and not (changed or added or removed)):
            continue
        report["ok"] = False
        report["kinds"][kind] = {
            "status": "changed", "count": [old.get("count"), new.get("count")],
            "changed": changed[:limit], "added": added[:limit],
            "removed": removed[:limit]}
    if (stored.get("errors") or {}) != (current.get("errors") or {}):
        report["ok"] = False
        report["errors"] = {"old": stored.get("errors") or {},
                            "new": current.get("errors") or {}}
    return report
def summary_lines(report: dict) -> list[str]:
    lines = []
    if report["version_mismatch"]:
        lines.append("версия эталона %s, текущая %s — сравнение условное"
                     % (report["stored_version"], report["current_version"]))
    if report["ok"]:
        return lines + ["digest: изменений нет"]
    for kind, item in sorted(report["kinds"].items()):
        if item["status"] != "changed":
            lines.append("%s: %s" % (kind, item["status"]))
            continue
        lines.append("%s: count %s -> %s"
                     % (kind, item["count"][0], item["count"][1]))
        for key in ("changed", "added", "removed"):
            if item[key]:
                lines.append("  %s: %s" % (key, ", ".join(item[key])))
    if report.get("errors"):
        lines.append("ошибки генерации изменились")
    return lines
