"""Дефолты вида: «голый» объект -> платформа -> JSON (`DEFAULTS.md` §3).

Метод: берём пустую конфигурацию, собранную самой платформой, добавляем в неё
объект только с `uuid` и именем, импортируем в свежую ИБ и выгружаем обратно.
Всё, что появилось в выгрузке, — умолчания платформы.

Модуль не хранит абсолютных путей и не требует ничего, кроме `ibcmd`.
"""

from __future__ import annotations

import datetime
import json
import re
import shutil
from pathlib import Path

from . import paths
from .errors import XgenError
from .platform import ibcmd as platform
from .render import det_uuid

MD = "{http://v8.1c.ru/8.3/MDClasses}"
XSI = "{http://www.w3.org/2001/XMLSchema-instance}"

SKIP_PROPERTIES = {"Name", "Synonym", "Comment"}

# Формы «голого» объекта: от самой строгой к самой мягкой. Первая принятая
# записывается в `minimal_form`.
BARE_FORMS = (
    {"label": "uuid+Name+ChildObjects", "synonym": False, "children": True},
    {"label": "uuid+Name+Synonym+Comment+ChildObjects", "synonym": True,
     "children": True},
    {"label": "uuid+Name+Synonym+Comment", "synonym": True, "children": False},
)

# Отказы, которые говорят о форме нашего «голого» объекта, а не о виде:
# их нельзя выдавать за причину, по которой вид не грузится пустым.
FORM_ARTIFACT = re.compile(
    r"ожидаемое ChildObjects|Текущее ChildObjects|Отсутствует внутренняя информация")


class ProbeError(XgenError):
    """Прогон платформы не дал пригодного результата."""


# Вызовы платформы — общий слой, а не копия в каждом модуле.
run = platform.run
first_error = platform.first_error
sha256 = platform.sha256


# ---------------------------------------------------------------- контекст


def collections() -> dict[str, str]:
    path = paths.DATA / "kinds" / "collections.json"
    return json.loads(path.read_text(encoding="utf-8"))["collections"]


# ---------------------------------------------------------------- XML


def header_of(configuration_text: str) -> str:
    match = re.search(r"<MetaDataObject\b[^>]*>", configuration_text)
    if match is None:
        raise ProbeError("в Configuration.xml нет MetaDataObject")
    return match.group(0)


def bare_object(kind: str, header: str, name: str, uuid: str,
                with_synonym: bool, with_children: bool,
                roles=(), this_node: str | None = None) -> str:
    parts = []
    if this_node:
        parts.append("\t\t\t<xr:ThisNode>%s</xr:ThisNode>\n" % this_node)
    for prefix, category in roles:
        parts.append(
            '\t\t\t<xr:GeneratedType name="%s.%s" category="%s">\n'
            "\t\t\t\t<xr:TypeId>%s</xr:TypeId>\n"
            "\t\t\t\t<xr:ValueId>%s</xr:ValueId>\n"
            "\t\t\t</xr:GeneratedType>\n"
            % (prefix, name, category,
               det_uuid(kind, name, category + ".TypeId"),
               det_uuid(kind, name, category + ".ValueId")))
    internal = ("\t\t<InternalInfo>\n" + "".join(parts) + "\t\t</InternalInfo>\n"
                if parts else "")

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        header,
        '\t<%s uuid="%s">' % (kind, uuid),
    ]
    if internal:
        lines.append(internal.rstrip("\n"))
    lines.append("\t\t<Properties>")
    lines.append("\t\t\t<Name>%s</Name>" % name)
    if with_synonym:
        lines.extend(["\t\t\t<Synonym/>", "\t\t\t<Comment/>"])
    lines.append("\t\t</Properties>")
    if with_children:
        lines.append("\t\t<ChildObjects/>")
    lines.extend(["\t</%s>" % kind, "</MetaDataObject>"])
    return "\n".join(lines) + "\n"


def roles(kind: str, collection: str) -> list:
    """Роли генерируемых типов вида — из дескриптора `data/templates`."""
    path = paths.TEMPLATES / collection / ("%s.json" % kind)
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8")).get("roles", [])


