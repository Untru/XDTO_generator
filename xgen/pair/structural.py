"""Структурные парные кейсы (`PAIR_MODE.md` §7): rename, child-add/remove/reorder.

Строят `left/` и `right/` с контролируемой идентичностью (общие или свои
`uuid`, имена и порядок детей) и записывают `pair.json` с ожидаемой дельтой
для `/CompareCfg` и `/MergeCfg`.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .. import children as child_data
from .. import generate, identity, versioning
from ..errors import XgenError
from ..proof import digest

CASES = ("rename", "child-add", "child-remove", "child-reorder")
DEFAULT_CHILD = "Attribute"


class StructuralPairError(XgenError):
    """Ошибка сборки структурного парного кейса."""


def _child_entries(kind: str, parent_name: str, child_kind: str,
                   names: list[str]) -> dict:
    list_key = child_data.LISTS.get(child_kind)
    if not list_key:
        raise StructuralPairError("неизвестный вид ребёнка: %s" % child_kind)
    return {
        list_key: [
            child_data.child_data(child_kind, name, kind, parent_name)
            for name in names
        ]
    }


def _render_side(side_dir: Path, kind: str, name: str, uuid: str,
                 marker: str, children: dict | None, *,
                 model=None, version: str | None = None,
                 xml_version: str = "2.20") -> None:
    if side_dir.exists():
        shutil.rmtree(side_dir)
    key = (kind, name)
    generate.build_configuration(
        side_dir, [key], model=model, version=version,
        xml_version=xml_version,
        object_uuids={key: uuid},
        object_synonyms={key: [{"lang": "ru", "content": marker}]},
        object_markers={key: marker},
        object_children={key: children} if children else None)


def _plan(kind: str, case: str, child_kind: str) -> dict:
    if case not in CASES:
        raise StructuralPairError(
            "неизвестный структурный кейс %s; допустимы: %s"
            % (case, ", ".join(CASES)))
    base = identity.variant(kind, "structural", case, role="pair")
    collection = generate.collection_of(kind)
    c1, c2 = child_kind + "1", child_kind + "2"

    if case == "rename":
        left_name = base["name"]
        right_name = left_name + "_Renamed"
        return {
            "left_name": left_name,
            "right_name": right_name,
            "uuid": base["uuid"],
            "marker": base["marker"],
            "identity": {"uuid": "shared", "name": "own",
                         "child_uuids": "shared"},
            "left_children": None,
            "right_children": None,
            "delta": [{
                "file": "%s/%s.xml" % (collection, left_name),
                "right_file": "%s/%s.xml" % (collection, right_name),
                "xml_path": "%s/Properties/Name" % kind,
                "left": left_name,
                "right": right_name,
            }],
            "expected_compare": {"objects": 1, "changed": 1,
                                 "added": 0, "deleted": 0, "order_only": 0},
            "merge_rule": "GetFromSecondConfiguration",
            "allow_deletion": False,
            "object_order": None,
        }

    name = base["name"]
    xml_file = "%s/%s.xml" % (collection, name)
    if case == "child-add":
        left_names, right_names = [c1], [c1, c2]
        expected = {"objects": 1, "changed": 1, "added": 1,
                    "deleted": 0, "order_only": 0}
        allow_deletion, order = False, None
    elif case == "child-remove":
        left_names, right_names = [c1, c2], [c1]
        expected = {"objects": 1, "changed": 1, "added": 0,
                    "deleted": 1, "order_only": 0}
        allow_deletion, order = True, None
    else:  # child-reorder
        left_names, right_names = [c1, c2], [c2, c1]
        expected = {"objects": 1, "changed": 0, "added": 0,
                    "deleted": 0, "order_only": 1}
        allow_deletion, order = False, "GetFromSecondConfiguration"

    return {
        "left_name": name,
        "right_name": name,
        "uuid": base["uuid"],
        "marker": base["marker"],
        "identity": {"uuid": "shared", "name": "shared",
                     "child_uuids": "shared"},
        "left_children": _child_entries(kind, name, child_kind, left_names),
        "right_children": _child_entries(kind, name, child_kind, right_names),
        "delta": [{
            "file": xml_file,
            "xml_path": "%s/ChildObjects/%s" % (kind, child_kind),
            "left": left_names,
            "right": right_names,
        }],
        "expected_compare": expected,
        "merge_rule": "GetFromSecondConfiguration",
        "allow_deletion": allow_deletion,
        "object_order": order,
    }


def build(kind: str, case: str, dst, *, model=None,
          version: str | None = None, xml_version: str = "2.20",
          child_kind: str = DEFAULT_CHILD) -> dict:
    """Собрать один структурный парный кейс (`left/`, `right/`, `pair.json`)."""
    dst = Path(dst)
    collection = generate.collection_of(kind)
    with versioning.use(xml_version):
        plan = _plan(kind, case, child_kind)
        _render_side(dst / "left", kind, plan["left_name"], plan["uuid"],
                     plan["marker"], plan["left_children"],
                     model=model, version=version, xml_version=xml_version)
        _render_side(dst / "right", kind, plan["right_name"], plan["uuid"],
                     plan["marker"], plan["right_children"],
                     model=model, version=version, xml_version=xml_version)

    document = {
        "schema_version": 1,
        "case": "structural/%s" % case,
        "kind": kind,
        "collection": collection,
        "object": {
            "name": plan["left_name"],
            "right_name": plan["right_name"],
            "uuid": plan["uuid"],
        },
        "identity": plan["identity"],
        "delta": plan["delta"],
        "platform_delta": [],
        "expected_compare": plan["expected_compare"],
        "expected_merge": {
            "rule": plan["merge_rule"],
            "relation": "ConfigurationsNotRelated",
            "allow_deletion": plan["allow_deletion"],
            "object_order": plan["object_order"],
            "objects": ["%s.%s" % (kind, plan["left_name"])],
        },
        "sides": {
            "left": {"tree": "left",
                     "inputs_sha256": digest.tree_digest(dst / "left")},
            "right": {"tree": "right",
                      "inputs_sha256": digest.tree_digest(dst / "right")},
        },
    }
    (dst / "pair.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return document


def build_all(kind: str, dst, *, model=None, version: str | None = None,
              xml_version: str = "2.20",
              child_kind: str = DEFAULT_CHILD) -> dict:
    """Собрать все 4 структурных кейса в подкаталоги `<dst>/<case>`."""
    dst = Path(dst)
    results = {}
    for case in CASES:
        results[case] = build(
            kind, case, dst / case, model=model, version=version,
            xml_version=xml_version, child_kind=child_kind)
    return {"schema_version": 1, "kind": kind, "cases": list(CASES),
            "documents": results}
