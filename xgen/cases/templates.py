"""Кейсы общих макетов для всех основных значений `TemplateType`."""

from __future__ import annotations

from .. import generate, identity, xmlwrite
from ..bodies import templates as template_bodies


def cases(template_types=None, states=None) -> list[dict]:
    """Список кейсов `(TemplateType, state)`."""
    types = list(template_types or template_bodies.template_types())
    chosen_states = list(states or template_bodies.states())
    result: list[dict] = []
    for template_type in types:
        for state in chosen_states:
            result.append({
                "name": "Template_%s_%s" % (template_type, state),
                "template_type": template_type,
                "state": state,
            })
    return result


def spec(case: dict) -> dict:
    """Идентичность кейса: маркер -> uuid -> имя объекта."""
    marker = identity.marker(
        "CommonTemplate.%s" % case["template_type"],
        value=case["state"], role="template")
    return {
        "name": identity.object_name("CommonTemplate", marker),
        "uuid": identity.uuid_of(marker),
        "marker": marker,
        "case": case["name"],
    }


def render_metadata(case: dict, *, xml_version: str | None = None,
                    model=None) -> str:
    """XML метаданных `CommonTemplate` с нужным `TemplateType`."""
    info = spec(case)
    text = generate.render_object(
        "CommonTemplate", info["name"], uuid=info["uuid"],
        marker=info["marker"], xml_version=xml_version, model=model)
    return xmlwrite.apply_overrides(text, [{
        "property": "TemplateType",
        "value": {"attrs": {}, "inner": case["template_type"]},
    }])


def render_files(case: dict) -> dict[str, bytes]:
    """Байты файлов тела макета (`Ext/...`)."""
    info = spec(case)
    return template_bodies.template_files(
        case["template_type"], case["state"], name=info["name"])
