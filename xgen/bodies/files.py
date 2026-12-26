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

from .. import languages, paths, textio, values, versioning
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


def help_files(lang: str | None = None, langs=None) -> dict[str, str]:
    data = settings()
    if langs is not None:
        codes = sorted(langs)
    elif lang is not None:
        codes = [lang]
    else:
        codes = sorted(languages.current())
    if len(codes) == 1:
        xml = data["templates"]["help"].format(lang=codes[0])
    else:
        pages = "\n".join("\t<Page>%s</Page>" % code for code in codes)
        xml = data["templates"]["help"].replace(
            "\t<Page>{lang}</Page>", pages)
    files = {"Ext/Help.xml": xml}
    for code in codes:
        files["Ext/Help/%s.html" % code] = data["external"]["helpText"].format(
            kind="Help", name=code)
    return files


def _help_extra(extra: str) -> str:
    """Дописать содержимое справки так, как его сохраняет платформа."""
    if not extra:
        return ""
    lines = extra.splitlines()
    head = lines[0] if lines else ""
    rest = "\n".join(lines[1:]).strip("\n")
    return "<html><p>%s\n</p>%s</html>" % (head, rest)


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


def _rights_object_key(name: str, uuid_map: dict | None = None) -> tuple[str, str]:
    """Порядок `<object>` в `Ext/Rights.xml`: по uuid объекта, как в платформе."""
    from ..render import det_uuid

    if uuid_map and name in uuid_map:
        return (str(uuid_map[name]).lower(), "")
    parts = name.split(".")
    if len(parts) == 4 and parts[2] == "StandardAttribute":
        return (det_uuid(parts[0], parts[1]).lower(), parts[3])
    if len(parts) == 4:
        return (det_uuid("%s.%s" % (parts[0], parts[2]),
                         "%s.%s" % (parts[1], parts[3]), "child").lower(), "")
    if len(parts) == 6 and parts[2] == "TabularSection" and parts[4] == "Attribute":
        return (det_uuid("%s.%s.%s" % (parts[0], parts[2], parts[4]),
                         "%s.%s.%s" % (parts[1], parts[3], parts[5]),
                         "child").lower(), "")
    if len(parts) == 2:
        return (det_uuid(parts[0], parts[1]).lower(), "")
    return (name, "")


def _render_right_item(item) -> str:
    from xml.sax.saxutils import escape

    if isinstance(item, str):
        name, value, restriction = item, True, None
    else:
        name = item["name"]
        value = bool(item.get("value", True))
        restriction = item.get("restriction")
    lines = [
        "\t\t<right>",
        "\t\t\t<name>%s</name>" % escape(name),
        "\t\t\t<value>%s</value>" % ("true" if value else "false"),
    ]
    if restriction:
        lines.extend([
            "\t\t\t<restrictionByCondition>",
            "\t\t\t\t<condition>%s</condition>" % escape(restriction),
            "\t\t\t</restrictionByCondition>",
        ])
    lines.append("\t\t</right>\n")
    return "\n".join(lines)


def rights_xml(config_name: str, rights: list[str] | None = None, *,
               flags: dict | None = None, objects: list[dict] | None = None,
               templates: list[dict] | None = None,
               uuid_map: dict | None = None) -> str:
    from xml.sax.saxutils import escape

    data = settings()
    role_flags = flags or {}
    set_new = bool(role_flags.get("setForNewObjects", False))
    set_attr = bool(role_flags.get("setForAttributesByDefault", True))
    indep = bool(role_flags.get("independentRightsOfChildObjects", False))
    entries = []
    root_list = data["defaultRights"] if rights is None else rights
    if root_list:
        root_rights = (list(root_list) if set_new
                       else _add_implicit_rights(data, list(root_list)))
        entries.append(("Configuration." + config_name, root_rights))
    for obj in objects or ():
        entries.append((obj["name"], obj.get("rights") or ()))
    entries.sort(key=lambda pair: _rights_object_key(pair[0], uuid_map))
    body = []
    for obj_name, obj_rights in entries:
        blocks = "".join(_render_right_item(item) for item in obj_rights)
        body.append("\t<object>\n\t\t<name>%s</name>\n%s\t</object>\n"
                    % (escape(obj_name), blocks))
    for tpl in sorted(templates or (), key=lambda t: t["name"]):
        body.append(
            "\t<restrictionTemplate>\n"
            "\t\t<name>%s</name>\n"
            "\t\t<condition>%s</condition>\n"
            "\t</restrictionTemplate>\n"
            % (escape(tpl["name"]), escape(tpl["condition"])))
    header = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Rights xmlns="http://v8.1c.ru/8.2/roles"'
        ' xmlns:xs="http://www.w3.org/2001/XMLSchema"'
        ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
        ' xsi:type="Rights" version="2.20">\n'
        "\t<setForNewObjects>%s</setForNewObjects>\n"
        "\t<setForAttributesByDefault>%s</setForAttributesByDefault>\n"
        "\t<independentRightsOfChildObjects>%s</independentRightsOfChildObjects>\n"
        % ("true" if set_new else "false",
           "true" if set_attr else "false",
           "true" if indep else "false")
    )
    return header + "".join(body) + "</Rights>\n"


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
            first = values.fragment("style_first_brand", color=found.group(1))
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


