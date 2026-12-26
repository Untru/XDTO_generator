"""Домены значений свойств и запись значения в XML.

Архитектура: **реестр вместо ветвлений**. Тип XDTO — ключ, провайдер —
функция `(model, prop, ctx) -> list[value]`. Новое свойство платформы
подхватывается без правки `domains()`: достаточно записи в реестре.

XML-фрагменты — в `data/fragments.json` (данные, не код).

Значение — словарь `{"attrs": {...}, "inner": "..."}`; `inner` вставляется
как есть, `attrs` — атрибуты элемента.
"""

from __future__ import annotations

import json
import re
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from xml.sax.saxutils import escape

from . import defaults, paths, versioning


# Типизированные значения: в XDTO у них нет типа, распознаём по имени.
TYPED_VALUES = frozenset({"MinValue", "MaxValue", "FillValue"})

NUMERIC = frozenset({"decimal", "int", "long", "short", "byte", "integer",
                     "nonNegativeInteger", "positiveInteger"})

# Краевые числа (`значение-1`, часто `-1`) — служебные признаки, которые
# платформа нормализует (например, `PeriodAdjustmentLength: -1 → 0`).
# По умолчанию их не генерируем; включаются флагом `--edge-values`.
_EDGE_NUMERIC: ContextVar[bool] = ContextVar("xgen_edge_numeric", default=False)
_ALL_VALUES: ContextVar[bool] = ContextVar("xgen_all_values", default=False)


def all_values() -> bool:
    """Снят ли лимит значений на свойство (`--all-values`)."""
    return _ALL_VALUES.get()


@contextmanager
def use_all_values(enabled: bool):
    """Снять лимиты количества значений на время планирования кейсов."""
    token = _ALL_VALUES.set(bool(enabled))
    try:
        yield
    finally:
        _ALL_VALUES.reset(token)


@contextmanager
def use_edge_numbers(enabled: bool):
    """Разрешить краевые числовые значения на время планирования кейсов."""
    token = _EDGE_NUMERIC.set(bool(enabled))
    try:
        yield
    finally:
        _EDGE_NUMERIC.reset(token)


@lru_cache(maxsize=None)
def fragments() -> dict[str, str]:
    path = paths.DATA / "fragments.json"
    return json.loads(path.read_text(encoding="utf-8"))["fragments"]


def fragment(template: str, **values) -> str:
    return fragments()[template].format(**values)


def text(value) -> dict:
    return {"attrs": {}, "inner": escape(str(value))}


def local(value, lang: str | None = None) -> dict:
    # Многострочно, как у платформы: `element` выровняет блок по месту вставки.
    if lang is None:
        from . import languages

        return {"attrs": {}, "inner": languages.items_xml(value)}
    return {"attrs": {}, "inner": (
        "<v8:item>\n\t<v8:lang>%s</v8:lang>\n\t<v8:content>%s</v8:content>\n"
        "</v8:item>" % (lang, escape(str(value))))}


def item(value) -> dict:
    return {"attrs": {}, "inner":
            '<xr:Item xsi:type="xr:MDObjectRef">%s</xr:Item>' % escape(str(value))}


def field(value) -> dict:
    return {"attrs": {}, "inner": "<xr:Field>%s</xr:Field>" % escape(str(value))}


def nil() -> dict:
    return {"attrs": {"xsi:nil": "true"}, "inner": ""}


_CONTENT = re.compile(r"<v8:content>(.*?)</v8:content>", re.S)
_ITEM = re.compile(r"<xr:Item[^>]*>(.*?)</xr:Item>", re.S)
_FIELD = re.compile(r"<xr:Field>(.*?)</xr:Field>", re.S)


def describe(value):
    """Только значение для маркера, без XML-обёртки.

    Список из нескольких элементов описывается всеми значениями через `|`:
    иначе `[A, B]` и `[A]` дали бы один маркер и одинаковое имя варианта.
    """
    if isinstance(value, str):
        return value
    inner = value.get("inner", "")
    if not inner:
        return "empty"
    for pattern in (_ITEM, _FIELD):
        found = pattern.findall(inner)
        if found:
            return "|".join(found)
    match = _CONTENT.search(inner)
    if match:
        return match.group(1)
    if "<" not in inner:
        return inner
    return inner


