"""Запись CF-контейнера (аналог `v8unpack -B[UILD]`)."""

from __future__ import annotations

import os
import struct
import zlib
from typing import List, Optional, Tuple

from .container import (
    HEADER_PREFIX_SIZE,
    DEFLATE_LEVEL,
    DEFLATE_MEMLEVEL,
    DEFLATE_WBITS,
    VERSION_COMPATIBILITY_F16,
    Tree,
    _EA_FMT,
    _FMT,
    _make_block_header,
    _placeholder16,
    _try_inflate,
    read_folder,
)


def write_folder(tree: Tree, path: str) -> None:
    """Пишет дерево в каталог (структура как у `-P`)."""
    os.makedirs(path, exist_ok=True)
    for name, value in tree.items():
        target = os.path.join(path, name)
        if isinstance(value, dict):
            write_folder(value, target)
        else:
            with open(target, 'wb') as f:
                f.write(value)


# ═══════════════════════════════════════════════════════════════
# ЗАПИСЬ: сборка (аналог v8unpack -B[UILD])
# ═══════════════════════════════════════════════════════════════


def _deflate(data: bytes) -> bytes:
    """raw-deflate level 9, memLevel 8 — как v8unpack Deflate()."""
    c = zlib.compressobj(level=DEFLATE_LEVEL, method=zlib.DEFLATED,
                         wbits=DEFLATE_WBITS, memLevel=DEFLATE_MEMLEVEL)
    return c.compress(data) + c.flush()


def _elem_header(name: str) -> bytes:
    """Заголовок элемента: 20 нулей (timestamps=0) + имя + 4 нуля.

    v8unpack CV8Elem пишет имя побайтово (байт → младший байт UTF-16).
    Для ASCII это обычный UTF-16LE; для прочих — узкая кодировка ОС.
    """
    raw = _name_bytes(name)
    return b'\x00' * HEADER_PREFIX_SIZE + raw + b'\x00' * 4


def _name_bytes(name: str) -> bytes:
    if isinstance(name, bytes):
        raw = name
    else:
        try:
            raw = name.encode('ascii')
        except UnicodeEncodeError:
            try:
                raw = name.encode('mbcs')      # narrow-кодировка Windows (ANSI)
            except (LookupError, UnicodeEncodeError):
                raw = name.encode('utf-8')
    return b''.join(bytes((b, 0)) for b in raw)


def _save_block(out: bytearray, data: bytes, page: int, fmt: int) -> None:
    """Пишет блок: BlockHeader + data + zero-pad до page (page >= len(data))."""
    spec = _FMT[fmt]
    page = max(page, len(data))
    out += _make_block_header(len(data), page, spec['end'], fmt)
    out += data
    if page > len(data):
        out += b'\x00' * (page - len(data))


def _assemble(fmt: int, toc: List[Tuple[int, int]], body: bytes) -> bytes:
    """Собирает файл: [префикс] + FileHeader + TOC-блок + тело элементов."""
    spec = _FMT[fmt]
    if fmt == 16:
        fh = struct.pack('<QIII', spec['end'], spec['page'], len(toc), 0)
        prefix = _placeholder16()
    else:
        fh = struct.pack('<IIII', spec['end'], spec['page'], len(toc), 0)
        prefix = b''
    ea_fmt = _EA_FMT[fmt]
    toc_bytes = b''.join(struct.pack(ea_fmt, h, d, spec['end'])
                         for h, d in toc)
    out = bytearray(prefix)
    out += fh
    _save_block(out, toc_bytes, spec['page'], fmt)
    out += body
    return bytes(out)


