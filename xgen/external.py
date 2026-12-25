"""Сборка и проверка внешних обработок (EPF) и отчётов (ERF).

Состав свойств, `ClassId` и расширение бинарного файла берутся из данных
(`data/templates/External*/`, `data/defaults/kinds/External*.json`), а
объявление корневого XML и детей переиспользует `generate`, `children`,
`defaults`, `bodies` и `values`.
"""

from __future__ import annotations

import difflib
from pathlib import Path

from . import children as child_data
from . import defaults, generate, paths, textio, values, versioning
from .bodies import files as body_files
from .bodies import forms as form_bodies
from .errors import GenerateError

DCS_TEMPLATE_NAME = "ОсновнаяСхемаКомпоновкиДанных"
SHEET_TEMPLATE_NAME = "Макет1"
DEFAULT_FORM_NAME = "Форма"
DEFAULT_ATTRIBUTE = "Реквизит1"
DEFAULT_TABULAR_SECTION = "ТабличнаяЧасть1"
DEFAULT_TABULAR_ATTRIBUTE = "Колонка1"


def external_kinds() -> list[str]:
    """Виды, помеченные в дескрипторе как внешние (`external: true`)."""
    return sorted(kind for kind, info in generate.descriptors().items()
                  if info.get("external"))


def resolve_kinds(kind: str | None) -> list[str]:
    """`None`/`all` -> все внешние виды; иначе один проверенный вид."""
    available = external_kinds()
    if not kind or str(kind).strip().lower() == "all":
        return available
    selected = str(kind).strip()
    if selected not in available:
        raise GenerateError("не внешний вид: %s (ожидается %s)"
                            % (selected, ", ".join(available)))
    return [selected]


def extension_of(kind: str) -> str:
    """Расширение бинарного файла из дескриптора (`.epf` / `.erf`)."""
    ext = generate.descriptor(kind).get("extension")
    if not ext:
        raise GenerateError("в дескрипторе %s не задано extension" % kind)
    return str(ext)


def _default_template(kind: str, template_name: str | None) \
        -> tuple[str, str, str]:
    """(имя, TemplateType, содержимое Ext/Template.xml)."""
    props = {prop.name for prop in versioning.current_model().properties(kind)} \
        if versioning.current_model() is not None else set()
    is_report = "MainDataCompositionSchema" in props or kind == "ExternalReport"
    if is_report:
        name = template_name or DCS_TEMPLATE_NAME
        body = (paths.BODIES / "dcs_template.xml").read_text(
            encoding="utf-8-sig")
        return name, "DataCompositionSchema", body
    name = template_name or SHEET_TEMPLATE_NAME
    body = (paths.BODIES / "sheets" / "Template_Spreadsheet.xml").read_text(
        encoding="utf-8-sig")
    return name, "SpreadsheetDocument", body


def _make_children(kind: str, name: str, attributes, tabular_sections,
                   form_name: str | None, tpl_name: str | None,
                   tpl_type: str | None) -> dict:
    attrs = [child_data.child_data("Attribute", item, kind, name)
             for item in attributes]
    sections = []
    for section in tabular_sections:
        sec_name, col_names = ((section, (DEFAULT_TABULAR_ATTRIBUTE,))
                               if isinstance(section, str)
                               else (section["name"],
                                     section.get("attributes") or ()))
        sec = child_data.child_data("TabularSection", sec_name, kind, name)
        sec["standardAttributes"] = [
            defaults.standard_attribute({"name": "LineNumber"})]
        sec["attributes"] = [
            child_data.child_data("Attribute", col, sec_name, name)
            for col in col_names]
        sections.append(sec)
    result = {"attributes": attrs, "tabularSections": sections}
    if form_name:
        result["forms"] = [child_data.child_data("Form", form_name, kind, name)]
    if tpl_name:
        tpl = child_data.child_data("Template", tpl_name, kind, name)
        tpl["templateType"] = tpl_type or "SpreadsheetDocument"
        result["templates"] = [tpl]
    return result


