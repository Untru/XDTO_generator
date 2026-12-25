"""Данные дочерних объектов: значения, которые ждут шаблоны детей.

Шаблоны детей (`DocumentAttribute_template.xml`, `Form_template.xml`, …)
содержат подстановки; здесь — их значения по умолчанию. Свойства ребёнка
варьируются отдельно (`cases/children.py`), здесь только каркас.
"""

from __future__ import annotations

from . import values
from .render import det_uuid

STRING_TYPE = values.fragment("string_type")
NIL_FILL_VALUE = '<FillValue xsi:nil="true"/>'

# Коллекция в шаблоне родителя -> тег ребёнка.
LISTS = {
    "Attribute": "attributes",
    "TabularSection": "tabularSections",
    "Form": "forms",
    "Template": "templates",
    "Command": "commands",
    "EnumValue": "enumValues",
    "Column": "columns",
    "Dimension": "dimensions",
    "Resource": "resources",
    "Field": "fields",
    "AddressingAttribute": "addressingAttributes",
    "AccountingFlag": "accountingFlags",
    "ExtDimensionAccountingFlag": "extDimensionAccountingFlags",
    "IntegrationServiceChannel": "integrationServiceChannels",
}

# Дети, которые пишутся в родителя декларацией и отдельным файлом.
EXTERNAL = {"Form": "Forms", "Template": "Templates"}

INLINE = {"Attribute", "TabularSection", "Command", "EnumValue", "Column",
          "Dimension", "Resource", "Field", "AddressingAttribute",
          "AccountingFlag", "ExtDimensionAccountingFlag",
          "IntegrationServiceChannel"}


def child_lists() -> dict:
    return dict(LISTS)


def tabular_section_types(parent_kind: str, parent_name: str,
                          name: str) -> list[dict]:
    from . import generate

    info = generate.descriptors().get(parent_kind) or {}
    prefixes = info.get("tabularSectionPrefixes")
    if prefixes and len(prefixes) == 2:
        prefix, row = prefixes
    else:
        prefix = parent_kind + "TabularSection"
        row = parent_kind + "TabularSectionRow"
    return [
        {"name": "%s.%s.%s" % (prefix, parent_name, name),
         "category": "TabularSection",
         "typeId": det_uuid(prefix, "%s.%s" % (parent_name, name)),
         "valueId": det_uuid(prefix + ".Value", "%s.%s" % (parent_name, name))},
        {"name": "%s.%s.%s" % (row, parent_name, name),
         "category": "TabularSectionRow",
         "typeId": det_uuid(row, "%s.%s" % (parent_name, name)),
         "valueId": det_uuid(row + ".Value", "%s.%s" % (parent_name, name))},
    ]


def child_data(child_kind: str, name: str, parent_kind: str,
               parent_name: str) -> dict:
    """Каркас ребёнка: то, что шаблон ждёт подстановками."""
    data = {
        "uuid": det_uuid("%s.%s" % (parent_kind, child_kind),
                         "%s.%s" % (parent_name, name), "child"),
        "name": name,
        "synonym": [{"lang": "ru", "content": name}],
        "comment": "",
    }
    if child_kind in ("Attribute", "Dimension", "Resource", "Field",
                      "AddressingAttribute"):
        data.update({"type": STRING_TYPE, "fillValue": NIL_FILL_VALUE,
                     "choiceParameterLinks": []})
        if parent_kind == "Cube" and child_kind == "Dimension":
            from . import versioning

            data["showFillFields"] = versioning.at_least(
                versioning.current(), "2.17")
    elif child_kind == "TabularSection":
        data.update({
            "generatedTypes": tabular_section_types(parent_kind, parent_name, name),
            "attributes": [],
            "standardAttributes": [],
        })
    elif child_kind == "Form":
        from . import defaults
        from .cases import variants as _variants

        rules = _variants.load_rules()
        form_props = defaults.kind_properties("Form")
        data.update({
            "usePurposes": ["PlatformApplication",
                            "MobilePlatformApplication"],
            "formType": "Managed",
            "useInInterfaceCompatibilityMode":
                form_props.get("useInInterfaceCompatibilityMode", ""),
            "usingInInterfaceCompatibilityMode":
                form_props.get("usingInInterfaceCompatibilityMode", ""),
            # Виды из `formExtendedPresentationKinds` пишут пустой
            # `<ExtendedPresentation/>`; остальные — нет.
            "extendedPresentation": parent_kind in (
                rules.get("formExtendedPresentationKinds") or []),
        })
    elif child_kind in ("AccountingFlag", "ExtDimensionAccountingFlag"):
        data.update({"type": "<v8:Type>xs:boolean</v8:Type>",
                     "fillValue": NIL_FILL_VALUE})
    elif child_kind == "Template":
        data.update({"templateType": "SpreadsheetDocument"})
    elif child_kind == "EnumValue":
        from . import defaults

        data["color"] = defaults.kind_properties("EnumValue").get(
            "color", "")
    elif child_kind == "IntegrationServiceChannel":
        # Имя типа менеджера канала — `<Владелец>.<Канал>`, без вида:
        # `IntegrationServiceChannelManager.<parent>.<channel>`.
        owner = parent_name
        data.update({
            "owner": owner,
            "typeId": det_uuid("IntegrationServiceChannelManager",
                               "%s.%s" % (owner, name)),
            "valueId": det_uuid("IntegrationServiceChannelManager.Value",
                                "%s.%s" % (owner, name)),
            "externalName": "",
            "messageDirection": "Send",
            "receiveMessageProcessing": "",
            "transactioned": "false",
        })
    elif child_kind == "Column":
        # Без References платформа отвергает графу журнала документов.
        data.update({"references": [
            "Document.Документ_UpdateDBCfg.Attribute.Реквизит_UpdateDBCfg"]})
    elif child_kind == "Command":
        # Без группы команда не загружается: платформа требует группу по
        # умолчанию (в данных матрицы — `CommandGroup.*_UpdateDBCfg`).
        data.update({"group": "CommandGroup.ГруппаКоманд_UpdateDBCfg",
                     "commandParameterType": ""})
    return data


def children_map(child_kind: str, data: dict) -> dict:
    return {LISTS[child_kind]: [data]}
