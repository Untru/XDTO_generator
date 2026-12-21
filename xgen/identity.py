"""Идентичность объектов: маркер → uuid → имя (как в исходном проекте).

Соглашение `metadata_tools` (`gen_xdto_matrix.synonym_uuid`/`variant_name`):

    marker = компактный JSON с фиксированным порядком ключей
    uuid   = uuid5(NAMESPACE, marker)
    name   = "<Kind>_<uuid.hex>"   (≤ 80 символов)

Маркер — это и есть идентичность кейса: свойство, значение, роль. Имя
выводится из uuid, поэтому один и тот же кейс всегда даёт одно и то же имя.

Для пары маркер описывает **кейс целиком** (оба значения), а не сторону:
`left`/`right` различаются деревом, но не идентичностью — иначе платформа
увидит два разных объекта, и сравнение выродится в «добавлен/удалён».
"""

from __future__ import annotations

import json
import uuid

# То же пространство имён, что в исходном проекте: одинаковый маркер даёт
# одинаковый uuid в обоих проектах.
NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "metadata_tools/xdto-matrix")
MAX_NAME = 80


def marker(kind: str, *, property: str | None = None,
           value: str | None = None, role: str | None = None,
           **extra) -> str:
    """Компактный JSON-маркер с фиксированным порядком ключей."""
    data: dict = {"kind": kind}
    if property is not None:
        data["property"] = property
    if value is not None:
        data["value"] = value
    for key in sorted(extra):
        if extra[key] is not None:
            data[key] = extra[key]
    if role is not None:
        data["role"] = role
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def uuid_of(marker_text: str) -> str:
    return str(uuid.uuid5(NAMESPACE, marker_text))


def object_name(kind: str, marker_text: str) -> str:
    name = "%s_%s" % (kind, uuid_of(marker_text).replace("-", ""))
    if len(name) > MAX_NAME:
        raise ValueError("имя варианта длиннее %d: %s" % (MAX_NAME, name))
    return name


def generated_types(marker_text: str, roles, name: str) -> list[dict]:
    """Типы объекта от маркера: `uuid5(маркер + "/generated/…")`."""
    result = []
    for index, (prefix, category) in enumerate(roles):
        result.append({
            "name": "%s.%s" % (prefix, name),
            "category": category,
            "typeId": uuid_of("%s/generated/%s/%d/TypeId"
                              % (marker_text, category, index)),
            "valueId": uuid_of("%s/generated/%s/%d/ValueId"
                               % (marker_text, category, index)),
        })
    return result


def variant(kind: str, property: str | None, value: str | None,
            role: str = "variant", companions: dict | None = None,
            style: str | None = None) -> dict:
    """Идентичность варианта матрицы: маркер, uuid, имя.

    `style` различает состояния `StyleItem.Value`: один и тот же цвет может
    быть записан как Color/Font/Border.
    """
    text = marker(kind, property=property, value=value, role=role,
                  companions=companions or None, style=style)
    return {"marker": text, "uuid": uuid_of(text),
            "name": object_name(kind, text)}


def pair(kind: str, property: str, left: str, right: str,
         companions: dict | None = None) -> dict:
    """Идентичность пары: общая для обеих сторон."""
    text = marker(kind, property=property, value="%s->%s" % (left, right),
                  role="pair", companions=companions or None)
    return {"marker": text, "uuid": uuid_of(text),
            "name": object_name(kind, text)}