def insert_declaration(configuration_text: str, kind: str, name: str) -> str:
    anchor = "\t\t</ChildObjects>"
    if configuration_text.count(anchor) != 1:
        raise ProbeError("в Configuration.xml нет единственного списка ChildObjects")
    return configuration_text.replace(
        anchor, "\t\t\t<%s>%s</%s>\n%s" % (kind, name, kind, anchor), 1)


def xml_version(configuration_text: str) -> str:
    match = re.search(r'version="([\d.]+)"', header_of(configuration_text))
    return match.group(1) if match else ""


# ---------------------------------------------------------------- разбор


def parse_export(path: Path) -> dict:
    """Свойства и дети выгруженного объекта — в терминах JSON дефолтов."""
    import xml.etree.ElementTree as ET

    root = ET.parse(path).getroot()
    obj = next(iter(root))
    kind = obj.tag.split("}")[-1]
    properties = obj.find(MD + "Properties")
    items = []
    for prop in properties if properties is not None else []:
        name = prop.tag.split("}")[-1]
        if name in SKIP_PROPERTIES:
            continue
        if prop.get(XSI + "nil") == "true":
            items.append({"name": name, "form": "nil"})
        elif len(prop):
            items.append({"name": name, "form": "structured"})
        else:
            value = (prop.text or "").strip()
            items.append({"name": name, "form": "text", "value": value}
                         if value else {"name": name, "form": "empty"})
    children = obj.find(MD + "ChildObjects")
    tags = []
    for child in children if children is not None else []:
        tag = child.tag.split("}")[-1]
        if tag not in tags:
            tags.append(tag)
    return {"kind": kind, "properties": items, "children": tags}


# ---------------------------------------------------------------- прогон


def probe(ibcmd: Path, kind: str, collection: str, name: str,
          work: Path, keep: bool = False) -> dict:
    """Снять дефолты вида. Возвращает документ для `defaults/kinds`."""
    work = Path(work)
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    ok, output = run(ibcmd, work, "infobase", "create",
                     "--db-path=%s" % (work / "empty"),
                     "--create-database", "--locale=ru_RU")
    if not ok:
        raise ProbeError("пустая ИБ: %s" % first_error(output))
    ok, output = run(ibcmd, work, "infobase", "config", "export",
                     "--db-path=%s" % (work / "empty"), work / "base")
    if not ok:
        raise ProbeError("экспорт пустой конфигурации: %s" % first_error(output))

    base_config = (work / "base" / "Configuration.xml").read_text(encoding="utf-8-sig")
    header = header_of(base_config)
    version = xml_version(base_config)

    refused = None
    attempts = []
    accepted = None
    for index, form in enumerate(BARE_FORMS):
        tree = work / ("tree-%d" % index)
        shutil.copytree(work / "base", tree)
        (tree / collection).mkdir(exist_ok=True)
        candidate = bare_object(kind, header, name,
                                det_uuid(kind, name, "probe"),
                                with_synonym=form["synonym"],
                                with_children=form["children"],
                                roles=roles(kind, collection))
        (tree / collection / ("%s.xml" % name)).write_text(candidate, encoding="utf-8")
        configuration = insert_declaration(base_config, kind, name)
        (tree / "Configuration.xml").write_text("\ufeff" + configuration, encoding="utf-8")

        database = work / ("ib-%d" % index)
        ok, output = run(ibcmd, work, "infobase", "create",
                         "--db-path=%s" % database, "--create-database",
                         "--locale=ru_RU", "--import=%s" % tree,
                         "--apply", "--force")
        if ok:
            accepted = (form, database)
            break
        refused = first_error(output)
        attempts.append({"form": form["label"], "error": refused})

    if accepted is None:
        # Причина, по которой вид не грузится, — не артефакт формы.
        real = next((item["error"] for item in attempts
                     if not FORM_ARTIFACT.search(item["error"])), refused)
        return {
            "schema_version": 1,
            "kind": kind,
            "collection": collection,
            "authoritative": True,
            "source": _source(ibcmd, version),
            "minimal_form": None,
            "requires": [],
            "properties": [],
            "children": [],
            "refused": real,
            "attempts": attempts,
        }

    form, database_used = accepted
    ok, output = run(ibcmd, work, "infobase", "config", "export",
                     "--db-path=%s" % database_used, work / "export")
    if not ok:
        raise ProbeError("экспорт результата: %s" % first_error(output))

    exported = work / "export" / collection / ("%s.xml" % name)
    if not exported.is_file():
        return {
            "schema_version": 1,
            "kind": kind,
            "collection": collection,
            "authoritative": True,
            "source": _source(ibcmd, version),
            "minimal_form": form["label"],
            "requires": [],
            "properties": [],
            "children": [],
            "refused": "платформа приняла объект, но не выгрузила его",
        }

    parsed = parse_export(exported)
    document = {
        "schema_version": 1,
        "kind": kind,
        "collection": collection,
        "authoritative": True,
        "source": _source(ibcmd, version),
        "minimal_form": form["label"],
        "requires": [],
        "properties": parsed["properties"],
        "children": parsed["children"],
        "refused": None,
    }
    if not keep:
        shutil.rmtree(work, ignore_errors=True)
    return document