CLIENT_INTERFACE_FILES = {
    "minimal": "client_application_interface_minimal.xml",
    "filled": "client_application_interface_filled.xml",
}


def client_application_interface_xml(state: str = "filled") -> str:
    """`Ext/ClientApplicationInterface.xml`: раскладка панелей клиента."""
    name = CLIENT_INTERFACE_FILES.get(state, CLIENT_INTERFACE_FILES["filled"])
    text = (BODY_ROOT / name).read_text(
        encoding="utf-8-sig").rstrip("\r\n")
    if state == "varied":
        text = text.replace("<height>1</height>", "<height>2</height>", 1)
    return text


HOME_PAGE_WORK_AREA_FILES = {
    "minimal": "home_page_work_area_minimal.xml",
    "filled": "home_page_work_area_filled.xml",
    "varied": "home_page_work_area_varied.xml",
}


def home_page_work_area_xml(state: str = "filled") -> str:
    """`Ext/HomePageWorkArea.xml`: стартовая страница с колонками."""
    name = HOME_PAGE_WORK_AREA_FILES.get(
        state, HOME_PAGE_WORK_AREA_FILES["filled"])
    return (BODY_ROOT / name).read_text(
        encoding="utf-8-sig").rstrip("\r\n")


def home_page_work_area_files(state: str = "filled") -> dict[str, str]:
    """Файлы стартовой страницы (алиас StartPageWorkingArea — тот же путь)."""
    return {"Ext/HomePageWorkArea.xml": home_page_work_area_xml(state)}


def main_section_command_interface_xml(state: str = "filled") -> str:
    """`Ext/MainSectionCommandInterface.xml`: команды основного раздела."""
    sets = (settings()["external"].get("mainSectionCommandSets") or {})
    commands = sets.get(state) or settings()["external"][
        "commandInterfaceCommands"]
    return command_interface_xml(commands)


CONFIG_PICTURE_STATES = {
    "minimal": (0, 0, 0, 0),
    "filled": (255, 0, 0, 255),
    "varied": (0, 128, 255, 255),
}


def config_picture_files(property_name: str, state: str = "filled") \
        -> dict[str, str | bytes]:
    """Корневая картинка: `Ext/<Имя>.xml` и `Ext/<Имя>/Picture.png`."""
    color = CONFIG_PICTURE_STATES.get(
        state, CONFIG_PICTURE_STATES["filled"])
    text = (BODY_ROOT / "picture.xml").read_text(
        encoding="utf-8-sig").rstrip("\r\n")
    text = text.replace("<xr:Abs>Picture.zip</xr:Abs>",
                        "<xr:Abs>Picture.png</xr:Abs>")
    return {
        "Ext/%s.xml" % property_name: text,
        "Ext/%s/Picture.png" % property_name: _png_bytes(color),
    }


PARENT_CONFIGURATIONS_REMOVED = b"\xef\xbb\xbf{6,0,0,0,1,0}"
MOBILE_SIGNATURE_TEXT = ('{2,"","",\n{\n{0},\n{0},\n{0},\n{0}\n},0}')


def parent_configurations_bytes() -> bytes:
    """`Ext/ParentConfigurations.bin`: валидный маркер снятой поддержки."""
    return PARENT_CONFIGURATIONS_REMOVED


