"""`--verify`: доказать только что собранный набор и записать манифест.

Один вход для `gen matrix|config|combine|pairs`: набор доказывается тем же
оракулом, что и `verify corpus`/`verify pairs`, манифест пишется внутрь
набора, рабочий каталог удаляется только при успехе и только если он
внутри `scratch/` или временного каталога.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from .. import workdir

def _executables(args):
    from ..model import platform

    # Манифест должен знать реальный билд: без `--version` это билд
    # формата набора (2.20 → 8.3.27), а не «самая свежая» платформа.
    if not getattr(args, "version", None):
        args.version = platform.version_for_xml(
            getattr(args, "xml_version", None))
    ibcmd = (Path(args.ibcmd) if getattr(args, "ibcmd", None)
             else platform.ibcmd(args.version))
    designer = (Path(args.designer) if getattr(args, "designer", None)
                else platform.designer(args.version))
    return ibcmd, designer


def _work(args, target: Path) -> Path:
    if getattr(args, "work", None):
        return Path(args.work)
    # Внешний корень (RAM-диск/HDD) для тяжёлых рабочих каталогов:
    # ИБ, `.cf`, обратные выгрузки. По умолчанию — `scratch/verify`.
    root = os.environ.get("XGEN_WORK_ROOT")
    if root:
        return Path(root) / target.name
    return Path("scratch/verify") / target.name


def _combined_status(statuses: list[str]) -> str:
    if "platform_refused" in statuses:
        return "platform_refused"
    if "platform_normalized" in statuses:
        return "platform_normalized"
    return "platform_proven"


def run(args, target, *, collection: str | None = None,
        pair_mode: bool = False, configuration_dir: Path | None = None) -> int:
    """Доказать набор. 0 — доказано, 2 — отказ/ошибка (набор сохранён)."""
    from ..proof import manifest as evidence
    from ..verify import pair as pair_verify
    from ..verify import round_trip

    target = Path(target)
    work = _work(args, target)
    try:
        ibcmd, designer = _executables(args)
        if pair_mode:
            result = pair_verify.verify_matrix(
                ibcmd, designer, target, work,
                platform_version=args.version or "unknown",
                xml_version=args.xml_version,
                report_type=getattr(args, "verify_report_type", "Full"))
            # Отчёт `/CompareCfg` живёт в рабочем каталоге, который на
            # успехе удаляется: копируем его в набор до очистки.
            report = Path(work) / "compare.report.txt"
            if report.is_file():
                import shutil

                shutil.copy2(report, target / "compare.report.txt")
            configuration = None
            config_root = None
            if configuration_dir is not None:
                config_root = Path(configuration_dir)
                if (config_root / "pairs.json").is_file():
                    configuration = dict(pair_verify.verify_configuration_pairs(
                        ibcmd, designer, config_root, work / "configuration",
                        platform_version=args.version or "unknown",
                        xml_version=args.xml_version,
                        report_type=getattr(args, "verify_report_type",
                                            "Full")))
                    configuration["path"] = config_root.relative_to(
                        target).as_posix()
                    configuration["files"] = evidence.collect_files(
                        config_root)
            statuses = [result["evidence"]["status"]]
            if configuration is not None:
                statuses.append(configuration["evidence"]["status"])
            status = _combined_status(statuses)
            evidence_doc = dict(result["evidence"])
            evidence_doc["status"] = status
            evidence_doc["components"] = {
                "pair_matrix": result["evidence"]["status"]}
            if configuration is not None:
                evidence_doc["components"]["configuration"] = (
                    configuration["evidence"]["status"])
            document = {
                "schema_version": 1,
                "kind": "pair_matrix",
                "set": target.name,
                "evidence": evidence_doc,
                "objects": result["objects"],
                "excluded": result["excluded"],
                "compare": "compare.json",
                "cf": result.get("cf") or {},
                "platform": result.get("platform") or {},
                "normalization": result.get("normalization") or {},
            }
            if configuration is not None:
                document["configuration"] = configuration
            evidence.write(target / "manifest.json", document)
            print("доказательство: %s, объектов %d, манифест %s"
                  % (status, result["objects"], target / "manifest.json"))
            proven = status == "platform_proven"
        else:
            document = round_trip.round_trip(
                ibcmd, target, work, set_name=target.name,
                collection=collection,
                platform_version=args.version or "unknown",
                xml_version=args.xml_version,
                designer_exe=designer)
            # `round_trip` пишет в `files` выгрузку платформы (экспорт №2).
            # Офлайн-проверка набора сверяет входные файлы, поэтому вход
            # кладём в `files`, а выгрузку — в `export_files`.
            from ..proof import digest

            document["export_files"] = document.get("files", [])
            document["files"] = [
                {"path": path, "size": len(data),
                 "sha256": digest.sha256(data)}
                for path, data in digest.tree_files(target).items()]
            evidence.write(target / "manifest.json", document)
            status = document["evidence"]["status"]
            print("доказательство: %s, файлов %d, манифест %s"
                  % (status, len(document.get("files", [])),
                     target / "manifest.json"))
            proven = status == "platform_proven"
            if not proven:
                print("отказ платформы: %s"
                      % (document["evidence"].get("refusal") or "без текста"),
                      file=sys.stderr)
    except Exception as error:  # noqa: BLE001 - CLI: показать причину
        print("набор не доказан: %s" % error, file=sys.stderr)
        print("рабочий каталог сохранён: %s" % work, file=sys.stderr)
        return 2

    if proven:
        # Уборка только после доказательства: при отказе каталог оставляем.
        workdir.remove(work, protect=(target,),
                       keep=getattr(args, "keep_work", False),
                       label="рабочий каталог")
    else:
        print("рабочий каталог сохранён: %s" % work, file=sys.stderr)
    return 0 if proven else 2


def run_configuration_pairs(args, target) -> int:
    """Доказать только пары корня Configuration, записать manifest.json."""
    from ..proof import manifest as evidence
    from ..verify import pair as pair_verify

    target = Path(target)
    work = _work(args, target)
    try:
        ibcmd, designer = _executables(args)
        result = pair_verify.verify_configuration_pairs(
            ibcmd, designer, target, work,
            platform_version=args.version or "unknown",
            xml_version=args.xml_version,
            report_type=getattr(args, "verify_report_type", "Full"))
        document = {
            "schema_version": 1,
            "kind": "configuration_pair_matrix",
            "set": target.name,
            "evidence": result["evidence"],
            "objects": result["objects"],
            "excluded": result.get("excluded", 0),
            "cases": result["cases"],
            "errors": result["errors"],
            "normalized": result.get("normalized", 0),
            "inputs_sha256": result.get("inputs_sha256"),
            "configuration_cf": result.get("configuration_cf"),
            "compare": "compare.json",
            "files": evidence.collect_files(target),
        }
        evidence.write(target / "manifest.json", document)
        print("доказательство Configuration: %s, пар %d, ошибок %d, "
              "манифест %s"
              % (result["evidence"]["status"], result["objects"],
                 result["errors"], target / "manifest.json"))
        proven = result["evidence"]["status"] == "platform_proven"
    except Exception as error:  # noqa: BLE001 - CLI: показать причину
        print("пары Configuration не доказаны: %s" % error, file=sys.stderr)
        print("рабочий каталог сохранён: %s" % work, file=sys.stderr)
        return 2

    if proven:
        workdir.remove(work, protect=(target,),
                       keep=getattr(args, "keep_work", False),
                       label="рабочий каталог")
    else:
        print("рабочий каталог сохранён: %s" % work, file=sys.stderr)
    return 0 if proven else 2