class Context:
    """Что доступно при подборе значений: объекты, пулы ссылок, поля."""

    def __init__(self, objects, kind, owner=None, field_names=None,
                 ref_targets=None, ref_pool=None, ref_fields=None,
                 form_name=None,
                 owns_forms=False, choice_parameter_name=None,
                 choice_data_path=None, defaults=None):
        self.objects = objects or []
        self.kind = kind
        self.owner = owner
        self.field_names = field_names or ["Number"]
        self.ref_targets = ref_targets or {}
        self.ref_pool = ref_pool or {}
        self.ref_fields = ref_fields or {}
        self.form_name = form_name
        self.owns_forms = owns_forms
        self.choice_parameter_name = choice_parameter_name
        self.choice_data_path = choice_data_path
        self.defaults = defaults or {}

    @property
    def refs(self):
        return ["%s.%s" % (obj["kind"], obj["name"]) for obj in self.objects]

    def refs_for(self, name, owns_forms=False):
        if name.endswith("Form"):
            if not owns_forms:
                return list(self.ref_pool.get("CommonForm", []))
            if not self.form_name:
                return []
            owner = self.owner or (self.objects[0]["name"] if self.objects else "")
            return ["%s.%s.Form.%s" % (self.kind, owner, self.form_name)]
        targets = self.ref_targets.get(name)
        if targets is None:
            return self.refs
        values = []
        for target in targets:
            if "." in target:
                # Явная ссылка (`Document.Имя`), не вид из пула.
                values.append(target)
            else:
                values.extend(self.ref_pool.get(target, []))
        suffix = self.ref_fields.get(name)
        if suffix:
            # Ссылка на поле, а не на объект: `Document.X.Attribute.Y`
            # (графы журнала документов ссылаются на реквизиты).
            suffixes = suffix if isinstance(suffix, list) else [suffix]
            values = ["%s.%s" % (value, item)
                      for value in values for item in suffixes]
        return values

    def has_targets(self, name):
        return name.endswith("Form") or name in self.ref_targets

    @property
    def fields(self):
        owner = self.owner or (self.objects[0]["name"] if self.objects else "")
        return ["%s.%s.StandardAttribute.%s" % (self.kind, owner, name)
                for name in self.field_names]


def camel(name: str) -> str:
    return name[:1].lower() + name[1:]


@lru_cache(maxsize=None)
def style_values() -> dict:
    return json.loads((paths.TEMPLATES / "style_values.json")
                      .read_text(encoding="utf-8"))


# ---------------------------------------------------------------- провайдеры
# Каждый — маленькая функция (model, prop, ctx) -> list[value].


def _boolean(model, prop, ctx):
    return [text("true"), text("false")]


def _color(model, prop, ctx):
    """XDTO `Color`: absolute RGB, `auto`, style reference and named colors.

    Объединение `Color` включает `AbsoluteColor`, `AutoColor` и `QName`:
    `style:FormBackColor` — ссылка на цвет элемента стиля, `web:`/`win:` —
    именованные палитры. `#@...` (CustomColor/SurrogatePalId) не берём:
    суррогат платформа переписывает в `pal:<имя>` и побайтовое сравнение
    ломается.
    """
    return [text("#000000"), text("#FFFFFF"), text("auto"),
            text("style:FormBackColor"), text("web:AliceBlue"),
            text("win:ButtonFace")]


def _number(model, prop, ctx):
    default = (getattr(ctx, "defaults", {}) or {}).get(camel(prop.name))
    base = int(default) if default is not None and str(default).lstrip("-").isdigit() else 0
    if _EDGE_NUMERIC.get():
        # Краевые значения: `значение-1` и `значение+1`.
        return [text(str(base - 1)), text(str(base + 1))]
    # Обычные значения: `значение` и `значение+1` — оба представимы
    # платформой (край `-1` у служебных длин она нормализует в `0`).
    return [text(str(base)), text(str(base + 1))]


def _date(model, prop, ctx):
    return [text("2026-01-01T00:00:00")]


def _string(model, prop, ctx):
    return [{"attrs": {}, "inner": ""}, text(prop.name)]


def _localized(model, prop, ctx):
    return [{"attrs": {}, "inner": ""}, local(prop.name)]


def _reference(model, prop, ctx):
    refs = [text(ref) for ref in ctx.refs_for(prop.name, ctx.owns_forms)]
    return ([{"attrs": {}, "inner": ""}] + refs
            if ctx.has_targets(prop.name) else refs)