def mobile_signature_bytes(state: str = "minimal") -> bytes:
    """`Ext/MobileClientSignature.bin`: пустая подпись v2 (44 байта)."""
    text = MOBILE_SIGNATURE_TEXT
    if state == "varied":
        text = text.replace("},0}", "},1}")
    elif state == "filled":
        text = text.replace('"",""', '"key","digest"')
    return b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8")


def mobile_signature_files(state: str = "minimal") -> dict[str, bytes]:
    """Файлы подписи мобильного клиента (алиас — тот же путь)."""
    return {"Ext/MobileClientSignature.bin": mobile_signature_bytes(state)}


INTERFACE_BODIES = {
    "minimal": b"Interface minimal\r\n",
    "filled": b"Interface filled\r\n",
    "varied": b"Interface varied\r\n",
}


def interface_bytes(state: str = "filled") -> bytes:
    """`Interfaces/<Имя>/Ext/Interface.bin`: непрозрачное тело интерфейса."""
    return INTERFACE_BODIES.get(state, INTERFACE_BODIES["filled"])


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
    "ParentConfigurations": "parent_configurations",
    "MobileClientSignature": "mobile_signature",
    "MobileClientSign": "mobile_signature",
    "HomePageWorkArea": "home_page_work_area",
    "StartPageWorkingArea": "home_page_work_area",
    "MainSectionCommandInterface": "main_section_command_interface",
    "MainSectionPicture": "config_picture",
    "ClientApplicationInterface": "client_application_interface",
    "Logo": "config_picture",
    "Splash": "config_picture",
    "Interface": "interface",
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


def _build_module(ctx):
    if not ctx["modules"]:
        return {}
    return {"Ext/%s.bsl" % ctx["property_name"]:
            module(ctx["property_name"], ctx["kind"], ctx["name"])}


def _case_module(ctx):
    templates = (ctx["data"].get("content") or {}).get("module") or {}
    state = ctx["state"]
    if state not in templates:
        raise BodyError("нет содержимого module/%s" % state)
    return {"Ext/%s.bsl" % ctx["property_name"]: templates[state]}


def _build_help(ctx):
    if not ctx["help"]:
        return {}
    if ctx.get("langs") is not None:
        return help_files(langs=ctx["langs"])
    if not languages.is_default() and ctx["lang"] == "ru":
        return help_files(langs=languages.current())
    return help_files(ctx["lang"])


def _case_help(ctx):
    if ctx.get("langs") is not None:
        files = dict(help_files(langs=ctx["langs"]))
    elif not languages.is_default():
        files = dict(help_files(langs=languages.current()))
    else:
        files = dict(help_files("ru"))
    state = ctx["state"]
    if state == "empty":
        return {path: "" for path in files}
    if state == "minimal":
        return files
    extra = ((ctx["data"].get("content") or {}).get("help") or {}).get(
        state, "")
    return {path: (text + _help_extra(extra) if path.endswith(".html")
                   else text)
            for path, text in files.items()}


def _build_rights(ctx):
    if not ctx["rights"]:
        return {}
    return {"Ext/Rights.xml": rights_xml(ctx["config_name"])}


def _case_rights(ctx):
    content = ((ctx["data"].get("content") or {}).get("rights") or {})
    spec = content.get(ctx["state"])
    if isinstance(spec, dict):
        root = spec.get("root")
        root_rights = None if root == "default" else root
        return {"Ext/Rights.xml": rights_xml(
            ctx["config_name"], root_rights, flags=spec.get("flags"),
            objects=spec.get("objects"), templates=spec.get("templates"))}
    return {"Ext/Rights.xml": rights_xml(ctx["config_name"], spec)}


def _build_wsdefinition(ctx):
    return {"Ext/WSDefinition.xml": wsdefinition(ctx["name"])}


def _case_wsdefinition(ctx):
    return {"Ext/WSDefinition.xml": wsdefinition(
        ctx["name"], ctx["state"])}


def _build_form(ctx):
    asset, data = form_asset(ctx["form_type"], ctx["kind"])
    suffix = ".bin" if asset.endswith(".bin") else ".xml"
    return {"Ext/Form" + suffix: data}


def _case_form(ctx):
    state = ctx["state"]
    if state not in ("ordinary", "managed"):
        raise BodyError("нет состояния формы: %s" % state)
    form_type = "Ordinary" if state == "ordinary" else "Managed"
    asset, body = form_asset(form_type, ctx["kind"])
    suffix = ".bin" if asset.endswith(".bin") else ".xml"
    return {"Ext/Form" + suffix: body}


