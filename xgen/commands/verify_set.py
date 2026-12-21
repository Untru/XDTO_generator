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


def run(args, target, *, collection: str | None = None,
        pair_mode: bool = False) -> int:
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
            document = {
                "schema_version": 1,
                "kind": "pair_matrix",
                "set": target.name,
                "evidence": result["evidence"],
                "objects": result["objects"],
                "excluded": result["excluded"],
                "compare": "compare.json",
                "cf": result.get("cf") or {},
                "platform": result.get("platform") or {},
                "normalization": result.get("normalization") or {},
            }
            evidence.write(target / "manifest.json", document)
            print("доказательство: %s, объектов %d, манифест %s"
                  % (result["evidence"]["status"], result["objects"],
                     target / "manifest.json"))
            proven = result["evidence"]["status"] == "platform_proven"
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
