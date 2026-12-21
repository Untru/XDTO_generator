"""V8-контейнер (CF) — чтение и запись, замена `v8unpack.exe`.

Модуль покрывает два направления:

  * ЧТЕНИЕ (`parse` / `parse_file`) — аналог `v8unpack -P[ARSE]`:
    рекурсивный разбор контейнера Format15/Format16 в дерево
    ``{имя: bytes | dict}`` (bytes — файл, dict — вложенный контейнер).
    Данные элементов распаковываются raw-deflate; вложенные контейнеры
    разворачиваются рекурсивно.

  * ЗАПИСЬ (`build` / `build_file` / `build_folder`) — аналог
    `v8unpack -B[UILD]`: сборка контейнера из дерева.

Оба направления работают как с диска (`*_file` / `*_folder`), так и
целиком в памяти (без промежуточной записи на диск).

Структура (Format15, 32-bit):
  FileHeader:  16B  = magic(0x7fffffff) + default_block_size(0x200) + count_files + reserved
  TOC-блок:    цепочка блоков с триплетами {header_addr, data_addr, marker}
  Элемент:     header (имя UTF-16LE) + data

Структура (Format16, 64-bit, 1С >= 8.3.16):
  FileHeader:  20B  = magic(0xffffffffffffffff) + page_size + count + reserved
  префикс 0x1359B (placeholder216), адреса TOC — относительно 0x1359.
"""

import os
import struct
import zlib
from typing import Dict, Optional, Tuple, Union

# ── Format15: константы легаси-API (не менять — на них завязаны тесты) ──
SENTINEL = 0x7FFFFFFF
FILE_HEADER_SIZE = 16
BLOCK_HEADER_SIZE = 31
ELEMENT_ADDRESS_SIZE = 12
HEADER_PREFIX_SIZE = 20  # 8B time_create + 8B time_modify + 4B flags
DEFLATE_WBITS = -zlib.MAX_WBITS  # raw deflate

# ── Спецификации форматов ──
# fh/bh/ea — размеры FileHeader/BlockHeader/ElemAddr; page — минимальная
# страница данных и TOC; toc_page — резерв под TOC-блок; base — смещение
# контейнера в файле (0 для F15, 0x1359 для F16).
#
# ВНИМАНИЕ: в исходниках e8tools/v8unpack master `Format16::DEFAULT_PAGE_SIZE_TOC
# = 0x10000`, однако реальный `bin/v8unpack.exe` 3.0.43 использует 512 для
# обоих форматов (проверено на emptyCf_unpack: reserve = 20+55+512). Здесь —
# фактическое поведение exe, чтобы сборка совпадала побайтово.
FORMAT16_BASE_OFFSET = 0x1359
DEFAULT_PAGE_SIZE = 512
DEFLATE_LEVEL = 9          # Z_BEST_COMPRESSION
DEFLATE_MEMLEVEL = 8       # DEF_MEM_LEVEL (zlib default)
VERSION_COMPATIBILITY_F16 = 80316

_FMT = {
    15: {'fh': 16, 'bh': 31, 'ea': 12, 'end': 0x7FFFFFFF,
         'page': DEFAULT_PAGE_SIZE, 'toc_page': DEFAULT_PAGE_SIZE, 'base': 0},
    16: {'fh': 20, 'bh': 55, 'ea': 24, 'end': 0xFFFFFFFFFFFFFFFF,
         'page': DEFAULT_PAGE_SIZE, 'toc_page': DEFAULT_PAGE_SIZE,
         'base': FORMAT16_BASE_OFFSET},
}
_EA_FMT = {15: '<III', 16: '<QQQ'}

# Дерево контейнера: bytes — файл, dict — вложенный контейнер.
Tree = Dict[str, Union[bytes, 'Tree']]

_PLACEHOLDER16: Optional[bytes] = None


def _placeholder16() -> bytes:
    """Префикс Format16 (placeholder216.cpp), 0x1359 байт.

    Хардкод-константа формата: одинаковый для всех F16-файлов. Читается
    из `data/cf/f16_placeholder.bin` (сверен с placeholder216.cpp).
    """
    global _PLACEHOLDER16
    if _PLACEHOLDER16 is None:
        from .. import paths

        path = paths.DATA / "cf" / "f16_placeholder.bin"
        with open(path, 'rb') as f:
            _PLACEHOLDER16 = f.read()
    return _PLACEHOLDER16


# ═══════════════════════════════════════════════════════════════
# Блок-хедеры и цепочки блоков
# ═══════════════════════════════════════════════════════════════