def _build_template(ctx):
    if ctx["kind"] != "CommonTemplate":
        return {}
    return {"Ext/Template.xml": template_bytes()}


def _case_template(ctx):
    return {"Ext/Template.xml": template_bytes(ctx["state"])}


def _build_picture(ctx):
    return picture_files()


def _case_picture(ctx):
    return picture_files(ctx["state"])


def _build_schedule(ctx):
    return {"Ext/Schedule.xml": schedule_xml_bytes()}


def _case_schedule(ctx):
    return {"Ext/Schedule.xml": schedule_xml_bytes(ctx["state"])}


def _build_content(ctx):
    if ctx["kind"] == "Configuration":
        return {"Ext/StandaloneConfigurationContent.bin":
                standalone_content_bytes()}
    return {"Ext/Content.xml": content_xml_bytes()}


def _case_content(ctx):
    return {"Ext/Content.xml": content_body_bytes(ctx["state"])}


def _build_style(ctx):
    return {"Ext/Style.xml": style_xml()}


def _case_style(ctx):
    return {"Ext/Style.xml": style_xml(ctx["state"])}


def _build_command_interface(ctx):
    return {"Ext/CommandInterface.xml": command_interface_xml()}


def _case_command_interface(ctx):
    content = ((ctx["data"].get("content") or {}).get("commandInterface")
               or {})
    return {"Ext/CommandInterface.xml": command_interface_xml(
        content.get(ctx["state"]))}


def _build_package(ctx):
    return {"Ext/Package.bin": package_bytes()}


def _case_package(ctx):
    content = ((ctx["data"].get("content") or {}).get("package") or {})
    return {"Ext/Package.bin": package_bytes(
        items=content.get(ctx["state"]))}


def _build_aggregates(ctx):
    return {"Ext/Aggregates.xml": aggregates_xml(ctx["name"])}


def _case_aggregates(ctx):
    content = ((ctx["data"].get("content") or {}).get("aggregates") or {})
    values = content.get(ctx["state"]) or {}
    return {"Ext/Aggregates.xml": aggregates_xml(
        ctx["name"], use=values.get("use", "Auto"),
        periodicity=values.get("periodicity", "Auto"))}


def _build_flowchart(ctx):
    return {"Ext/Flowchart.xml": flowchart_xml(ctx["name"])}


def _case_flowchart(ctx):
    return {"Ext/Flowchart.xml": flowchart_xml(
        ctx["name"], ctx["state"])}


def _build_client_interface(ctx):
    return {"Ext/ClientApplicationInterface.xml":
            client_application_interface_xml()}


def _case_client_interface(ctx):
    return {"Ext/ClientApplicationInterface.xml":
            client_application_interface_xml(ctx["state"])}


def _build_home_page(ctx):
    return home_page_work_area_files()


def _case_home_page(ctx):
    return home_page_work_area_files(ctx["state"])


def _build_main_section_interface(ctx):
    return {"Ext/MainSectionCommandInterface.xml":
            main_section_command_interface_xml()}


def _case_main_section_interface(ctx):
    return {"Ext/MainSectionCommandInterface.xml":
            main_section_command_interface_xml(ctx["state"])}


def _build_config_picture(ctx):
    return config_picture_files(ctx["property_name"])


def _case_config_picture(ctx):
    return config_picture_files(ctx["property_name"], ctx["state"])


def _build_parent_configurations(ctx):
    return {"Ext/ParentConfigurations.bin":
            parent_configurations_bytes()}


def _case_parent_configurations(ctx):
    return {"Ext/ParentConfigurations.bin":
            parent_configurations_bytes()}


def _build_mobile_signature(ctx):
    return mobile_signature_files()


def _case_mobile_signature(ctx):
    return mobile_signature_files(ctx["state"])


def _build_interface(ctx):
    return {"Ext/Interface.bin": interface_bytes()}


def _case_interface(ctx):
    return {"Ext/Interface.bin": interface_bytes(ctx["state"])}


def _build_additional_indexes(ctx):
    if not ctx["indexes"]:
        return {}
    config = additional_indexes_settings()["owners"].get(ctx["kind"])
    if not config:
        return {}
    fields = list(ctx["index_fields"] or config["fields"])
    return {"Ext/AdditionalIndexes.xml":
            additional_indexes_xml(ctx["kind"], ctx["name"], fields,
                                   config["name"])}


