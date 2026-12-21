"""Слой тел: внешние свойства метаданных (модули, справка, права, форма)."""

from .files import (BodyError, build, external_properties,
                    write_additional_indexes)

__all__ = ["BodyError", "build", "external_properties",
           "write_additional_indexes"]