def _list_value(refs) -> dict:
    """Несколько ссылок одним списком (`BasedOn`, `Owners`, `RegisterRecords`)."""
    return {"attrs": {}, "inner": "".join(item(ref)["inner"] for ref in refs)}


def _reference_list(model, prop, ctx):
    refs = ctx.refs_for(prop.name, ctx.owns_forms)
    if prop.name in ("RegisterRecords", "RegisterRecordsMap"):
        # Платформа хранит список регистров в порядке uuid, а не объявления
        # видов: иначе тот же состав уходит в выгрузку в другом порядке.
        from .render import det_uuid

        refs = sorted(refs, key=lambda ref: (
            det_uuid(*ref.split(".", 1)).lower(), ref))
    values = []
    # Для ссылок на поля пустое значение недопустимо: графа журнала без
    # содержимого отвергается платформой.
    if ctx.has_targets(prop.name) and not ctx.ref_fields.get(prop.name):
        values.append({"attrs": {}, "inner": ""})
    if len(refs) > 1:
        # Пусто, пара (первая+последняя), все — разные состояния списка.
        # При двух элементах пара и «все» совпадают — не дублируем.
        values.append(_list_value([refs[0], refs[-1]]))
        if len(refs) > 2:
            values.append(_list_value(refs))
    values += [item(ref) for ref in refs]
    return values


def _fields(model, prop, ctx):
    paths = list(ctx.fields)
    values = [{"attrs": {}, "inner": ""}]
    if len(paths) > 1:
        values.append({"attrs": {}, "inner": "".join(
            field(path)["inner"] for path in (paths[0], paths[-1]))})
        if len(paths) > 2:
            values.append({"attrs": {}, "inner": "".join(
                field(path)["inner"] for path in paths)})
    values += [field(path) for path in paths]
    return values


def _type_description(model, prop, ctx):
    values = [{"attrs": {}, "inner": fragment("string_type")},
              {"attrs": {}, "inner": fragment("number_type")},
              {"attrs": {}, "inner": fragment("type_boolean")},
              {"attrs": {}, "inner": fragment("type_date")}]
    catalogs = ctx.ref_pool.get("Catalog") or []
    documents = ctx.ref_pool.get("Document") or []
    if catalogs and documents:
        values.append({"attrs": {}, "inner": fragment(
            "composite_type",
            catalog=escape(catalogs[0].split(".", 1)[-1]),
            document=escape(documents[0].split(".", 1)[-1]))})
    # Платформа отвергает v8:TypeSet в DefinedType («Недопустимый тип»).
    if ctx.kind != "DefinedType":
        if documents:
            values.append({"attrs": {}, "inner": fragment(
                "composite_type_typeset_catalog",
                document=escape(documents[0].split(".", 1)[-1]))})
        values.append({"attrs": {}, "inner": fragment(
            "composite_type_typeset_any")})
    if catalogs:
        name = catalogs[0].split(".", 1)[-1]
        values.append({"attrs": {}, "inner":
                       fragment("catalog_ref", name=escape(name))})
        extra = ("CatalogObject",)
        # Платформа отвергает Selection/List в определяемом типе
        # («Недопустимый тип»), хотя объявляет их в InternalInfo каталога.
        if ctx.kind != "DefinedType":
            extra += ("CatalogSelection", "CatalogList")
        for suffix in extra:
            values.append({"attrs": {}, "inner":
                           "<v8:Type>cfg:%s.%s</v8:Type>"
                           % (suffix, escape(name))})
    # Определяемые типы адресуют менеджеры: `ConstantManager` там тоже
    # отвергнут, `WSReferenceManager` принимается (G3-023).
    for kind, suffix in (("Constant", "ConstantManager"),
                         ("WSReference", "WSReferenceManager")):
        if kind == "Constant" and ctx.kind == "DefinedType":
            continue
        pool = ctx.ref_pool.get(kind) or []
        if pool:
            values.append({"attrs": {}, "inner":
                           "<v8:Type>cfg:%s.%s</v8:Type>"
                           % (suffix, escape(pool[0].split(".", 1)[-1]))})
    if documents:
        name = documents[0].split(".", 1)[-1]
        values.append({"attrs": {}, "inner":
                       fragment("document_ref", name=escape(name))})
    if catalogs and documents:
        values.append({"attrs": {}, "inner": "\n".join([
            fragment("catalog_ref", name=escape(catalogs[0].split(".", 1)[-1])),
            fragment("document_ref", name=escape(documents[0].split(".", 1)[-1]))])})
    return values


