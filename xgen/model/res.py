#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Чтение ICU Resource Bundle (.res) — ресурсов платформы 1С.

Адаптированная копия автономного ридера
``icu - утилита для распаковки файлов .res/tools/res_unpack.py``
(формат описан в ICU ``common/uresdata.h``, formatVersion 2, little-endian).
Из копии убраны CLI, рендеринг в derb/JSON и извлечение файлов: здесь нужен
только доступ к ресурсам по ключу.

Платформа хранит модели XDTO прямо в ресурсных бандлах каталога ``bin``:
``backend_root.res``, ``xdto_root.res``, ``enums_root.res`` и
``mngcore_root.res`` содержат XML-модель под ключом ``model.xdto``
(``xgen.model.xdto`` читает их напрямую, без предварительной выгрузки).

Формат (кратко)
---------------
Файл начинается с DataHeader:
    u16 size        @0   размер заголовка в байтах (обычно 32)
    u16 magic       @2   всегда 0x27DA
    u8  isBigEndian @8   0 = little-endian
    u8  sizeofUChar @10  2
    char dataFormat @12  "ResB"
    u32 formatVersion @16

Сразу за заголовком (по смещению `size`) начинается блок ресурсных данных:
    Resource root;                 // слово по смещению 0
    int32_t indexes[indexes[0]];   // массив индексов
    char keys[];                   // NUL-terminated ASCII-ключи
    uint16_t 16BitUnits[];         // значения 16-битных типов
    data;                          // значения 32-битных типов

Resource — 32-битное слово: старшие 4 бита — тип, младшие 28 — смещение
(или непосредственно значение для типа 7/Int).

Смещения:
    * 32-битные типы: слово-индекс * 4 + начало данных;
    * 16-битные типы: индекс 16-битного юнита * 2 + начало 16BitUnits.

Типы:
    0  String       int32 len + UTF-16LE
    1  Binary       int32 len + байты
    2  Table        u16 count, u16 keyOff[count], pad->4, Resource[count]
    3  Alias        как String (путь)
    4  Table32      i32 count, i32 keyOff[count], Resource[count]
    5  Table16      u16 count, u16 keyOff[count], Resource16[count]
    6  String-v2    в 16BitUnits, длина кодируется первым UChar
    7  Int          28-битное значение в самом слове
    8  Array        i32 count, Resource[count]
    9  Array16      u16 count, Resource16[count]
    14 IntVector    i32 len, i32[len]

Ограничения:
    * поддержан formatVersion 2 (все сэмплы платформы такие);
    * при наличии pool-бандла (attributes & 4) или formatVersion >= 3
      с пулом поднимается NotImplementedError;
    * big-endian не поддерживается;
    * только чтение.
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any, Iterator, List, Optional, Tuple


# --- Типы ресурсов ---------------------------------------------------------

RES_STRING = 0
RES_BINARY = 1
RES_TABLE = 2
RES_ALIAS = 3
RES_TABLE32 = 4
RES_TABLE16 = 5
RES_STRING_V2 = 6
RES_INT = 7
RES_ARRAY = 8
RES_ARRAY16 = 9
RES_INT_VECTOR = 14

TYPE_NAMES = {
    RES_STRING: "String",
    RES_BINARY: "Binary",
    RES_TABLE: "Table",
    RES_ALIAS: "Alias",
    RES_TABLE32: "Table32",
    RES_TABLE16: "Table16",
    RES_STRING_V2: "String-v2",
    RES_INT: "Int",
    RES_ARRAY: "Array",
    RES_ARRAY16: "Array16",
    RES_INT_VECTOR: "IntVector",
}

URES_ATT_USES_POOL_BUNDLE = 4
MAX_DEPTH = 256


class ResFormatError(Exception):
    """Ошибка разбора файла .res."""


class RNode:
    """Узел дерева ресурсов.

    kind   — строка типа ('string', 'binary', 'table', 'array', 'int',
             'intvector', 'alias', 'unknown')
    value  — скалярное значение (str / int / bytes / list[int])
    items  — для контейнеров: список (key_or_None, RNode)
    """

    __slots__ = ("kind", "value", "items")

    def __init__(self, kind: str, value: Any = None,
                 items: Optional[List[Tuple[Optional[str], "RNode"]]] = None):
        self.kind = kind
        self.value = value
        self.items = items