def _source(ibcmd: Path, version: str) -> dict:
    binary = Path(ibcmd)
    folder = binary.parent
    platform_version = folder.parent.name if folder.name.lower() == "bin" else folder.name
    return {
        "platform_version": platform_version,
        "xml_version": version,
        "ibcmd_sha256": sha256(binary),
        "observed_at": datetime.date.today().isoformat(),
        "method": "import(bare) -> export",
    }


def write_defaults(document: dict) -> Path:
    target = paths.KINDS / ("%s.json" % document["kind"])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    return target


def probe_configuration(ibcmd: Path, work: Path) -> dict:
    """Умолчания корня: их даёт пустая ИБ, экспортированная платформой."""
    work = Path(work).resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    ok, output = platform.run(ibcmd, work, "infobase", "create",
                              "--db-path=%s" % (work / "empty"),
                              "--create-database", "--locale=ru_RU")
    if not ok:
        raise ProbeError("пустая ИБ: %s" % first_error(output))
    ok, output = platform.run(ibcmd, work, "infobase", "config", "export",
                              "--db-path=%s" % (work / "empty"), work / "base")
    if not ok:
        raise ProbeError("экспорт пустой конфигурации: %s" % first_error(output))
    configuration = work / "base" / "Configuration.xml"
    text = configuration.read_text(encoding="utf-8-sig")
    parsed = parse_export(configuration)
    contained, functionalities = _configuration_extras(configuration)
    return {
        "schema_version": 1,
        "kind": "Configuration",
        "collection": None,
        "authoritative": True,
        "source": _source(ibcmd, xml_version(text)),
        "minimal_form": "empty infobase",
        "requires": [],
        "properties": parsed["properties"],
        "children": parsed["children"],
        "containedObjects": contained,
        "mobileFunctionalities": functionalities,
        "refused": None,
    }


XR = "{http://v8.1c.ru/8.3/xcf/readable}"
APP = "{http://v8.1c.ru/8.2/managed-application/core}"


def _configuration_extras(path: Path) -> tuple[list[dict], list[dict]]:
    """ContainedObject (ClassId) и мобильные функции — из выгрузки корня."""
    import xml.etree.ElementTree as ET

    root = ET.parse(path).getroot()
    obj = next(iter(root))
    internal = obj.find(MD + "InternalInfo")
    contained = [
        {"classId": item.find(XR + "ClassId").text}
        for item in (internal.findall(XR + "ContainedObject")
                     if internal is not None else [])
    ]
    properties = obj.find(MD + "Properties")
    block = (properties.find(MD + "UsedMobileApplicationFunctionalities")
             if properties is not None else None)
    functionalities = [
        {"name": item.find(APP + "functionality").text,
         "use": item.find(APP + "use").text}
        for item in (block.findall(APP + "functionality")
                     if block is not None else [])
    ]
    return contained, functionalities
