"""Активный формат выгрузки на время сборки.

Версия — это данные (`data/versions.json`), но её нужно знать в глубине
сборки: шаблоны и тела пишут `version="2.20"`, умолчания лежат в
`data/defaults`, а порядок детей — в `data/kinds/child_order`.

Чтобы не протаскивать `xml_version` через каждый вызов, используем
`contextvars`: публичные точки сборки открывают контекст, а `textio` и
`defaults` читают текущее значение. Вложенные контексты допустимы и
восстанавливаются на выходе.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

DEFAULT_XML_VERSION = "2.20"

_CURRENT = ContextVar("xgen_xml_version", default=DEFAULT_XML_VERSION)


def current() -> str:
    return _CURRENT.get() or DEFAULT_XML_VERSION


@contextmanager
def use(xml_version: str | None):
    token = _CURRENT.set(xml_version or DEFAULT_XML_VERSION)
    try:
        yield
    finally:
        _CURRENT.reset(token)