@lru_cache(maxsize=None)
def _pictures_document() -> dict:
    path = paths.DATA / "pictures.json"
    if not path.is_file():
        return {"pictures": ["StdPicture.Information"], "since": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def picture_names(xml_version: str | None = None) -> tuple[str, ...]:
    """Имена StdPicture, известные формату выгрузки.

    Часть имён появилась позже (например, `Information` и
    `InputFieldSelect` — с 2.10); старые платформы заменяют неизвестную
    ссылку на `0`, поэтому их нельзя предлагать для таких форматов.
    """
    document = _pictures_document()
    since = document.get("since") or {}
    version = xml_version or versioning.current()
    return tuple(
        name for name in document["pictures"]
        if versioning.at_least(version, since.get(name, "2.0"))
    )


def _picture(model, prop, ctx):
    references = list(ctx.ref_pool.get("CommonPicture", []))
    values = [{"attrs": {}, "inner": fragment("picture_ref", ref=escape(ref))}
              for ref in references]
    values += [{"attrs": {}, "inner": fragment("picture_ref", ref=name)}
               for name in picture_names()]
    if values:
        # Прозрачная и непрозрачная отрисовка — разные значения свойства.
        first = values[0]["inner"]
        ref = re.search(r"<xr:Ref>(.*?)</xr:Ref>", first)
        if ref:
            values.append({"attrs": {}, "inner":
                           fragment("picture_ref_opaque", ref=ref.group(1))})
    return [{"attrs": {}, "inner": ""}] + values


def _value_list(model, prop, ctx):
    def body(uris):
        return "".join(fragment("value_list_item", value=escape(uri)) for uri in uris)
    return [{"attrs": {}, "inner": body(["http://v8.1c.ru/8.1/data/core"])},
            {"attrs": {}, "inner": body(["http://v8.1c.ru/8.1/data/core",
                                         "http://v8.1c.ru/8.1/data/ui"])}]


def _headers(model, prop, ctx):
    """`WebSocketClient.Headers` — ValueList из KeyAndValue."""
    def item(number: int) -> str:
        return fragment("web_socket_header",
                        key=escape("Заголовок %d" % number),
                        value=escape("Значение %d" % number))
    attrs = {"xsi:type": "xr:ValueList"}
    return [{"attrs": attrs, "inner": ""},
            {"attrs": attrs, "inner": item(1)},
            {"attrs": attrs, "inner": item(1) + item(2)}]


def _fixed_array(model, prop, ctx):
    def body(values):
        return "".join(fragment("purpose", value=escape(value)) for value in values)
    return [{"attrs": {}, "inner": body(["PlatformApplication"])},
            {"attrs": {}, "inner": body(["PlatformApplication",
                                         "MobilePlatformApplication"])}]


def _command_categories(model, prop, ctx):
    return [text(ref) for ref in ctx.ref_pool.get("CommandGroup", [])]


def _filter_characteristic_fields(xml: str, model, type_name: str,
                                  wrapper: str) -> str:
    """Оставить в узле типа только свойства, известные XDTO-модели версии."""
    if model is None:
        return xml
    getter = getattr(model, "type_properties", None)
    if getter is not None:
        props = getter(type_name)
    else:
        props = model.properties(type_name)
    allowed = {item.name for item in props}
    if not allowed or "<%s" % wrapper not in xml:
        return xml
    pattern = re.compile(
        r"(<%s\b[^>]*>)(.*?)(</%s>)" % (re.escape(wrapper),
                                         re.escape(wrapper)), re.S)
    match = pattern.search(xml)
    if match is None:
        return xml

    def keep_field(field):
        name = field.group(1)
        return field.group(0) if name in allowed else ""

    body = re.sub(r"<xr:([A-Za-z0-9_]+)\b[^>]*?(?:/>|>.*?</xr:\1>)",
                  keep_field, match.group(2), flags=re.S)
    return xml[:match.start()] + match.group(1) + body + match.group(3) \
        + xml[match.end():]


def _characteristics(model, prop, ctx):
    # XDTO 2.3 и 2.4 одинаковы, но 2.3 нормализует характеристику из одних
    # умолчаний (`-1`) в пустой список; 2.4 сохраняет её как есть.
    if not versioning.at_least(versioning.current(), "2.4"):
        return [{"attrs": {}, "inner": ""}]
    inner = fragment("characteristic")
    inner = _filter_characteristic_fields(
        inner, model, "CharacteristicTypes", "xr:CharacteristicTypes")
    inner = _filter_characteristic_fields(
        inner, model, "CharacteristicValues", "xr:CharacteristicValues")
    return [{"attrs": {}, "inner": ""},
            {"attrs": {}, "inner": inner}]


def _common_attribute(model, prop, ctx):
    refs = ctx.refs_for(prop.name, ctx.owns_forms)
    if not refs:
        return []
    # Порядок `Item` платформа задаёт по uuid объекта (как `RegisterRecords`).
    from .render import det_uuid

    refs = sorted(refs, key=lambda ref: (det_uuid(*ref.split(".", 1)), ref))
    return [{"attrs": {}, "inner": ""},
            {"attrs": {}, "inner": "".join(
                fragment("common_attribute_item", ref=escape(ref)) for ref in refs)}]


def _func_option(model, prop, ctx):
    refs = ctx.refs_for(prop.name, ctx.owns_forms)
    if not refs:
        return []
    return [{"attrs": {}, "inner": ""},
            {"attrs": {}, "inner": "".join(
                fragment("func_option_object", ref=escape(ref)) for ref in refs)}]


# Имя родителя известно только на рендере: в спецификации варианта его ещё
# нет, поэтому путь поля содержит подстановку.
OWNER_TOKEN = "@OWNER@"


def _own_path(ctx, parent) -> str | None:
    """Путь к самому проверяемому ребёнку: он точно есть у родителя."""
    if "." in parent["kind"] or parent["kind"] in (
            "Attribute", "Table", "Cube", "DimensionTable", "Field"):
        return None
    name = ctx.owner or ""
    if parent.get("path"):
        return "%s.%s.%s" % (parent["kind"], OWNER_TOKEN, parent["path"])
    if ctx.kind in ("Attribute", "Resource", "Dimension") and name:
        return "%s.%s.%s.%s" % (parent["kind"], OWNER_TOKEN, ctx.kind, name)
    return None


def _choice_parameter_links(model, prop, ctx):
    """Связи параметров выбора: параметр → поле объекта-владельца.

    Форма взята из платформенной выгрузки (`TEST123/Макеты/XML/Documents/
    Документ1.xml`), а не из XSD: реальный тег — `xr:Link`, а не `item`.
    Имена параметров и пути независимы (корпус: `Отбор.Владелец` может
    указывать на измерение), поэтому даём оба наблюдаемых варианта.
    """
    parent = ctx.objects[0] if ctx.objects else None
    if (not parent or "." in parent["kind"]
            or parent["kind"] in ("Attribute", "Table", "Cube",
                                  "DimensionTable", "Field")):
        return []
    base = "%s.%s" % (parent["kind"], OWNER_TOKEN)
    ref_field = _standard_attribute_field(
        parent["kind"], ("Ref", "Recorder", "Period", "Active",
                         "LineNumber", "RecordType"))
    if ref_field is None:
        return []
    mark_field = _standard_attribute_field(
        parent["kind"], ("DeletionMark", "Active", "LineNumber", "Period"))
    if mark_field is None or mark_field == ref_field:
        mark_field = next((name for name in ("Active", "LineNumber",
                                             "Period", "Recorder")
                           if name != ref_field), ref_field)
    ref = base + ".StandardAttribute." + ref_field
    mark = base + ".StandardAttribute." + mark_field
    one = {"attrs": {}, "inner": fragment(
        "choice_parameter_link", name="Отбор.Владелец", path=escape(ref),
        change="Clear")}
    two = {"attrs": {}, "inner": "\n".join([
        fragment("choice_parameter_link", name="Отбор.Владелец",
                 path=escape(ref), change="Clear"),
        fragment("choice_parameter_link", name="Отбор.ПометкаУдаления",
                 path=escape(mark), change="DontChange")])}
    result = [one, two]
    own = _own_path(ctx, parent)
    if own:
        result.append({"attrs": {}, "inner": fragment(
            "choice_parameter_link", name="ПользовательскийПараметр",
            path=escape(own), change="DontChange")})
    return result


def _standard_attribute_field(kind: str,
                              prefer: tuple[str, ...] = ("Ref",)) -> str | None:
    """Существующий стандартный реквизит вида для пути ссылки.

    Набор берётся с платформы (`generate.standard_attributes`): у регистров
    нет `Ref`/`DeletionMark`, но есть `Recorder`, `Period`, `Active` и т.д.
    Без такого фолбека кейс ссылается на несуществующий путь и отбрасывается.
    """
    from . import generate

    try:
        names = [item["name"] for item in generate.standard_attributes(kind)]
    except generate.GenerateError:
        names = []
    if not names:
        return None
    for name in prefer:
        if name in names:
            return name
    return names[0]


def _type_link(model, prop, ctx):
    """Связь по типу: поле-источник и номер вида субконто.

    `LinkItem` — номер вида субконто для реквизита типа «Ссылка на план
    счетов»; по умолчанию 0 (справка 8.3.27, `СвязьПоТипу.ЭлементСвязи`).
    Корпус показывает 0/1/2/3, поэтому перебираем все четыре.
    """
    parent = ctx.objects[0] if ctx.objects else None
    if (not parent or "." in parent["kind"]
            or parent["kind"] in ("Attribute", "Table", "Cube",
                                  "DimensionTable", "Field")):
        return []
    field = _standard_attribute_field(
        parent["kind"], ("Ref", "Recorder", "Period", "Active",
                         "LineNumber", "RecordType"))
    if field is None:
        return []
    ref = "%s.%s.StandardAttribute.%s" % (
        parent["kind"], OWNER_TOKEN, field)
    own = _own_path(ctx, parent)
    values = [{"attrs": {}, "inner": fragment(
        "type_link", path=escape(ref), item="0")}]
    for item in ("1", "2", "3"):
        values.append({"attrs": {}, "inner": fragment(
            "type_link", path=escape(own or ref), item=item)})
    return values


def _choice_parameters(model, prop, ctx):
    name = ctx.choice_parameter_name or "Отбор.Параметр"
    values = [{"attrs": {}, "inner": ""},
              {"attrs": {}, "inner": fragment("choice_parameter",
                                              name=escape(name))},
              {"attrs": {}, "inner": fragment(
                  "choice_parameter_string", name=escape(name),
                  value=escape("Значение"))}]
    enums = ctx.ref_pool.get("Enum") or []
    if enums:
        reference = enums[0] + ".EnumValue.Значение_UpdateDBCfg"
        values.append({"attrs": {}, "inner": fragment(
            "choice_parameter_enum", name=escape(name),
            ref=escape(reference))})
    return values


def _style_item_value(model, prop, ctx):
    data = style_values()
    values = []
    for name in ("#000000", "#FFFFFF", "auto"):
        values.append(("Color", {"attrs": {"xsi:type": "v8ui:Color"}, "inner": name}))
    for name in data["web"] + data["win"]:
        values.append(("Color", {"attrs": {"xsi:type": "v8ui:Color"}, "inner": name}))
    for name in data["fonts"]:
        if name == "Absolute":
            attrs = {"xsi:type": "v8ui:Font", "faceName": "Arial", "height": "10",
                     "bold": "false", "italic": "false", "underline": "false",
                     "strikeout": "false", "kind": "Absolute"}
            if versioning.at_least(versioning.current(), "2.1"):
                attrs["scale"] = "100"
            if versioning.at_least(versioning.current(), "2.21"):
                attrs["lineHeight"] = "0"
        elif name == "WindowsFont":
            attrs = {"xsi:type": "v8ui:Font", "ref": "sys:DefaultGUIFont",
                     "kind": "WindowsFont"}
        elif name == "StyleItem":
            attrs = {"xsi:type": "v8ui:Font", "ref": "style:TextFont",
                     "kind": "StyleItem"}
        else:
            attrs = {"xsi:type": "v8ui:Font", "kind": "AutoFont"}
        values.append(("Font", {"attrs": attrs, "inner": ""}))
    for name in data["borders"]:
        width = "0" if name == "WithoutBorder" else "1"
        values.append(("Border", {
            "attrs": {"xsi:type": "v8ui:Border", "width": width},
            "inner": ('<v8ui:style xsi:type="v8ui:ControlBorderType">'
                      "%s</v8ui:style>" % name)}))
    return values


# Реестр: тип XDTO -> провайдер.
DOMAINS = {
    "boolean": _boolean,
    "dateTime": _date,
    "string": _string,
    "anyType": _string,
    "LocalStringType": _localized,
    "Color": _color,
    "MDObjectRef": _reference,
    "MDListType": _reference_list,
    "FieldList": _fields,
    "TypeDescription": _type_description,
    "Picture": _picture,
    "ValueList": _value_list,
    "FixedArray": _fixed_array,
    "IncludeInCommandCategoriesType": _command_categories,
    "CharacteristicsDescriptions": _characteristics,
    "CommonAttributeContent": _common_attribute,
    "FuncOptionContentType": _func_option,
    "ChoiceParameters": _choice_parameters,
    "ChoiceParameterLinks": _choice_parameter_links,
    "TypeLink": _type_link,
    # Новые режимы хранения (8.3.26): `Use` — умолчание для режима хранилища,
    # поэтому платформа пишет только `DontUse` (проверено DESIGNER).
    "BinaryDataStorageLocationUse": lambda model, prop, ctx: [text("DontUse")],
    "BinaryDataStorageMode": lambda model, prop, ctx: [text("Use"),
                                                       text("DontUse")],
    "BinaryDataBlockStorageUseMode": lambda model, prop, ctx: [text("Use"),
                                                               text("DontUse")],
    "ShortCutType": lambda model, prop, ctx: [text("Ctrl+Q")],
    "AliasedStringType": lambda model, prop, ctx: [
        text("BeforeWrite"), text("OnWrite")],
    "MDMethodRef": lambda model, prop, ctx: [
        text("CommonModule.Модуль.Метод")],
    "QName": lambda model, prop, ctx: [text("xs:string")],
}
DOMAINS.update({name: _number for name in NUMERIC})

def _recalculation_owner(ctx) -> str:
    """Имя регистра расчёта для ссылок измерения перерасчёта."""
    for item in ctx.objects or []:
        if item.get("kind") == "CalculationRegister" and item.get("name"):
            return str(item["name"])
    refs = ctx.ref_pool.get("CalculationRegister") or []
    if refs and "." in str(refs[0]):
        return str(refs[0]).split(".", 1)[1]
    return "РегистрРасчета_UpdateDBCfg"


def _register_dimension_ref(model, prop, ctx):
    """`Recalculation.Dimension.RegisterDimension`: измерение регистра."""
    owner = _recalculation_owner(ctx)
    return [text("CalculationRegister.%s.Dimension.Dimension1" % owner)]


def _leading_register_data(model, prop, ctx):
    """`Recalculation.Dimension.LeadingRegisterData`: список ведущих данных."""
    owner = _recalculation_owner(ctx)
    refs = ["CalculationRegister.%s.%s" % (owner, suffix)
            for suffix in ("Dimension.Dimension1", "Resource.Resource1")]
    return [{"attrs": {}, "inner": ""},
            _list_value([refs[0]]),
            _list_value([refs[1]]),
            _list_value(refs)]


# Особые случаи по (вид, свойство): приоритетнее типа.
PROPERTY_DOMAINS = {
    ("StyleItem", "Value"): _style_item_value,
    ("Dimension", "RegisterDimension"): _register_dimension_ref,
    ("Dimension", "LeadingRegisterData"): _leading_register_data,
    ("*", "UnfilledParentValue"): lambda m, p, c: [nil(), text("A")],
    # Ссылка на измерение/ресурс регистра сведений, а не на сам объект.
    ("*", "ScheduleLink"): lambda m, p, c: [
        {"attrs": {}, "inner": ""},
        text("InformationRegister.РегистрСведений_UpdateDBCfg."
             "Dimension.Измерение_UpdateDBCfg")],
    # `Headers` в XDTO без типа, но платформа ждёт ValueList KeyAndValue.
    ("*", "Headers"): _headers,
    ("*", "XDTOReturningValueType"): lambda m, p, c: [
        text("xs:string"), text("xs:decimal")],
    ("*", "ScheduleValue"): lambda m, p, c: [
        {"attrs": {}, "inner": ""},
        text("CalculationRegister.%s.Resource.Resource1" % c.owner)],
    ("*", "ScheduleDate"): lambda m, p, c: [
        {"attrs": {}, "inner": ""},
        text("CalculationRegister.%s.Dimension.Dimension1" % c.owner)],
    ("*", "AddressingDimension"): lambda m, p, c: [
        {"attrs": {}, "inner": ""},
        text("InformationRegister.РегистрСведений_UpdateDBCfg."
             "Dimension.Измерение_UpdateDBCfg")],
    ("*", "BinaryDataStorageLocationUseField"): lambda m, p, c: (
        [{"attrs": {}, "inner": ""}, text(c.refs[0])] if c.refs else []),
    # Признак учёта — дочерний объект плана счетов, а не сам план.
    ("*", "AccountingFlag"): lambda m, p, c: [
        {"attrs": {}, "inner": ""},
        text("ChartOfAccounts.ПланСчетов_UpdateDBCfg."
             "AccountingFlag.ПризнакУчета1")],
    ("*", "ExtDimensionAccountingFlag"): lambda m, p, c: [
        {"attrs": {}, "inner": ""},
        text("ChartOfAccounts.ПланСчетов_UpdateDBCfg."
             "ExtDimensionAccountingFlag.ПризнакУчетаСубконто1")],
}


@lru_cache(maxsize=None)
def _root_enums_base() -> dict:
    path = paths.DATA / "root_enums.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("enums") or {}


@lru_cache(maxsize=None)
def _root_enums_overlay(xml_version: str) -> dict:
    path = paths.DATA / "root_enums" / (xml_version + ".json")
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("enums") or {}


def root_enums() -> dict:
    """Проверенные значения корня: база 2.20 + overlay версии."""
    result = {name: list(values)
              for name, values in _root_enums_base().items()}
    result.update(_root_enums_overlay(versioning.current()))
    from .model import versions

    profile = versions.by_xml(versioning.current()).get("platform") or ""
    limit = tuple(int(part) for part in profile.split(".") if part.isdigit())
    if limit:
        for name, values in result.items():
            result[name] = [
                value for value in values
                if not value.startswith("Version")
                or tuple(int(part) for part in
                         value[len("Version"):].split("_") if part.isdigit())
                <= limit]
    return result


def domains(model, prop, ctx):
    """Список значений свойства. Пусто — свойство не проверяем."""
    if ctx.kind == "Configuration":
        configured = root_enums().get(prop.name)
        if configured:
            return [text(value) for value in configured]
    if prop.name in TYPED_VALUES:
        # Платформа сохраняет тип значения атрибутом (`xsi:type`), а не
        # только текстом: без него обратная выгрузка отличается.
        if prop.name == "FillValue" and ctx.kind in (
                "AccountingFlag", "ExtDimensionAccountingFlag"):
            # У признака учёта тип значения — булев, а не строка.
            return [nil(),
                    {"attrs": {"xsi:type": "xs:boolean"}, "inner": "true"},
                    {"attrs": {"xsi:type": "xs:boolean"}, "inner": "false"}]
        values = [nil(), {"attrs": {"xsi:type": "xs:string"}, "inner": "A"}]
        if prop.name == "FillValue":
            # Реальная форма из корпусов: значение перечисления, а не строка.
            enums = ctx.ref_pool.get("Enum") or []
            if enums:
                reference = "%s.EnumValue.Значение_UpdateDBCfg" % enums[0]
                values.append({"attrs": {"xsi:type": "xr:DesignTimeRef"},
                               "inner": escape(reference)})
        return values
    enum = model.enum_values(prop.type_name)
    if enum:
        return [text(value) for value in enum]
    provider = (PROPERTY_DOMAINS.get((ctx.kind, prop.name))
                or PROPERTY_DOMAINS.get(("*", prop.name))
                or DOMAINS.get(prop.type_name))
    return provider(model, prop, ctx) if provider else []


def testable(model, kind, rules):
    """Свойства вида, которые имеет смысл перебирать."""
    excluded = set(rules.get("excludedProperties", []))
    excluded.update(rules.get("excludedByKind", {}).get(kind, []))
    for prop in model.properties(kind):
        if prop.name in excluded:
            continue
        if not defaults.property_available(kind, prop.name):
            continue
        if prop.type_name == "ExternalProperty" or prop.is_list:
            continue
        if prop.is_xml_attribute:
            continue
        yield prop


# Публичный API записи живёт в `xmlwrite`; здесь реэкспорт.
from .errors import ValuesError  # noqa: E402,F401
from .xmlwrite import (  # noqa: E402,F401
    apply_overrides, write_in_child, write_in_properties,
)