def build(kind: str, name: str | None, dst, *, model=None,
          version: str | None = None, xml_version: str = "2.20",
          attributes=None, tabular_sections=None,
          form_name: str | None = DEFAULT_FORM_NAME,
          template_name: str | None = None,
          with_module: bool = True, with_help: bool = True,
          minimal: bool = False) -> list[Path]:
    """Собрать дерево выгрузки внешней обработки или внешнего отчёта."""
    from .model import platform, xdto

    resolve_kinds(kind)
    name = name or kind
    if model is None:
        model = xdto.XDToModel.from_platform_bin(platform.find(version))
    root = Path(dst)
    obj_dir = root / name
    with versioning.use(xml_version), versioning.use_model(model):
        if minimal:
            attrs, sections, form_name = (), (), None
            tpl_name, tpl_type, tpl_body = None, None, None
            with_module, with_help = False, False
        else:
            attrs = ((DEFAULT_ATTRIBUTE,) if attributes is None
                     else tuple(attributes))
            sections = ((DEFAULT_TABULAR_SECTION,) if tabular_sections is None
                        else tuple(tabular_sections))
            tpl_name, tpl_type, tpl_body = _default_template(
                kind, template_name)
        items = _make_children(kind, name, attrs, sections,
                               form_name, tpl_name, tpl_type)
        text = generate.render_object(
            kind, name, children=items, xml_version=xml_version, model=model)
        overrides = []
        if form_name:
            overrides.append({
                "property": "DefaultForm",
                "value": values.text("%s.%s.Form.%s" % (kind, name, form_name)),
            })
        if tpl_type == "DataCompositionSchema" and tpl_name:
            overrides.append({
                "property": "MainDataCompositionSchema",
                "value": values.text(
                    "%s.%s.Template.%s" % (kind, name, tpl_name)),
            })
        if overrides:
            text = values.apply_overrides(text, overrides)
        written = [textio.write_xml(root / ("%s.xml" % name), text)]
        if with_module:
            written.append(textio.write_body(
                obj_dir / "Ext" / "ObjectModule.bsl",
                body_files.module("ObjectModule", kind, name)))
        if with_help:
            for rel, content in body_files.help_files("ru").items():
                written.append(textio.write_body(obj_dir / rel, content))
        if form_name:
            form_meta = generate.render_child(
                kind, "Form", items["forms"][0], xml_version, model=model)
            written.append(textio.write_xml(
                obj_dir / "Forms" / ("%s.xml" % form_name), form_meta))
            written.append(textio.write_xml(
                obj_dir / "Forms" / form_name / "Ext" / "Form.xml",
                form_bodies.base(kind, name, "empty")))
            written.append(textio.write_body(
                obj_dir / "Forms" / form_name / "Ext" / "Form" / "Module.bsl",
                form_bodies.module_text(form_name)))
        if tpl_name and tpl_body is not None:
            tpl_meta = generate.render_child(
                kind, "Template", items["templates"][0], xml_version,
                model=model)
            written.append(textio.write_xml(
                obj_dir / "Templates" / ("%s.xml" % tpl_name), tpl_meta))
            written.append(textio.write_xml(
                obj_dir / "Templates" / tpl_name / "Ext" / "Template.xml",
                tpl_body))
    return written


def build_all(dst, *, model=None, version: str | None = None,
              xml_version: str = "2.20", **options) -> dict[str, list[Path]]:
    """Собрать все внешние виды в `<dst>/<Collection>/`."""
    from .model import platform, xdto

    if model is None:
        model = xdto.XDToModel.from_platform_bin(platform.find(version))
    result = {}
    for kind in external_kinds():
        target = Path(dst) / generate.collection_of(kind)
        result[kind] = build(kind, kind, target, model=model,
                             xml_version=xml_version, **options)
    return result


def verify(designer_exe, kind: str, name: str, source_dir, work_dir,
           *, ib=None, timeout: int = 120) -> dict:
    """Round-trip: XML -> EPF/ERF -> XML и побайтовая сверка всех файлов."""
    from .platform import designer

    source = Path(source_dir).resolve()
    work = Path(work_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    infobase = Path(ib).resolve() if ib else (work / "ib")
    if not (infobase / "1Cv8.1CD").is_file():
        designer.create_infobase(designer_exe, work, infobase, timeout=timeout)
    ext = extension_of(kind)
    bin_file = work / ("%s%s" % (name, ext))
    dump_dir = work / "dump"
    designer.load_external(designer_exe, work, infobase,
                           source / ("%s.xml" % name), bin_file,
                           timeout=timeout)
    designer.dump_external(designer_exe, work, infobase,
                           bin_file, dump_dir / ("%s.xml" % name),
                           timeout=timeout)
    in_files = {p.relative_to(source).as_posix(): p.read_bytes()
                for p in source.rglob("*") if p.is_file()}
    out_files = {p.relative_to(dump_dir).as_posix(): p.read_bytes()
                 for p in dump_dir.rglob("*") if p.is_file()}
    exact = []
    diffs = {}
    for rel in sorted(set(in_files) & set(out_files)):
        if in_files[rel] == out_files[rel]:
            exact.append(rel)
        else:
            left = in_files[rel].decode("utf-8-sig", errors="replace")
            right = out_files[rel].decode("utf-8-sig", errors="replace")
            diffs[rel] = list(difflib.unified_diff(
                left.splitlines(keepends=True),
                right.splitlines(keepends=True),
                fromfile="in/" + rel, tofile="dump/" + rel))[:40]
    missing = sorted(set(in_files) - set(out_files))
    extra = sorted(set(out_files) - set(in_files))
    return {
        "kind": kind,
        "name": name,
        "bin_file": str(bin_file),
        "dump_dir": str(dump_dir),
        "exact": len(exact),
        "total": len(in_files),
        "dump_total": len(out_files),
        "missing": missing,
        "extra": extra,
        "diffs": diffs,
        "ok": not missing and not extra and not diffs,
    }
