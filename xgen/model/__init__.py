"""XDTO-модель и ресурсы платформы."""

from .res import ResBundle, ResFormatError, RNode, read_resource, table_keys
from .xdto import ModelError, Property, XDToModel

__all__ = [
    "ResBundle", "ResFormatError", "RNode", "read_resource", "table_keys",
    "ModelError", "Property", "XDToModel",
]
