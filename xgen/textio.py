"""Единая политика записи текстовых файлов выгрузки.

Платформа выгружает:

* XML — UTF-8 с BOM, переводы строк CRLF, без завершающего перевода;
* BSL — UTF-8 с BOM, CRLF, без завершающего перевода;
* HTML — UTF-8 с BOM, LF, без завершающего перевода.

Здесь же — единственная версионная правка: подстановка `version=` и
пространства имён `pal` по активному профилю (`xgen/versioning.py`).

Правило одно на весь проект: иначе один и тот же файл отличается на 2–3
байта, и побайтовое сравнение перестаёт что-либо доказывать.

Кодирование отделено от записи: `encode_*` возвращают байты в памяти,
`write_*` пишут их. Этим пользуется digest матрицы — без записи на диск.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import versioning

BOM = b"\xef\xbb\xbf"
PALETTE_NS = 'xmlns:pal="http://v8.1c.ru/8.1/data/ui/colors/palette"'
DCSSCH_NS = ('xmlns:dcssch="http://v8.1c.ru/8.1/data-'
             'composition-system/schema"')
LOGFORM_NS = 'xmlns:lf="http://v8.1c.ru/8.2/managed-application/logform"'
SPREADSHEET_NS = 'xmlns="http://v8.1c.ru/8.2/data/spreadsheet"'
ROOT_DEFAULT_XMLNS = re.compile(r'(<[^\s?>]+\s+[^>]*?xmlns="[^"]*")')

# База шаблонов и готовых XML-ассетов. Заменяем только её, чтобы повторная
# запись уже версионного текста не откатывала формат назад.
BASE_VERSION = 'version="2.20"'


def format_version(text: str, xml_version: str | None = None) -> str:
    """Подставить формат выгрузки и его пространство имён `pal`.

    Это единственная точка версионной правки тел: шаблоны и готовые
    XML-ассеты написаны под 2.20, а на выходе получают формат профиля.
    """
    version = xml_version or versioning.current()
    if version != "2.20":
        text = text.replace(BASE_VERSION, 'version="%s"' % version)
    if not versioning.at_least(version, "2.12"):
        text = text.replace(" " + DCSSCH_NS, "")
    if not versioning.at_least(version, "2.21"):
        text = text.replace(" " + PALETTE_NS, "")
    elif PALETTE_NS not in text:
        if LOGFORM_NS in text:
            # Порядок платформы: pal сразу после lf.
            text = text.replace(LOGFORM_NS, LOGFORM_NS + " " + PALETTE_NS, 1)
        elif SPREADSHEET_NS in text and (
                "pal:" in text or versioning.at_least(version, "2.21")):
            # В табличный документ 2.21+ платформа добавляет `pal` всегда.
            match = ROOT_DEFAULT_XMLNS.search(text)
            if match is not None:
                text = (text[:match.end()] + " " + PALETTE_NS
                        + text[match.end():])
        elif ("<GraphicalSchema " in text or "<Style " in text) \
                and ROOT_DEFAULT_XMLNS.search(text) is not None:
            match = ROOT_DEFAULT_XMLNS.search(text)
            text = (text[:match.end()] + " " + PALETTE_NS
                    + text[match.end():])
        elif "<AppearanceTemplate " in text:
            # В макете оформления СКД 2.21+ pal идёт после dcscor.
            dcscor_ns = ('xmlns:dcscor="http://v8.1c.ru/8.1/'
                         'data-composition-system/core"')
            if dcscor_ns in text:
                text = text.replace(dcscor_ns, dcscor_ns + " " + PALETTE_NS, 1)
        elif "<dcsset:settings" in text:
            # В настройках СКД 2.21 пространство палитры входит в список
            # объявлений элемента `dcsset:settings`.
            text = text.replace("<dcsset:settings ",
                                "<dcsset:settings " + PALETTE_NS + " ", 1)
    return text


def _clean(text: str) -> str:
    text = text.lstrip("\ufeff")
    return text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")


def _encode(text: str, newline: str) -> bytes:
    text = _clean(text)
    if newline == "\r\n":
        text = text.replace("\n", "\r\n")
    return BOM + text.encode("utf-8")


def encode_xml(text: str, xml_version: str | None = None) -> bytes:
    """XML выгрузки: BOM, CRLF, без завершающего перевода строки."""
    return _encode(format_version(text, xml_version), "\r\n")


def encode_bsl(text: str) -> bytes:
    """Модуль BSL: BOM, CRLF, без завершающего перевода строки."""
    return _encode(text, "\r\n")


def encode_html(text: str) -> bytes:
    """HTML справки: BOM, LF, без завершающего перевода строки."""
    return _encode(text, "\n")


def encode_body(path, text: str) -> bytes:
    """Байты текста выгрузки по расширению: `.xml`, `.bsl`, `.html`/`.htm`."""
    suffix = Path(path).suffix.lower()
    if suffix == ".xml":
        return encode_xml(normalize_binary_storage(text))
    if suffix == ".bsl":
        return encode_bsl(text)
    if suffix in (".html", ".htm"):
        return encode_html(text)
    raise ValueError("нет политики записи для %s" % path)


_BINARY_USE = re.compile(
    r"<BinaryDataStorageLocationUse>(.*?)</BinaryDataStorageLocationUse>")
_BINARY_FIELD = re.compile(
    r"<BinaryDataStorageLocationUseField(?:/>|>(.*?)"
    r"</BinaryDataStorageLocationUseField>)", re.S)


def normalize_binary_storage(text: str) -> str:
    """Убрать строки хранения двоичных данных так, как это делает платформа.

    Измерено на парах InformationRegister:
    - `Use` + пустое поле  -> обе строки не пишутся;
    - `DontUse`             -> пишется только `BinaryDataStorageLocationUse`;
    - заполненное поле      -> пишется только `BinaryDataStorageLocationUseField`.
    """
    lines = text.splitlines(keepends=True)
    result = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if "<BinaryDataStorageLocationUse>" in line:
            use_match = _BINARY_USE.search(line)
            use = (use_match.group(1).strip() if use_match else "")
            field_index = None
            probe = index + 1
            while probe < len(lines) and probe <= index + 6:
                if "</Properties>" in lines[probe]:
                    break
                if "<BinaryDataStorageLocationUseField" in lines[probe]:
                    field_index = probe
                    break
                probe += 1
            if field_index is not None:
                field_match = _BINARY_FIELD.search(lines[field_index])
                field = (field_match.group(1).strip()
                         if field_match and field_match.group(1) else "")
                if use == "Use" and not field:
                    index = field_index + 1
                    continue
                if use == "DontUse":
                    result.append(line)
                    index = field_index + 1
                    continue
                if field:
                    index += 1
                    continue
        result.append(line)
        index += 1
    return "".join(result)


def write_xml(path, text: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode_xml(normalize_binary_storage(text)))
    return path


def write_bsl(path, text: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode_bsl(text))
    return path


def write_html(path, text: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode_html(text))
    return path


def write_body(path, text: str) -> Path:
    """Текст выгрузки по расширению: `.xml`, `.bsl`, `.html`/`.htm`."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode_body(path, text))
    return path


def format_version_bytes(data: bytes,
                         xml_version: str | None = None) -> bytes:
    """То же для тела в байтах: XML правим, двоичные ассеты — как есть.

    `.bin` у 1С часто XML (`Package.bin`, `Form.bin`), поэтому проверяем
    содержимое, а не расширение.
    """
    if not data:
        return data
    prefix = BOM if data.startswith(BOM) else b""
    payload = data[len(prefix):]
    if not payload.startswith(b"<"):
        return data
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError:
        return data
    return prefix + format_version(text, xml_version).encode("utf-8")


def write_binary(path, data: bytes) -> Path:
    """Двоичный файл: XML-тела получают формат версии, остальное — как есть."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(format_version_bytes(data))
    return path