class ResBundle:
    """Чтение одного .res файла без ICU."""

    def __init__(self, data: bytes, source: str = "<memory>"):
        self.data = data
        self.source = source
        self._parse_header()

    # --- низкоуровневый доступ ------------------------------------------

    def _need(self, pos: int, size: int, what: str = "data") -> None:
        if pos < 0 or pos + size > len(self.data):
            raise ResFormatError(
                f"{self.source}: выход за границы при чтении {what} "
                f"(pos={pos}, size={size}, file={len(self.data)})"
            )

    def _u16(self, pos: int) -> int:
        self._need(pos, 2, "u16")
        return struct.unpack_from("<H", self.data, pos)[0]

    def _i32(self, pos: int) -> int:
        self._need(pos, 4, "i32")
        return struct.unpack_from("<i", self.data, pos)[0]

    def _u32(self, pos: int) -> int:
        self._need(pos, 4, "u32")
        return struct.unpack_from("<I", self.data, pos)[0]

    # --- заголовок и индексы --------------------------------------------

    def _parse_header(self) -> None:
        if len(self.data) < 32:
            raise ResFormatError(f"{self.source}: файл слишком мал ({len(self.data)} байт)")
        self.header_size = self._u16(0)
        magic = self._u16(2)
        if magic != 0x27DA:
            raise ResFormatError(f"{self.source}: неверная сигнатура 0x{magic:04X} (ожидалось 0x27DA)")
        self.big_endian = self.data[8] != 0
        if self.big_endian:
            raise ResFormatError(f"{self.source}: big-endian не поддерживается")
        self.sizeof_uchar = self.data[10]
        data_format = self.data[12:16]
        if data_format != b"ResB":
            raise ResFormatError(f"{self.source}: неверный dataFormat {data_format!r} (ожидалось b'ResB')")
        self.format_version = self._u32(16)
        self.data_off = self.header_size
        self._need(self.data_off, 4, "root resource")

        root_word = self._u32(self.data_off)
        self.root_type = (root_word >> 28) & 0xF
        self.root_offset = root_word & 0x0FFFFFFF

        # indexes[]: длина в indexes[0] (для formatVersion>1 — младшие 8 бит)
        raw_len = self._u32(self.data_off + 4)
        self.indexes_len = raw_len & 0xFF if self.format_version > 1 else raw_len
        if not (1 <= self.indexes_len <= 8):
            raise ResFormatError(f"{self.source}: неверная длина indexes[] = {self.indexes_len}")
        self.indexes = [self._u32(self.data_off + 4 + 4 * i) for i in range(self.indexes_len)]

        self.keys_top = self.indexes[1] if self.indexes_len > 1 else 0
        self.attributes = self.indexes[5] if self.indexes_len > 5 else 0
        if self.attributes & URES_ATT_USES_POOL_BUNDLE:
            raise NotImplementedError(
                f"{self.source}: бандл использует pool-бандл (formatVersion={self.format_version}); "
                "поддержка пула не реализована"
            )

        # keys[] начинаются после root-слова и массива indexes[]
        self.keys_off = self.data_off + (1 + self.indexes_len) * 4
        # 16BitUnits[] начинаются по KEYS_TOP (в 32-битных словах)
        self.u16_base = self.data_off + self.keys_top * 4

    # --- ключи -----------------------------------------------------------

    def _key_at(self, byte_offset: int) -> str:
        pos = self.data_off + byte_offset
        if pos < 0 or pos >= len(self.data):
            raise ResFormatError(f"{self.source}: ключ за границами (byte_offset={byte_offset})")
        end = self.data.find(b"\x00", pos)
        if end < 0:
            end = len(self.data)
        return self.data[pos:end].decode("latin-1")

    # --- 16-битные юниты и String-v2 ------------------------------------

    def _u16_unit(self, index: int) -> int:
        return self._u16(self.u16_base + index * 2)

    def _string_v2(self, index: int) -> str:
        first = self._u16_unit(index)
        if not (0xDC00 <= first <= 0xDFFF):
            # неявная длина: читаем до NUL
            units: List[int] = []
            i = index
            while True:
                u = self._u16_unit(i)
                i += 1
                if u == 0:
                    break
                units.append(u)
        elif first < 0xDFEF:
            length = first & 0x3FF
            start = index + 1
            units = [self._u16_unit(start + j) for j in range(length)]
        elif first < 0xDFFF:
            length = ((first - 0xDFEF) << 16) | self._u16_unit(index + 1)
            start = index + 2
            units = [self._u16_unit(start + j) for j in range(length)]
        else:  # first == 0xDFFF
            length = (self._u16_unit(index + 1) << 16) | self._u16_unit(index + 2)
            start = index + 3
            units = [self._u16_unit(start + j) for j in range(length)]
        return struct.pack("<%dH" % len(units), *units).decode("utf-16-le", "replace")

    # --- 32-битные значения ---------------------------------------------

    def _string32(self, offset: int) -> str:
        if offset == 0:
            return ""
        pos = self.data_off + offset * 4
        length = self._i32(pos)
        if length < 0:
            raise ResFormatError(f"{self.source}: отрицательная длина строки {length}")
        self._need(pos + 4, length * 2, "string")
        return self.data[pos + 4:pos + 4 + length * 2].decode("utf-16-le", "replace")

    def _binary(self, offset: int) -> bytes:
        if offset == 0:
            return b""
        pos = self.data_off + offset * 4
        length = self._i32(pos)
        if length < 0:
            raise ResFormatError(f"{self.source}: отрицательная длина binary {length}")
        self._need(pos + 4, length, "binary")
        return self.data[pos + 4:pos + 4 + length]

    def _int_vector(self, offset: int) -> List[int]:
        if offset == 0:
            return []
        pos = self.data_off + offset * 4
        length = self._i32(pos)
        if length < 0:
            raise ResFormatError(f"{self.source}: отрицательная длина intvector {length}")
        self._need(pos + 4, length * 4, "intvector")
        return [self._i32(pos + 4 + 4 * i) for i in range(length)]

    # --- контейнеры ------------------------------------------------------

    def _table(self, offset: int, depth: int) -> RNode:
        if offset == 0:
            return RNode("table", items=[])
        base = self.data_off + offset * 4
        count = self._u16(base)
        keys_base = base + 2
        values_base = base + ((2 + 2 * count + 3) & ~3)  # pad до 4 байт
        items: List[Tuple[Optional[str], RNode]] = []
        for i in range(count):
            key = self._key_at(self._u16(keys_base + 2 * i))
            word = self._u32(values_base + 4 * i)
            items.append((key, self._decode(word, depth + 1)))
        return RNode("table", items=items)

    def _table32(self, offset: int, depth: int) -> RNode:
        if offset == 0:
            return RNode("table", items=[])
        base = self.data_off + offset * 4
        count = self._i32(base)
        keys_base = base + 4
        values_base = base + 4 + count * 4
        items: List[Tuple[Optional[str], RNode]] = []
        for i in range(count):
            key_off = self._i32(keys_base + 4 * i)
            if key_off < 0:
                raise NotImplementedError(
                    f"{self.source}: Table32 ссылается на pool-ключ (offset={key_off}); не поддерживается"
                )
            key = self._key_at(key_off)
            word = self._u32(values_base + 4 * i)
            items.append((key, self._decode(word, depth + 1)))
        return RNode("table", items=items)

    def _table16(self, offset: int, depth: int) -> RNode:
        if offset == 0:
            return RNode("table", items=[])
        count = self._u16_unit(offset)
        keys_base = offset + 1
        values_base = offset + 1 + count
        items: List[Tuple[Optional[str], RNode]] = []
        for i in range(count):
            key = self._key_at(self._u16_unit(keys_base + i))
            value_index = self._u16_unit(values_base + i)
            items.append((key, RNode("string", self._string_v2(value_index))))
        return RNode("table", items=items)

    def _array(self, offset: int, depth: int) -> RNode:
        if offset == 0:
            return RNode("array", items=[])
        base = self.data_off + offset * 4
        count = self._i32(base)
        values_base = base + 4
        items: List[Tuple[Optional[str], RNode]] = []
        for i in range(count):
            word = self._u32(values_base + 4 * i)
            items.append((None, self._decode(word, depth + 1)))
        return RNode("array", items=items)

    def _array16(self, offset: int, depth: int) -> RNode:
        if offset == 0:
            return RNode("array", items=[])
        count = self._u16_unit(offset)
        values_base = offset + 1
        items: List[Tuple[Optional[str], RNode]] = []
        for i in range(count):
            value_index = self._u16_unit(values_base + i)
            items.append((None, RNode("string", self._string_v2(value_index))))
        return RNode("array", items=items)

    # --- диспетчеризация -------------------------------------------------

    def _decode(self, word: int, depth: int = 0) -> RNode:
        if depth > MAX_DEPTH:
            raise ResFormatError(f"{self.source}: превышена глубина вложенности ({depth})")
        rtype = (word >> 28) & 0xF
        offset = word & 0x0FFFFFFF

        if rtype == RES_INT:
            value = offset
            if value & 0x08000000:  # знак 28-битного числа
                value -= 0x10000000
            return RNode("int", value)
        if rtype == RES_STRING:
            return RNode("string", self._string32(offset))
        if rtype == RES_BINARY:
            return RNode("binary", self._binary(offset))
        if rtype == RES_TABLE:
            return self._table(offset, depth)
        if rtype == RES_ALIAS:
            return RNode("alias", self._string32(offset))
        if rtype == RES_TABLE32:
            return self._table32(offset, depth)
        if rtype == RES_TABLE16:
            return self._table16(offset, depth)
        if rtype == RES_STRING_V2:
            return RNode("string", self._string_v2(offset))
        if rtype == RES_ARRAY:
            return self._array(offset, depth)
        if rtype == RES_ARRAY16:
            return self._array16(offset, depth)
        if rtype == RES_INT_VECTOR:
            return RNode("intvector", self._int_vector(offset))
        return RNode("unknown", {"type": rtype, "offset": offset})

    def root(self) -> RNode:
        return self._decode((self.root_type << 28) | self.root_offset)

    # --- адресный доступ к элементам корневой таблицы --------------------

    def _iter_entries(self, rtype: int, offset: int) -> Iterator[Tuple[str, Any]]:
        """(ключ, декодер) по элементам таблицы без разбора значений.

        Декодер вызывается только для нужного ключа: чтение `model.xdto`
        из 21-мегабайтного `backend_root.res` не строит всё дерево.
        """
        if rtype == RES_TABLE:
            if offset == 0:
                return
            base = self.data_off + offset * 4
            count = self._u16(base)
            keys_base = base + 2
            values_base = base + ((2 + 2 * count + 3) & ~3)  # pad до 4 байт
            for i in range(count):
                key = self._key_at(self._u16(keys_base + 2 * i))
                word = self._u32(values_base + 4 * i)
                yield key, (lambda w=word: self._decode(w))
        elif rtype == RES_TABLE32:
            if offset == 0:
                return
            base = self.data_off + offset * 4
            count = self._i32(base)
            keys_base = base + 4
            values_base = base + 4 + count * 4
            for i in range(count):
                key_off = self._i32(keys_base + 4 * i)
                if key_off < 0:
                    raise NotImplementedError(
                        f"{self.source}: Table32 ссылается на pool-ключ "
                        f"(offset={key_off}); не поддерживается"
                    )
                key = self._key_at(key_off)
                word = self._u32(values_base + 4 * i)
                yield key, (lambda w=word: self._decode(w))
        elif rtype == RES_TABLE16:
            if offset == 0:
                return
            count = self._u16_unit(offset)
            keys_base = offset + 1
            values_base = offset + 1 + count
            for i in range(count):
                key = self._key_at(self._u16_unit(keys_base + i))
                value_index = self._u16_unit(values_base + i)
                yield key, (lambda v=value_index:
                            RNode("string", self._string_v2(v)))
        else:
            raise ResFormatError(
                f"{self.source}: корневой ресурс — {TYPE_NAMES.get(rtype, rtype)}, "
                "ожидалась таблица"
            )

    def find(self, key: str) -> Optional[RNode]:
        """Ресурс верхнего уровня по ключу (None, если ключа нет)."""
        for name, decode in self._iter_entries(self.root_type, self.root_offset):
            if name == key:
                return decode()
        return None

    def find_binary(self, key: str) -> Optional[bytes]:
        """Двоичный ресурс верхнего уровня по ключу."""
        node = self.find(key)
        if node is None:
            return None
        if node.kind == "binary":
            return node.value
        if node.kind == "string":
            return node.value.encode("utf-8")
        raise ResFormatError(
            f"{self.source}: ресурс {key!r} имеет тип {node.kind}, ожидался binary")


def read_resource(path, key: str) -> Optional[bytes]:
    """Двоичный ресурс `key` из файла `path` (None, если ключа нет)."""
    path = Path(path)
    return ResBundle(path.read_bytes(), str(path)).find_binary(key)


def table_keys(root: RNode) -> List[str]:
    """Ключи таблицы/верхнего уровня — для диагностики состава бандла."""
    return [key for key, _ in root.items or [] if key is not None]


__all__ = [
    "ResFormatError",
    "ResBundle",
    "RNode",
    "TYPE_NAMES",
    "read_resource",
    "table_keys",
]
