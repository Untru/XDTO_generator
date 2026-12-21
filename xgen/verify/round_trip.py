"""Два круга платформы: доказательство набора.

    import(tree) -> export(1) -> save .cf -> load .cf -> export(2)

Круги обязаны совпасть вне `ConfigDumpInfo.xml`. При отказе — изоляция:
каждый объект проверяется отдельно, отвергнутые записываются в манифест,
остальные продолжают набор (`1c-fixtures`: `platform_refused`).
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from ..errors import XgenError
from ..platform import ibcmd as platform
from ..proof import digest, manifest

ROUNDS = ("import -> export (1) -> config save -> load -> export (2); "
          "identical outside ConfigDumpInfo.xml")
MD_REF = re.compile(r'^\s*<xr:Item xsi:type="xr:MDObjectRef">(\w+)\.(\w+)</xr:Item>\s*$')


class RoundTripError(XgenError):
    """Круги платформы не совпали или прогон невозможен."""


def compare_trees(first: dict, second: dict) -> list[str]:
    keys = set(first) | set(second)
    return sorted(key for key in keys if first.get(key) != second.get(key))


def subset(tree: Path, collection: str, keep: set[str], target: Path) -> Path:
    """Копия дерева только с объектами `keep` из коллекции набора."""
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(tree, target)
    for path in sorted((target / collection).glob("*.xml")):
        if path.stem not in keep:
            path.unlink()
            shutil.rmtree(target / collection / path.stem, ignore_errors=True)
    any_object = next((target / collection).glob("*.xml"), None)
    if any_object is None:
        raise RoundTripError("в дереве нет объектов коллекции %s" % collection)
    tag = re.search(r"<MetaDataObject[^>]*>\s*<(\w+) uuid=",
                    any_object.read_text(encoding="utf-8-sig")).group(1)
    configuration = target / "Configuration.xml"
    text = configuration.read_text(encoding="utf-8-sig")
    pattern = re.compile(r"\t\t\t<%s>([^<]+)</%s>" % (tag, tag))
    # `splitlines()` обязателен: `split("\n")` оставляет `\r` (CRLF выгрузки),
    # из-за чего `fullmatch` не срабатывает и объявления не фильтруются.
    lines = [line for line in text.splitlines()
             if not (match := pattern.fullmatch(line)) or match.group(1) in keep]
    configuration.write_text("\ufeff" + "\n".join(lines), encoding="utf-8")
    prune_references(target)
    return target


KINDS = {"AccumulationRegister", "AccountingRegister", "CalculationRegister",
         "InformationRegister", "Document", "Catalog", "BusinessProcess",
         "Task", "ChartOfAccounts", "ChartOfCalculationTypes",
         "ChartOfCharacteristicTypes", "ExchangePlan", "Constant", "Sequence",
         "DocumentJournal", "CommonModule", "CommonForm", "CommonTemplate"}


def prune_references(tree: Path) -> None:
    """Убрать ссылки на объекты, которых в дереве нет."""
    configuration = (tree / "Configuration.xml").read_text(encoding="utf-8-sig")
    present = set(re.findall(r"\n\t\t\t<(\w+)>([^<]+)</\1>", configuration))
    for path in tree.rglob("*.xml"):
        if path.name == "Configuration.xml":
            continue
        text = path.read_text(encoding="utf-8-sig")
        lines = text.split("\n")
        kept = []
        for line in lines:
            match = MD_REF.match(line)
            if match and (match.group(1), match.group(2)) not in present \
                    and match.group(1) in KINDS:
                continue
            kept.append(line)
        if len(kept) != len(lines):
            path.write_text("\ufeff" + "\n".join(kept), encoding="utf-8")


def round_trip(ibcmd: Path, tree: Path, work: Path, *, set_name: str,
               collection: str | None, platform_version: str, xml_version: str,
               isolate: bool = False, keep_cf: Path | None = None,
               designer_exe: Path | None = None) -> dict:
    """Прогнать два круга и вернуть манифест (или отказ).

    `collection=None` — набор из нескольких коллекций (`combine`): круги
    сравнивают всё дерево, изоляция отказов недоступна.
    """
    from ..platform import load

    if isolate and not collection:
        raise RoundTripError("изоляция отказов требует --collection")

    work = Path(work).resolve()
    tree = Path(tree).resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    inputs = digest.tree_digest(tree)

    ok, output = load.load_tree(ibcmd, designer_exe, work, tree,
                                work / "ib1")
    refused: dict[str, str] = {}
    if not ok and isolate:
        names = {path.stem for path in (tree / collection).glob("*.xml")}
        accepted = set()
        for name in sorted(names):
            alone = subset(tree, collection, {name}, work / "alone")
            single_ok, single_output = platform.create_from_tree(
                ibcmd, work, alone, work / "ib-alone")
            if single_ok:
                accepted.add(name)
            else:
                refused[name] = platform.first_error(single_output)
        if not accepted:
            return _refused(set_name, collection, platform_version, xml_version,
                            ibcmd, inputs, "все объекты отвергнуты", refused)
        tree = subset(tree, collection, accepted, work / "accepted")
        ok, output = platform.create_from_tree(ibcmd, work, tree, work / "ib1")
    if not ok:
        return _refused(set_name, collection, platform_version, xml_version,
                        ibcmd, inputs, platform.first_error(output), refused)

    ok, output = platform.export_config(ibcmd, work, work / "ib1", work / "round1")
    if not ok:
        raise RoundTripError("export(1): %s" % platform.first_error(output))
    cf = Path(keep_cf) if keep_cf else work / "set.cf"
    ok, output = platform.save_config(ibcmd, work, work / "ib1", cf)
    if not ok:
        raise RoundTripError("config save: %s" % platform.first_error(output))
    ok, output = platform.create_from_file(ibcmd, work, cf, work / "ib2")
    if not ok:
        raise RoundTripError("load .cf: %s" % platform.first_error(output))
    ok, output = platform.export_config(ibcmd, work, work / "ib2", work / "round2")
    if not ok:
        raise RoundTripError("export(2): %s" % platform.first_error(output))

    first = digest.tree_files(work / "round1")
    second = digest.tree_files(work / "round2")
    # WSDL платформа генерирует заново при каждой выгрузке; это не отличие
    # нашего набора (G6-003), поэтому в сверку не входит.
    different = [name for name in compare_trees(first, second)
                 if not name.endswith("WSDefinition.xml")]
    if different:
        raise RoundTripError("круги различаются: %s" % ", ".join(different[:5]))

    cf_bytes = cf.read_bytes()
    files = [{"path": path, "size": len(data),
              "sha256": digest.sha256(data)} for path, data in second.items()]
    variants = _variants(collection, second, refused)
    return manifest.build(
        set_name, collection or "mixed", platform_version=platform_version,
        xml_version=xml_version, ibcmd_sha256=platform.sha256(ibcmd),
        inputs_sha256=inputs, files=files,
        cf={"path": cf.name, "decoded_size": len(cf_bytes),
            "decoded_sha256": digest.sha256(cf_bytes)},
        variants=variants, rounds=ROUNDS)


def _variants(collection: str | None, files: dict, refused: dict) -> list[dict]:
    owners: dict[str, list[dict]] = {}
    for path, data in files.items():
        parts = path.split("/")
        if collection and len(parts) > 1 and parts[0] == collection:
            owner = parts[1].removesuffix(".xml")
        elif len(parts) > 1 and parts[1].endswith(".xml"):
            # Набор из нескольких коллекций: владелец — имя объекта.
            owner = parts[1].removesuffix(".xml")
        else:
            owner = "configuration"
        owners.setdefault(owner, []).append(
            {"path": path, "size": len(data), "sha256": digest.sha256(data)})
    result = [{"name": name, "status": "platform_proven", "files": items}
              for name, items in sorted(owners.items())]
    for name, message in refused.items():
        result.append({"name": name, "status": "platform_refused",
                       "message": message, "files": []})
    return result


def _refused(set_name, collection, platform_version, xml_version, ibcmd,
             inputs, message, refused) -> dict:
    return manifest.build(
        set_name, collection or "mixed", platform_version=platform_version,
        xml_version=xml_version, ibcmd_sha256=platform.sha256(ibcmd),
        inputs_sha256=inputs, files=[], cf=None,
        variants=[{"name": name, "status": "platform_refused",
                   "message": text, "files": []}
                  for name, text in refused.items()],
        status="platform_refused", refusal=message)
