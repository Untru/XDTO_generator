"""Аудит шаблонов: литеральные значения и GUID — нарушение «пустышки».

Метрика из `TEMPLATES.md`: в шаблоне не должно быть текста между тегами,
кроме подстановок, и не должно быть литеральных идентификаторов.
Структурные элементы (`<xr:LinkByType/>`, `<v:item>`) нарушением не являются.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import paths
from .render import COMMENT_RE, TemplateSet

TEXT_LEAF = re.compile(r">([^<>{}]+)<")
PLACEHOLDER = re.compile(r"\{\{[^}]+\}\}")
GUID = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)


def audit_text(text: str) -> dict:
    """Литеральные листья и GUID в тексте шаблона (без комментариев)."""
    body = COMMENT_RE.sub("", text)
    leaves = [match.group(1).strip() for match in TEXT_LEAF.finditer(body)]
    literals = [leaf for leaf in leaves if leaf and "{{" not in leaf]
    return {
        "chars": len(body),
        "placeholders": len(PLACEHOLDER.findall(body)),
        "leaves": len([leaf for leaf in leaves if leaf]),
        "literals": len(literals),
        "literal_samples": literals[:12],
        "guids": len(GUID.findall(body)),
    }


def audit_file(path: Path) -> dict:
    row = {"file": paths.relative(path)}
    row.update(audit_text(Path(path).read_text(encoding="utf-8")))
    return row


def audit(root: Path = paths.TEMPLATES) -> list[dict]:
    rows = []
    for path in sorted(Path(root).rglob("*.xml")):
        if "assets" in (part.lower() for part in path.parts):
            continue
        rows.append(audit_file(path))
    return rows


def summary(rows: list[dict]) -> dict:
    return {
        "files": len(rows),
        "chars": sum(row["chars"] for row in rows),
        "literals": sum(row["literals"] for row in rows),
        "guids": sum(row["guids"] for row in rows),
        "clean": sum(1 for row in rows if row["literals"] == 0),
        "worst": sorted(rows, key=lambda row: -row["literals"])[:10],
    }


def check_set(root: Path = paths.TEMPLATES) -> None:
    """Загрузить набор шаблонов: ловит дубли имён и битый синтаксис ссылок."""
    TemplateSet(root)


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Аудит шаблонов-пустышек")
    parser.add_argument("--root", type=Path, default=paths.TEMPLATES)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--max-literals", type=int, default=None,
                        help="порог: при превышении вернуть код 1")
    args = parser.parse_args(argv)

    rows = audit(args.root)
    result = summary(rows)
    print("шаблонов: %d, символов: %d" % (result["files"], result["chars"]))
    print("литеральных листьев: %d, литеральных GUID: %d"
          % (result["literals"], result["guids"]))
    print("чистых (0 литералов): %d из %d"
          % (result["clean"], result["files"]))
    print("худшие:")
    for row in result["worst"]:
        print("  %4d  %s" % (row["literals"], row["file"]))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps({"summary": result, "files": rows},
                       ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
    if args.max_literals is not None and result["literals"] > args.max_literals:
        print("порог превышен: %d > %d" % (result["literals"], args.max_literals))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