def _case_additional_indexes(ctx):
    config = additional_indexes_settings()["owners"].get(ctx["kind"])
    if config is None:
        raise BodyError("нет настроек индексов для %s" % ctx["kind"])
    fields = list(ctx["index_fields"] or config["fields"])
    return {"Ext/AdditionalIndexes.xml": additional_indexes_xml(
        ctx["kind"], ctx["name"], fields, config["name"])}


# Продюсер -> (сборка объекта, содержимое кейса состояния).
HANDLERS = {
    "module": (_build_module, _case_module),
    "help": (_build_help, _case_help),
    "rights": (_build_rights, _case_rights),
    "wsdefinition": (_build_wsdefinition, _case_wsdefinition),
    "form": (_build_form, _case_form),
    "template": (_build_template, _case_template),
    "picture": (_build_picture, _case_picture),
    "schedule": (_build_schedule, _case_schedule),
    "content": (_build_content, _case_content),
    "style": (_build_style, _case_style),
    "command_interface": (_build_command_interface, _case_command_interface),
    "package": (_build_package, _case_package),
    "aggregates": (_build_aggregates, _case_aggregates),
    "flowchart": (_build_flowchart, _case_flowchart),
    "client_application_interface": (_build_client_interface,
                                     _case_client_interface),
    "home_page_work_area": (_build_home_page, _case_home_page),
    "main_section_command_interface": (_build_main_section_interface,
                                       _case_main_section_interface),
    "config_picture": (_build_config_picture, _case_config_picture),
    "parent_configurations": (_build_parent_configurations,
                              _case_parent_configurations),
    "mobile_signature": (_build_mobile_signature, _case_mobile_signature),
    "interface": (_build_interface, _case_interface),
    "additional_indexes": (_build_additional_indexes,
                           _case_additional_indexes),
}


def _producer_name(property_name: str) -> str | None:
    if property_name.endswith(MODULE_SUFFIX):
        return "module"
    return PRODUCERS.get(property_name)


def producer_context(model, kind: str, name: str, property_name: str,
                     **options) -> dict:
    return {
        "model": model,
        "kind": kind,
        "name": name,
        "property_name": property_name,
        "modules": options.get("modules", True),
        "help": options.get("help", True),
        "rights": options.get("rights", True),
        "indexes": options.get("indexes", True),
        "config_name": options.get("config_name", "Конфигурация"),
        "lang": options.get("lang", "ru"),
        "langs": options.get("langs"),
        "form_type": options.get("form_type", "Managed"),
        "index_fields": options.get("index_fields"),
        "state": options.get("state"),
        "data": options.get("data") or {},
    }


def producer_content(property_name: str, **options) -> dict | None:
    producer = _producer_name(property_name)
    handler = HANDLERS.get(producer)
    if handler is None or handler[1] is None:
        raise BodyError("нет продюсера тела для %s.%s"
                        % (options.get("kind"), property_name))
    ctx = producer_context(**options, property_name=property_name)
    return handler[1](ctx)


def build(model, kind: str, name: str, dst: Path, *,
          modules: bool = True, help: bool = True, rights: bool = True,
          indexes: bool = True, config_name: str = "Конфигурация",
          lang: str = "ru", langs=None, form_type: str = "Managed",
          index_fields: list[str] | None = None) -> list[Path]:
    """Построить внешние файлы вида. Возвращает список путей."""
    dst = Path(dst)
    written: list[Path] = []
    for property_name in external_properties(model, kind):
        handler = HANDLERS.get(_producer_name(property_name))
        if handler is None or handler[0] is None:
            if property_name in settings().get("optional", []):
                continue
            raise BodyError("нет продюсера для внешнего свойства %s.%s"
                            % (kind, property_name))
        ctx = producer_context(
            model, kind, name, property_name, modules=modules, help=help,
            rights=rights, indexes=indexes, config_name=config_name,
            lang=lang, langs=langs, form_type=form_type,
            index_fields=index_fields)
        for relative, data in (handler[0](ctx) or {}).items():
            path = dst / relative
            written.append(_write_bytes(path, data)
                           if isinstance(data, bytes) else _write(path, data))
    return written
