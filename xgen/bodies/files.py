"""Тела внешних свойств: модули, справка, права, WSDL, форма.

Правило архитектуры: **что писать** — в `data/bodies.json`, **куда писать** —
в коде. Список внешних свойств берётся из XDTO (`ExternalProperty`), поэтому
новый вид не требует правок: только данные, если у него особое тело.

Реестр продюсеров: имя свойства → продюсер. Неизвестное внешнее свойство —
ошибка, а не молчаливый пропуск.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .. import paths, textio, versioning
from ..errors import XgenError

BODY_ROOT = paths.BODIES


class BodyError(XgenError):
    """Тело не построено: нет данных, ассета или продюсера."""


@lru_cache(maxsize=None)
def settings() -> dict:
    return json.loads((paths.DATA / "bodies.json").read_text(encoding="utf-8"))


def external_properties(model, kind: str) -> list[str]:
    return [prop.name for prop in model.properties(kind)
            if prop.type_name == "ExternalProperty"]


def _write(path: Path, text: str) -> Path:
    return textio.write_body(path, text)


def _write_bytes(path: Path, data: bytes) -> Path:
    return textio.write_binary(path, data)


# ---------------------------------------------------------------- продюсеры


def module(property_name: str, kind: str, name: str) -> str:
    data = settings()["external"]
    text = data["module"].format(property=property_name, kind=kind, name=name)
    if kind == "CommonModule":
        for method in ("ПодпискаНаСобытие1ПриЗаписи",
                       "ПодпискаНаСобытие1ПередЗаписью"):
            text += ("\nПроцедура %s(Источник, Отказ) Экспорт\n"
                     "КонецПроцедуры\n" % method)
    return text


def help_files(lang: str = "ru") -> dict[str, str]:
    data = settings()
    return {
        "Ext/Help.xml": data["templates"]["help"].format(lang=lang),
        "Ext/Help/%s.html" % lang: data["external"]["helpText"].format(
            kind="Help", name=lang),
    }


def _add_implicit_rights(data: dict, rights: list[str]) -> list[str]:
    """Дописать права, которые платформа формата < 2.20 восстанавливает сама.

    В XML 2.19 платформа считает отсутствующие права из `implicitRights`
    значениями по умолчанию `true` и возвращает их при выгрузке. Порядок
    прав — как в `defaultRights`.
    """
    implicit = data.get("implicitRights") or {}
    if not implicit or versioning.at_least(versioning.current(),
                                           implicit["before"]):
        return rights
    order = {name: index
             for index, name in enumerate(data.get("defaultRights") or [])}
    for name in implicit["names"]:
        if name in rights:
            continue
        rank = order.get(name, len(order))
        at = len(rights)
        for index, existing in enumerate(rights):
            if order.get(existing, len(order)) > rank:
                at = index
                break
        rights.insert(at, name)
    return rights


def rights_xml(config_name: str, rights: list[str] | None = None) -> str:
    data = settings()
    rights = _add_implicit_rights(
        data, list(rights or data["defaultRights"]))
    blocks = "".join(data["templates"]["right"].format(name=name)
                     for name in rights)
    return data["templates"]["rights"].format(config=config_name,
                                              rights=blocks)


def wsdefinition(name: str, state: str = "filled") -> str:
    namespace = "urn:metadata_tools"
    if state in ("minimal", "varied"):
        namespace += ":" + state
    return settings()["templates"]["wsdefinition"].format(
        name=name, namespace=namespace)


def package_bytes(namespace: str | None = None,
                  items: list[dict] | None = None) -> bytes:
    """`Ext/Package.bin` — XML, но с расширением .bin."""
    return textio.encode_xml(package_xml(namespace, items))


STYLE_FILES = {
    "minimal": "style_minimal.xml",
    "filled": "style.xml",
    "varied": "style_varied.xml",
}


def style_xml(state: str = "filled") -> str:
    """Тело стиля: минимальный, заполненный или другой вариант."""
    name = STYLE_FILES.get(state, STYLE_FILES["filled"])
    text = (BODY_ROOT / name).read_text(
        encoding="utf-8-sig").rstrip("\r\n")
    if (versioning.at_least(versioning.current(), "2.21")
            and text.count("<Item ") > 1):
        found = re.search(
            r'<Item name="ActivityColor">\s*<Color>([^<]+)</Color>', text)
        if found:
            first = (
                '\t<Item name="FirstBrand">\n'
                "\t\t<Color>%s</Color>\n"
                "\t</Item>\n" % found.group(1))
            text = text.replace("</Style>", first + "</Style>")
    return text


def command_interface_xml(commands: list[str] | None = None) -> str:
    """Тело интерфейса команд подсистемы: один или несколько команд."""
    from xml.sax.saxutils import escape

    data = settings()
    commands = list(commands or data["external"]["commandInterfaceCommands"])
    blocks = "".join(
        '\t\t<Command name="%s">\n'
        "\t\t\t<Visibility>\n"
        "\t\t\t\t<xr:Common>true</xr:Common>\n"
        "\t\t\t</Visibility>\n"
        "\t\t</Command>\n" % escape(command)
        for command in commands)
    text = (BODY_ROOT / "command_interface.xml").read_text(
        encoding="utf-8-sig").rstrip("\r\n")
    return text.replace("__COMMANDS__", blocks)


def package_xml(namespace: str | None = None,
                items: list[dict] | None = None) -> str:
    """Тело XDTO-пакета; платформа хранит его в `Ext/Package.bin` как XML."""
    from xml.sax.saxutils import escape

    data = settings()
    namespace = namespace or data["external"]["packageNamespace"]
    items = items or [
        {"tag": "property", "name": "Свойство1"},
        {"tag": "valueType", "name": "ТипЗначения1"},
        {"tag": "objectType", "name": "ТипОбъекта1"},
    ]
    elements = "".join(
        '\t<%s name="%s"/>\n' % (escape(item["tag"]), escape(item["name"]))
        for item in items)
    text = (BODY_ROOT / "package.xml").read_text(
        encoding="utf-8-sig").rstrip("\r\n")
    return (text.replace("__NAMESPACE__", escape(namespace))
            .replace("__ITEMS__", elements))


def aggregates_xml(name: str, *, use: str = "Auto",
                   periodicity: str = "Auto",
                   dimensions=()) -> str:
    """Тело агрегатов регистра накопления.

    Пустые `<Dimensions/>` платформа принимает: проверено на образце
    `СравнениеCFXML`. Если измерения известны, они добавляются ссылками.
    """
    from xml.sax.saxutils import escape

    from ..render import det_uuid

    aggregate_id = det_uuid("AccumulationRegister.Aggregate", name)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<AccumulationRegisterAggregates'
        ' xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"'
        ' xmlns:v8="http://v8.1c.ru/8.1/data/core"'
        ' xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"'
        ' xmlns:xs="http://www.w3.org/2001/XMLSchema"'
        ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
        ' version="2.20">',
        '\t<Aggregate id="%s">' % aggregate_id,
        "\t\t<Use>%s</Use>" % escape(use),
        "\t\t<Periodicity>%s</Periodicity>" % escape(periodicity),
    ]
    if dimensions:
        lines.append("\t\t<Dimensions>")
        lines.extend(
            '\t\t\t<Dimension ref="AccumulationRegister.%s.Dimension.%s">true</Dimension>'
            % (escape(name), escape(dimension))
            for dimension in dimensions)
        lines.append("\t\t</Dimensions>")
    else:
        lines.append("\t\t<Dimensions/>")
    lines.extend(["\t</Aggregate>", "</AccumulationRegisterAggregates>"])
    return "\n".join(lines)


FLOWCHART_FILES = {
    "minimal": "flowchart.xml",
    "filled": "flowchart_filled.xml",
    "varied": "flowchart_varied.xml",
}


def flowchart_xml(name: str, state: str = "minimal") -> str:
    """Схема бизнес-процесса: минимальная, заполненная или другой вариант."""
    from ..render import det_uuid

    file = FLOWCHART_FILES.get(state, FLOWCHART_FILES["minimal"])
    text = (BODY_ROOT / file).read_text(
        encoding="utf-8-sig").rstrip("\r\n")
    replacements = {
        "__START__": det_uuid("BusinessProcess", name, "Flowchart.Start"),
        "__FINISH__": det_uuid("BusinessProcess", name, "Flowchart.Finish"),
        "__WORK__": det_uuid("BusinessProcess", name, "Flowchart.Work"),
        "__GATE__": det_uuid("BusinessProcess", name, "Flowchart.Gate"),
        "__PROCESS__": det_uuid("BusinessProcess", name, "Flowchart.Process"),
    }
    for placeholder, value in replacements.items():
        text = text.replace(placeholder, value)
    return text



def form_asset(form_type: str = "Managed", kind: str = "") -> tuple[str, bytes]:
    """Ассет формы: (относительный путь, байты)."""
    data = settings()["formAssets"]
    if form_type == "Ordinary":
        asset = data["ordinary"]
    elif kind == "Document" and form_type in ("Object", "Choice", "List"):
        asset = data[form_type.lower()]
    else:
        asset = data["empty"]
    path = BODY_ROOT / "forms" / asset
    if not path.is_file():
        raise BodyError("нет ассета формы: %s" % path)
    return asset, path.read_bytes()


# Реестр: точное имя свойства или суффикс.
PRODUCERS = {
    "Help": "help",
    "Rights": "rights",
    "WSDefinition": "wsdefinition",
    "Form": "form",
    "AdditionalIndexes": "additional_indexes",
    "Template": "template",
    "Picture": "picture",
    "Schedule": "schedule",
    "Content": "content",
    "Style": "style",
    "CommandInterface": "command_interface",
    "Package": "package",
    "Aggregates": "aggregates",
    "Flowchart": "flowchart",
}
MODULE_SUFFIX = "Module"

ADDITIONAL_INDEXES_HEADER = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<AdditionalIndexes xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"'
    ' xmlns:v8="http://v8.1c.ru/8.1/data/core"'
    ' xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"'
    ' xmlns:xs="http://www.w3.org/2001/XMLSchema"'
    ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
    ' version="2.20">\n')


@lru_cache(maxsize=None)
def additional_indexes_settings() -> dict:
    path = BODY_ROOT / "additional_indexes.json"
    return json.loads(path.read_text(encoding="utf-8"))


def additional_indexes_xml(kind: str, name: str, fields: list[str],
                           index_name: str) -> str:
    """Тело `Ext/AdditionalIndexes.xml` для таблицы владельца."""
    from xml.sax.saxutils import escape

    from ..render import det_uuid

    index_id = det_uuid("AdditionalIndex", "%s.%s" % (kind, name))
    lines = [
        '\t<AdditionalIndex id="%s">' % index_id,
        "\t\t<Name>%s</Name>" % escape(index_name),
        "\t\t<Table>%s.%s</Table>" % (kind, escape(name)),
    ]
    if fields:
        lines.append("\t\t<IndexedFields>")
        lines.extend("\t\t\t<Field>%s</Field>" % escape(field)
                     for field in fields)
        lines.append("\t\t</IndexedFields>")
    else:
        lines.append("\t\t<IndexedFields/>")
    lines.append("\t\t<AdditionalFields/>")
    lines.append("\t</AdditionalIndex>")
    return ADDITIONAL_INDEXES_HEADER + "\n".join(lines) + "\n</AdditionalIndexes>"


PICTURE_DENSITIES = (
    ("85.png", "bldpi"),
    ("100.png", "ldpi"),
    ("125.png", "aldpi"),
    ("150.png", "mdpi"),
    ("175.png", "amdpi"),
    ("200.png", "hdpi"),
    ("300.png", "xdpi"),
    ("400.png", "udpi"),
)


@lru_cache(maxsize=None)
def picture_xml_bytes(transparent: bool = False) -> bytes:
    text = (BODY_ROOT / "picture.xml").read_text(
        encoding="utf-8-sig").rstrip("\r\n")
    text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    if transparent:
        text = text.replace("<xr:LoadTransparent>false</xr:LoadTransparent>",
                            "<xr:LoadTransparent>true</xr:LoadTransparent>")
    return b"\xef\xbb\xbf" + text.encode("utf-8")


def _png_bytes(color=(0, 0, 0, 0)) -> bytes:
    import struct
    import zlib

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    raw = b"\x00" + bytes(color)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@lru_cache(maxsize=None)
def picture_zip_bytes(variant: int = 0) -> bytes:
    import io
    import zipfile

    manifest = "\r\n".join([
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        "<Picture>",
        *('\t<PictureVariant name="%s" screenDensity="%s"/>' % item
          for item in PICTURE_DENSITIES),
        "</Picture>"])
    color = ((0, 0, 0, 0), (255, 0, 0, 255), (0, 128, 255, 255))[variant % 3]
    data = _png_bytes(color)
    buffer = io.BytesIO()
    # Время фиксировано: иначе zip двух прогонов различается метаданными,
    # хотя содержимое одно, и побайтовое сравнение с выгрузкой ложно падает.
    stamp = (1980, 1, 1, 0, 0, 0)
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, payload in [("manifest.xml", manifest),
                              *[(item[0], data) for item in PICTURE_DENSITIES]]:
            info = zipfile.ZipInfo(name, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            archive.writestr(info, payload)
    return buffer.getvalue()


def picture_files(state: str = "filled") -> dict[str, bytes]:
    """Файлы картинки: XML + zip; состояние меняет прозрачность и PNG."""
    return {
        "Ext/Picture.xml": picture_xml_bytes(state == "varied"),
        "Ext/Picture/Picture.zip": picture_zip_bytes(
            {"minimal": 0, "filled": 1, "varied": 2}.get(state, 1)),
    }


@lru_cache(maxsize=None)
def schedule_xml_bytes(state: str = "filled") -> bytes:
    text = (BODY_ROOT / "schedule.xml").read_text(
        encoding="utf-8-sig").rstrip("\r\n")
    if state == "filled":
        text = (text.replace('BeginDate="0001-01-01"', 'BeginDate="2024-01-01"')
                .replace('EndDate="0001-01-01"', 'EndDate="2024-12-31"')
                .replace('CompletionInterval="3600"',
                         'CompletionInterval="1800"'))
    elif state == "varied":
        text = (text.replace("<ent:WeekDays>1 2 3 4 5 6 7</ent:WeekDays>",
                             "<ent:WeekDays>1 2 3 4 5</ent:WeekDays>")
                .replace('RepeatPause="0"', 'RepeatPause="60"'))
    text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    return b"\xef\xbb\xbf" + text.encode("utf-8")


@lru_cache(maxsize=None)
def content_xml_bytes() -> bytes:
    text = (BODY_ROOT / "content.xml").read_text(
        encoding="utf-8-sig").rstrip("\r\n")
    text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    return b"\xef\xbb\xbf" + text.encode("utf-8")


def content_body_bytes(state: str = "minimal") -> bytes:
    """Содержимое плана обмена: один, два или другой набор объектов."""
    items = [("Catalog.Справочник_UpdateDBCfg", "Deny")]
    if state == "filled":
        items.append(("Catalog.Справочник2_UpdateDBCfg", "Deny"))
    elif state == "varied":
        items = [("Catalog.Справочник2_UpdateDBCfg", "Deny")]
    from ..render import det_uuid

    # Порядок `Item` платформа задаёт по uuid объекта (как `RegisterRecords`).
    items.sort(key=lambda item: (
        det_uuid(*item[0].split(".", 1)), item[0]))
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<ExchangePlanContent xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"'
        ' xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"'
        ' xmlns:xs="http://www.w3.org/2001/XMLSchema"'
        ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
        ' version="2.20">',
    ]
    for metadata, auto_record in items:
        lines.extend([
            "\t<Item>",
            "\t\t<Metadata>%s</Metadata>" % metadata,
            "\t\t<AutoRecord>%s</AutoRecord>" % auto_record,
            "\t</Item>",
        ])
    lines.append("</ExchangePlanContent>")
    return textio.encode_xml("\n".join(lines))


def standalone_content_bytes(state: str = "filled", model=None) -> bytes:
    """`Ext/StandaloneConfigurationContent.bin` — XML состава автономной КФ.

    Состав узлов XML берётся из XDTO-типа `StandaloneContent`: например,
    `DataExchangeSettings` появился только в 8.3.22 (формат 2.15).
    """
    items = [("Constant", "Константа_Конфигурация")]
    if state == "filled":
        items.append(("Constant", "Константа2_Конфигурация"))
    elif state == "varied":
        items = [("Constant", "Константа2_Конфигурация")]
    from ..render import det_uuid

    # Платформа хранит состав в порядке uuid объектов.
    items.sort(key=lambda item: (det_uuid(*item), item))
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<StandaloneContent xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"'
        ' xmlns:xs="http://www.w3.org/2001/XMLSchema"'
        ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
        ' version="2.20">',
    ]
    for kind, name in items:
        lines.extend([
            "\t<UsedItem>",
            "\t\t<Metadata>%s.%s</Metadata>" % (kind, name),
            "\t</UsedItem>",
        ])
    include_settings = True
    exchange_fields = [
        ("ExchangeOnChangeData", "true"),
        ("ExchangePeriod", "300"),
        ("TransactionCount", "1000"),
        ("InactiveNodesCleanupTimeout", "0"),
    ]
    if model is not None:
        content_props = {prop.name for prop in
                         model.type_properties("StandaloneContent")}
        include_settings = "DataExchangeSettings" in content_props
        if include_settings:
            settings_props = {prop.name for prop in
                              model.type_properties(
                                  "StandaloneDataExchangeSettings")}
            exchange_fields = [item for item in exchange_fields
                               if item[0] in settings_props]
    if include_settings:
        lines.append("\t<DataExchangeSettings>")
        for name, value in exchange_fields:
            lines.append("\t\t<%s>%s</%s>" % (name, value, name))
        lines.append("\t</DataExchangeSettings>")
    lines.append("</StandaloneContent>")
    return textio.encode_xml("\n".join(lines))


def template_bytes(state: str = "filled") -> bytes:
    """Тело макета: ширина колонки как различимый вариант."""
    text = (BODY_ROOT / "sheets" / "Template_Spreadsheet.xml").read_text(
        encoding="utf-8-sig")
    width = {"minimal": "196", "filled": "197", "varied": "201"}.get(
        state, "197")
    text = text.replace("<width>197</width>", "<width>%s</width>" % width, 1)
    return textio.encode_xml(text)


def write_additional_indexes(model, kind: str, name: str, dst: Path,
                             fields: list[str] | None = None) -> list[Path]:
    """Записать только `Ext/AdditionalIndexes.xml` (если вид поддержан)."""
    config = additional_indexes_settings()["owners"].get(kind)
    if not config:
        return []
    fields = list(fields or config["fields"])
    return [_write(Path(dst) / "Ext" / "AdditionalIndexes.xml",
                   additional_indexes_xml(kind, name, fields,
                                          config["name"]))]


def build(model, kind: str, name: str, dst: Path, *,
          modules: bool = True, help: bool = True, rights: bool = True,
          indexes: bool = True, config_name: str = "Конфигурация",
          lang: str = "ru", form_type: str = "Managed",
          index_fields: list[str] | None = None) -> list[Path]:
    """Построить внешние файлы вида. Возвращает список путей."""
    dst = Path(dst)
    written: list[Path] = []
    for property_name in external_properties(model, kind):
        if property_name == "AdditionalIndexes":
            if not indexes:
                continue
            config = additional_indexes_settings()["owners"].get(kind)
            if config:
                fields = list(index_fields or config["fields"])
                written.append(_write(
                    dst / "Ext" / "AdditionalIndexes.xml",
                    additional_indexes_xml(kind, name, fields,
                                           config["name"])))
            continue
        if property_name.endswith(MODULE_SUFFIX):
            if modules:
                written.append(_write(
                    dst / "Ext" / (property_name + ".bsl"),
                    module(property_name, kind, name)))
            continue
        producer = PRODUCERS.get(property_name)
        if producer == "help":
            if not help:
                continue
            for relative, text in help_files(lang).items():
                written.append(_write(dst / relative, text))
        elif producer == "rights":
            if rights:
                written.append(_write(dst / "Ext" / "Rights.xml",
                                      rights_xml(config_name)))
        elif producer == "wsdefinition":
            written.append(_write(dst / "Ext" / "WSDefinition.xml",
                                  wsdefinition(name)))
        elif producer == "form":
            asset, data = form_asset(form_type, kind)
            suffix = ".bin" if asset.endswith(".bin") else ".xml"
            written.append(_write_bytes(dst / "Ext" / ("Form" + suffix), data))
        elif producer == "template":
            # Тело макета пишется только для объекта CommonTemplate;
            # у ребёнка Template его строит матрица.
            if kind != "CommonTemplate":
                continue
            written.append(_write_bytes(dst / "Ext" / "Template.xml",
                                        template_bytes()))
        elif producer == "picture":
            for relative, data in picture_files().items():
                written.append(_write_bytes(dst / relative, data))
        elif producer == "schedule":
            written.append(_write_bytes(dst / "Ext" / "Schedule.xml",
                                        schedule_xml_bytes()))
        elif producer == "content":
            if kind == "Configuration":
                written.append(_write_bytes(
                    dst / "Ext" / "StandaloneConfigurationContent.bin",
                    standalone_content_bytes()))
            else:
                written.append(_write_bytes(dst / "Ext" / "Content.xml",
                                            content_xml_bytes()))
        elif producer == "style":
            written.append(_write(dst / "Ext" / "Style.xml", style_xml()))
        elif producer == "command_interface":
            written.append(_write(dst / "Ext" / "CommandInterface.xml",
                                  command_interface_xml()))
        elif producer == "package":
            written.append(_write_bytes(dst / "Ext" / "Package.bin",
                                        package_bytes()))
        elif producer == "aggregates":
            written.append(_write(dst / "Ext" / "Aggregates.xml",
                                  aggregates_xml(name)))
        elif producer == "flowchart":
            written.append(_write(dst / "Ext" / "Flowchart.xml",
                                  flowchart_xml(name)))
        else:
            if property_name in settings().get("optional", []):
                continue
            raise BodyError("нет продюсера для внешнего свойства %s.%s"
                            % (kind, property_name))
    return written