def _build_raw(elements: Tree, fmt: int = 15) -> bytes:
    """Собирает контейнер БЕЗ deflate внутри (LoadFileFromFolder/GetData).

    Вложенные контейнеры v8unpack всегда Format15 и хранятся без сжатия
    (сжимается только внешний элемент целиком).
    """
    spec = _FMT[fmt]
    names = list(elements)
    n = len(names)
    reserve = spec['fh'] + spec['bh'] + max(spec['ea'] * n, spec['toc_page'])

    body = bytearray()
    toc: List[Tuple[int, int]] = []
    cur = reserve
    for name in names:
        value = elements[name]
        hdr = _elem_header(name)
        toc.append((cur, 0))
        body += _make_block_header(len(hdr), len(hdr), spec['end'], fmt) + hdr
        cur += spec['bh'] + len(hdr)
        toc[-1] = (toc[-1][0], cur)
        if isinstance(value, dict):
            payload = _build_raw(value, 15)
        else:
            payload = value
        _save_block(body, payload, spec['page'], fmt)
        cur += spec['bh'] + max(len(payload), spec['page'])
    return _assemble(fmt, toc, body)


def _build(elements: Tree, fmt: int) -> bytes:
    """Собирает контейнер верхнего уровня (элементы deflate-ятся)."""
    spec = _FMT[fmt]
    names = list(elements)
    n = len(names)
    reserve = spec['fh'] + spec['bh'] + max(spec['ea'] * n, spec['toc_page'])

    body = bytearray()
    toc: List[Tuple[int, int]] = []
    cur = reserve
    for name in names:
        value = elements[name]
        hdr = _elem_header(name)
        toc.append((cur, 0))
        body += _make_block_header(len(hdr), len(hdr), spec['end'], fmt) + hdr
        cur += spec['bh'] + len(hdr)
        toc[-1] = (toc[-1][0], cur)
        if isinstance(value, dict):
            payload = _deflate(_build_raw(value, 15))
        else:
            payload = _deflate(value)
        _save_block(body, payload, spec['page'], fmt)
        cur += spec['bh'] + max(len(payload), spec['page'])
    return _assemble(fmt, toc, body)


def _version_compatibility(data: bytes) -> int:
    """Читает compatibility из файла version (как VersionFile::parse).

    Пропускаются 3 '{', затем число до ','. Нет числа → 0.
    """
    text = data.decode('utf-8', errors='replace')
    i = 0
    opened = 0
    while i < len(text) and opened < 3:
        if text[i] == '{':
            opened += 1
        i += 1
    num = ''
    while i < len(text) and text[i] != ',':
        if text[i].isdigit():
            num += text[i]
        i += 1
    return int(num) if num else 0


def detect_fmt_from_elements(elements: Tree) -> int:
    """Формат по файлу `version` (>= 80316 → F16), как directory_container_compatibility."""
    version = elements.get('version')
    if version is None:
        version = elements.get('version.data')
        if isinstance(version, bytes):
            version = _try_inflate(version)
    if isinstance(version, bytes):
        return 16 if _version_compatibility(version) >= VERSION_COMPATIBILITY_F16 else 15
    return 15


def build(elements: Tree, fmt: Optional[int] = None) -> bytes:
    """Собирает CF-байты из дерева {имя: bytes|dict} (в памяти).

    Аналог `v8unpack -B`. fmt: 15/16; None → автоопределение по `version`.
    """
    if fmt is None:
        fmt = detect_fmt_from_elements(elements)
    return _build(elements, fmt)


def build_file(path: str, elements: Tree, fmt: Optional[int] = None) -> None:
    """Собирает дерево и пишет результат в файл (без temp-файлов)."""
    with open(path, 'wb') as f:
        f.write(build(elements, fmt))


def build_folder(path: str) -> bytes:
    """Собирает CF из каталога (аналог `v8unpack -B <dir> <out>`)."""
    return build(read_folder(path))


def build_raw(elements: Tree) -> bytes:
    """Собирает вложенный контейнер в сырые байты (Format15, без deflate).

    Нужен для flatten: dict из `parse` → те же байты, что хранит внешний
    элемент до deflate (LoadFileFromFolder/GetData в v8unpack).
    """
    return _build_raw(elements, 15)
