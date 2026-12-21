"""Пара конфигураций с одной identity: генерация и проверка дельты.

Задача (`PAIR_MODE.md`): один объект, тот же `uuid` и имя, отличие ровно
в значении проверяемых свойств. Такая пара проверяет платформенное
сравнение/объединение, а не «добавлен/удалён».
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import generate, values
from ..errors import XgenError
from ..proof import digest

PROPERTIES = re.compile(r"<Properties>(.*?)</Properties>", re.S)
ELEMENT = re.compile(r"<([\w:]+)(?:\s[^<>]*)?>(.*?)</\1>", re.S)


class PairError(XgenError):
    """Пара не собрана или дельта не совпала."""


def _property_text(text: str, name: str) -> str | None:
    block = PROPERTIES.search(text)
    if block is None:
        return None
    for match in ELEMENT.finditer(block.group(1)):
        if match.group(1).split(":")[-1] == name:
            return match.group(2)
    return None


def plan_case(kind: str, prop: str, left_value: dict, right_value: dict,
              model=None, rules: dict | None = None) -> dict:
    """Общие данные кейса: identity, companions и текстовые значения.

    Вынесено из `build`, чтобы одиночная пара и парная матрица считали
    дельту и маркер одинаково (правило «один вариант — одно свойство»).
    """
    from .. import identity
    from ..cases import variants

    left_text = values.describe(left_value)
    right_text = values.describe(right_value)
    rules = rules or variants.load_rules()
    left_pair = variants.companions(kind, prop, left_text, rules)
    right_pair = variants.companions(kind, prop, right_text, rules)
    if left_pair != right_pair:
        raise PairError(
            "значения требуют разных парных свойств (%r vs %r): "
            "пара не может отличаться только проверяемым свойством"
            % (left_pair, right_pair))
    case = identity.pair(kind, prop, left_text, right_text,
                         companions=left_pair or None)
    return {"identity": case, "companions": left_pair or {},
            "left_text": left_text, "right_text": right_text}


def write_overrides(path, overrides, owner: str | None = None) -> None:
    """Применить готовый список переопределений к файлу объекта."""
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    normalized = [item if isinstance(item, dict)
                  else {"property": item[0], "value": item[1]}
                  for item in overrides]
    try:
        changed = values.apply_overrides(text, normalized)
    except values.ValuesError as error:
        raise PairError(str(error)) from error
    if owner:
        changed = changed.replace(values.OWNER_TOKEN, owner)
    path.write_text("\ufeff" + changed.lstrip("\ufeff"), encoding="utf-8")


def write_side(path, model, kind: str, prop: str, value: dict,
               companions: dict) -> None:
    """Записать значение свойства (и companions) в готовый файл объекта."""
    from ..cases import variants

    overrides = [{"property": name,
                  "value": variants.companion_value(model, kind, name, raw)}
                 for name, raw in companions.items()]
    overrides.append({"property": prop, "value": value})
    write_overrides(path, overrides)


def build(kind: str, name: str | None, prop: str, left_value: dict,
          right_value: dict, dst, model=None, version: str | None = None,
          xml_version: str = "2.20") -> dict:
    """Собрать `left` и `right` с общей identity и заявленной дельтой.

    Идентичность — от маркера кейса (оба значения), поэтому обе стороны
    получают один и тот же `uuid` и имя; различаются только деревом.
    """
    planned = plan_case(kind, prop, left_value, right_value, model=model)
    case = planned["identity"]
    name = case["name"]
    dst = Path(dst)
    left_dir, right_dir = dst / "left", dst / "right"
    for directory in (left_dir, right_dir):
        if directory.exists():
            import shutil
            shutil.rmtree(directory)
    uuids = {(kind, name): case["uuid"]}
    synonyms = {(kind, name): [{"lang": "ru", "content": case["marker"]}]}
    markers = {(kind, name): case["marker"]}
    for directory in (left_dir, right_dir):
        generate.build_configuration(directory, [(kind, name)], model=model,
                                     version=version, xml_version=xml_version,
                                     object_uuids=uuids,
                                     object_synonyms=synonyms,
                                     object_markers=markers)
    collection = generate.collection_of(kind)
    file = Path(collection) / ("%s.xml" % name)
    for directory, value in ((left_dir, left_value), (right_dir, right_value)):
        write_side(directory / file, model, kind, prop, value,
                   planned["companions"])

    left_text = (left_dir / file).read_text(encoding="utf-8-sig")
    right_text = (right_dir / file).read_text(encoding="utf-8-sig")
    left_actual = _property_text(left_text, prop)
    right_actual = _property_text(right_text, prop)
    if left_actual == right_actual:
        raise PairError("дельта пустая: %s не различается" % prop)

    document = {
        "schema_version": 1,
        "case": "same-uuid/same-name/property",
        "collection": collection,
        "object": {
            "name": name,
            "uuid": _uuid(left_text),
        },
        "identity": {"uuid": "shared", "name": "shared"},
        "delta": [{
            "file": file.as_posix(),
            "xml_path": "%s/Properties/%s" % (kind, prop),
            "left": left_actual,
            "right": right_actual,
        }],
        "sides": {
            "left": {"tree": "left", "inputs_sha256": digest.tree_digest(left_dir)},
            "right": {"tree": "right", "inputs_sha256": digest.tree_digest(right_dir)},
        },
    }
    (dst / "pair.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return document


def _uuid(text: str) -> str | None:
    match = re.search(r'uuid="([0-9a-f-]{36})"', text)
    return match.group(1) if match else None


def check(document: dict, left_text: str, right_text: str) -> None:
    """Проверить, что пара отличается ровно заявленной дельтой."""
    delta = document["delta"][0]
    prop = delta["xml_path"].rsplit("/", 1)[-1]
    if _property_text(left_text, prop) != delta["left"]:
        raise PairError("left не совпадает с заявленным")
    if _property_text(right_text, prop) != delta["right"]:
        raise PairError("right не совпадает с заявленным")
    if _uuid(left_text) != _uuid(right_text):
        raise PairError("identity нарушена: разные uuid")