def _parse_block_header_fmt(raw: bytes, fmt: int = 15) -> Optional[dict]:
    """Парсит BlockHeader: \\r\\n{ds:0Nx} {ps:0Nx} {na:0Nx} \\r\\n.

    N = 8 для F15 (31B) и 16 для F16 (55B). Валидирует \\r\\n по краям.
    """
    bh = _FMT[fmt]['bh']
    if len(raw) < bh:
        return None
    if raw[0] != 0x0D or raw[-1] != 0x0A or raw[-2] != 0x0D:
        return None
    try:
        s = raw.find(b' ', 2)
        e = raw.find(b' ', s + 1)
        last = raw.rfind(b' ', 0, -2)
        return {
            'data_size': int(raw[2:s], 16),
            'chunk_size': int(raw[s + 1:e], 16),
            'next_addr': int(raw[e + 1:last], 16),
        }
    except (ValueError, IndexError):
        return None


def _parse_block_header(raw: bytes) -> Optional[dict]:
    """Парсит BlockHeader Format15 (31B) — легаси-API."""
    return _parse_block_header_fmt(raw, 15)


def _read_chain_fmt(data: bytes, offset: int, fmt: int = 15) -> bytes:
    """Читает цепочку блоков начиная со offset (учитывает total data_size)."""
    spec = _FMT[fmt]
    result = bytearray()
    data_size = None
    data_len = len(data)
    while offset is not None and offset + spec['bh'] <= data_len:
        bh = _parse_block_header_fmt(data[offset:offset + spec['bh']], fmt)
        if not bh:
            break
        if data_size is None:
            data_size = bh['data_size']
        if len(result) >= data_size:
            break
        remaining = data_size - len(result)
        chunk_size = min(bh['chunk_size'], remaining)
        chunk = data[offset + spec['bh']:
                     offset + spec['bh'] + chunk_size]
        result.extend(chunk)
        if bh['next_addr'] == spec['end']:
            break
        offset = bh['next_addr']
    return bytes(result)


def _read_chain(data: bytes, offset: int, data_len: int) -> bytes:
    """Читает цепочку блоков Format15 (легаси-API, honor data_len)."""
    return _read_chain_fmt(data[:data_len], offset, 15)


def _make_block_header(data_size: int, page_size: int, next_addr: int,
                       fmt: int = 15) -> bytes:
    """Создаёт BlockHeader (31B для F15 / 55B для F16), lowercase hex."""
    if fmt == 15:
        return b'\r\n%08x %08x %08x \r\n' % (data_size, page_size, next_addr)
    return b'\r\n%016x %016x %016x \r\n' % (data_size, page_size, next_addr)


# ═══════════════════════════════════════════════════════════════
# Легаси-API: однопроходный разбор Format15 (вложенные контейнеры модулей)
# ═══════════════════════════════════════════════════════════════


def parse_elements(data: bytes) -> Dict[str, bytes]:
    """Разбирает V8-контейнер Format15 и возвращает {имя: данные}.

    Имена элементов — UTF-16LE в header-блоке; данные — из data-блока
    (с попыткой raw-deflate распаковки). Однопроходно, без рекурсии.
    """
    if data is None or len(data) < FILE_HEADER_SIZE + BLOCK_HEADER_SIZE:
        return {}

    magic = struct.unpack_from('<I', data, 0)[0]
    if magic != SENTINEL:
        return {}

    data_len = len(data)
    toc_data = _read_chain(data, FILE_HEADER_SIZE, data_len)
    if not toc_data:
        return {}

    toc = []
    off = 0
    while off + ELEMENT_ADDRESS_SIZE <= len(toc_data):
        h_addr, d_addr, marker = struct.unpack_from('<III', toc_data, off)
        if marker == SENTINEL:
            if h_addr != 0 or d_addr != 0:
                toc.append({'header_addr': h_addr, 'data_addr': d_addr})
            off += ELEMENT_ADDRESS_SIZE
        elif h_addr == 0 and d_addr == 0 and marker == 0:
            off += ELEMENT_ADDRESS_SIZE
        else:
            break

    elements = {}
    for entry in toc:
        name = _read_entry_name(data, entry['header_addr'], data_len)
        if not name:
            continue
        payload = _read_entry_data(data, entry['data_addr'], data_len)
        elements[name] = payload
    return elements


def _read_entry_name(data: bytes, header_addr: int, data_len: int) -> str:
    hdr = _read_chain(data, header_addr, data_len)
    if len(hdr) < HEADER_PREFIX_SIZE + 1:
        return ''
    name_data = hdr[HEADER_PREFIX_SIZE:]
    return name_data.decode('utf-16-le', errors='replace').partition('\x00')[0]


def _read_entry_data(data: bytes, data_addr: int, data_len: int) -> bytes:
    payload = _read_chain(data, data_addr, data_len)
    if len(payload) < 2:
        return payload
    try:
        return zlib.decompress(payload, DEFLATE_WBITS)
    except zlib.error:
        return payload


def extract_text(container: bytes) -> bytes:
    """Извлекает элемент 'text' (BSL-код) из V8-контейнера модуля."""
    elements = parse_elements(container)
    return elements.get('text', b'')


# ═══════════════════════════════════════════════════════════════
# Определение формата
# ═══════════════════════════════════════════════════════════════


def _check_v8(data: bytes, fmt: int) -> bool:
    """Аналог checkV8File<format> из v8unpack.

    Читает FileHeader на base; если есть BlockHeader — проверяет его
    корректность; иначе (файл короче) считает контейнером при
    next_page_addr == UNDEFINED.
    """
    spec = _FMT[fmt]
    base = spec['base']
    if len(data) < base + spec['fh']:
        return False
    if fmt == 16:
        npa = int.from_bytes(data[base:base + 8], 'little')
    else:
        npa = struct.unpack_from('<I', data, base)[0]
    if len(data) >= base + spec['fh'] + spec['bh']:
        return _parse_block_header_fmt(
            data[base + spec['fh']:base + spec['fh'] + spec['bh']], fmt) \
            is not None
    return npa == spec['end']


def detect_format(data: bytes) -> Optional[Tuple[int, int]]:
    """Определяет (fmt, base) контейнера или None (не V8-контейнер).

    Порядок как в RecursiveUnpack: сначала IsV8File (F15), затем
    IsV8File16 (F16). F16 с префиксом → (16, 0x1359), иначе F15 → (15, 0).
    """
    if not _check_v8(data, 15):
        return None
    if _check_v8(data, 16):
        return 16, FORMAT16_BASE_OFFSET
    return 15, 0


def is_v8_container(data: bytes) -> bool:
    """Проверяет, является ли data V8-контейнером (как IsV8File)."""
    return detect_format(data) is not None


# ═══════════════════════════════════════════════════════════════
# ЧТЕНИЕ: рекурсивный разбор (аналог v8unpack -P[ARSE])
# ═══════════════════════════════════════════════════════════════


def _try_inflate(payload: bytes) -> bytes:
    """raw-deflate распаковка; при неуспехе (не сжато) — исходные байты.

    Успех = достигнут конец потока (zlib eof), как в v8unpack try_inflate.
    """
    if not payload:
        return payload
    try:
        d = zlib.decompressobj(DEFLATE_WBITS)
        out = d.decompress(payload) + d.flush()
    except zlib.error:
        return payload
    if not d.eof:
        return payload
    return out


def _entry_name(data: bytes, header_addr: int, fmt: int) -> str:
    hdr = _read_chain_fmt(data, header_addr, fmt)
    if len(hdr) < HEADER_PREFIX_SIZE + 1:
        return ''
    return hdr[HEADER_PREFIX_SIZE:].decode('utf-16-le', errors='replace') \
        .partition('\x00')[0]


def _parse_container(data: bytes, fmt: int, base: int) -> Tree:
    """Рекурсивно разбирает контейнер в дерево {имя: bytes|dict}."""
    spec = _FMT[fmt]
    ea_fmt = _EA_FMT[fmt]
    toc_data = _read_chain_fmt(data, base + spec['fh'], fmt)
    n = len(toc_data) // spec['ea']

    result: Tree = {}
    for i in range(n):
        h_addr, d_addr, marker = struct.unpack_from(ea_fmt, toc_data,
                                                    i * spec['ea'])
        if marker != spec['end']:
            break
        name = _entry_name(data, base + h_addr, fmt)
        if not name:
            continue
        if d_addr == spec['end']:
            continue  # данные отсутствуют (data_addr == UNDEFINED)
        payload = _read_chain_fmt(data, base + d_addr, fmt)
        inflated = _try_inflate(payload)
        nested = detect_format(inflated)
        if nested is not None:
            result[name] = _parse_container(inflated, nested[0], nested[1])
        else:
            result[name] = inflated
    return result


def parse(data: bytes) -> Tree:
    """Разбирает CF-байты в дерево {имя: bytes|dict} (в памяти).

    Аналог `v8unpack -P`: рекурсивно распаковывает элементы и вложенные
    контейнеры. Не V8-контейнер — ошибка, а не пустое дерево.
    """
    detected = detect_format(data)
    if detected is None:
        raise ValueError("не V8-контейнер: нет заголовка CF")
    fmt, base = detected
    return _parse_container(data, fmt, base)


def parse_file(path: str) -> Tree:
    """Разбирает CF-файл в дерево (чтение с диска, без temp-файлов)."""
    with open(path, 'rb') as f:
        return parse(f.read())


def read_folder(path: str) -> Tree:
    """Читает каталог (результат `-P`) в дерево.

    Порядок обхода — `os.scandir` (порядок NTFS), НЕ sorted: именно так
    обходит `boost::filesystem::directory_iterator` в v8unpack, и от этого
    зависит порядок элементов при обратной сборке.
    """
    tree: Tree = {}
    for entry in os.scandir(path):
        if entry.name in ('.', '..'):
            continue
        if entry.is_dir():
            tree[entry.name] = read_folder(entry.path)
        else:
            with open(entry.path, 'rb') as f:
                tree[entry.name] = f.read()
    return tree
