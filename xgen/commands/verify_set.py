"""`--verify`: доказать только что собранный набор и записать манифест.

Один вход для `gen matrix|config|combine|pairs`: набор доказывается тем же
оракулом, что и `verify corpus`/`verify pairs`, манифест пишется внутрь
набора, рабочий каталог удаляется только при успехе и только если он
внутри `scratch/` или временного каталога.

Сверка входов и снимков перед записью манифеста — best-effort: она
обнаруживает изменения уже учтённых файлов, но не защищает от добавления
произвольных новых файлов в оставшееся окно до записи `manifest.json`.
"""

from __future__ import annotations

import json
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


def _config_relative(target: Path, config_root: Path) -> str:
    try:
        return Path(config_root).resolve().relative_to(
            Path(target).resolve()).as_posix()
    except ValueError:
        return Path(config_root).name


def _refused_pair_manifest(target, error) -> dict:
    message = str(error)
    return {
        "schema_version": 1,
        "kind": "pair_matrix",
        "set": Path(target).name,
        "evidence": {
            "status": "platform_refused",
            "refusal": message,
            "error": message,
            "components": {"pair_matrix": "platform_refused"},
        },
        "objects": 0,
        "excluded": 0,
        "compare": "compare.json",
        "cf": {},
        "platform": {},
        "normalization": {},
        "files": [],
    }


def _refused_configuration_manifest(target, config_root, error) -> dict:
    message = str(error)
    relative = _config_relative(target, config_root)
    return {
        "schema_version": 1,
        "kind": "pair_matrix",
        "set": Path(target).name,
        "evidence": {
            "status": "platform_refused",
            "refusal": message,
            "error": message,
            "components": {"configuration": "platform_refused"},
        },
        "objects": 0,
        "excluded": 0,
        "compare": "compare.json",
        "cf": {},
        "platform": {},
        "normalization": {},
        "files": [],
        "configuration": {
            "path": relative,
            "evidence": {"status": "platform_refused", "refusal": message},
            "files": [],
            "error": message,
        },
    }


def _main_files_snapshot(target: Path,
                         config_relative: str | None) -> list[dict]:
    """Снимок файлов основной матрицы без вложенной Configuration."""
    from ..proof import digest

    prefix = ((config_relative.rstrip("/") + "/")
              if config_relative else "Configuration/")
    records = []
    for relative, data in sorted(digest.tree_files(target).items()):
        if relative == "manifest.json" or relative.startswith(prefix):
            continue
        records.append({
            "path": relative,
            "size": len(data),
            "sha256": digest.sha256(data),
        })
    return records


def _main_matrix_error(target, main_inputs, main_files,
                       pair_verify, evidence) -> str | None:
    try:
        current = pair_verify.pair_inputs_digest(target)
    except Exception as error:  # noqa: BLE001 - входы изменились/исчезли
        return "входы основной матрицы недоступны: %s" % error
    if current != main_inputs:
        return "входы основной матрицы изменены во время проверки"
    try:
        evidence.verify_files(target, {"files": main_files})
    except Exception as error:  # noqa: BLE001 - снимок файлов не совпал
        return "файлы основной матрицы изменены: %s" % error
    return None


def _write_manifest(target, document: dict, evidence=None) -> Path:
    if evidence is None:
        from ..proof import manifest as evidence
    return evidence.write_within(
        target, Path(target) / "manifest.json", document)


def _bind_pair_configuration(target: Path, pair_verify, configuration_dir,
                             evidence) -> tuple[Path | None, dict | None, int]:
    """Проверить индекс и привязку Configuration по декларации pairs.json."""
    from ..pair import index as pair_index

    try:
        pair_document = pair_verify.read_pair_index(target)
    except Exception as error:  # noqa: BLE001 - отказ без пропуска
        _write_manifest(target, _refused_pair_manifest(target, error),
                        evidence)
        print("набор не доказан: %s" % error, file=sys.stderr)
        return None, None, 2
    if pair_document.get("case") == "configuration/pair":
        error = pair_verify.PairVerifyError(
            "пары Configuration проверяются отдельным режимом")
        _write_manifest(target, _refused_pair_manifest(target, error),
                        evidence)
        print("набор не доказан: %s" % error, file=sys.stderr)
        return None, None, 2
    declaration = pair_document.get("configuration")
    config_root = (target / declaration["path"]
                   if declaration is not None else None)
    if config_root is not None:
        try:
            pair_index.resolve_within(
                target, config_root, "configuration.path")
        except pair_index.PairIndexError as error:
            _write_manifest(
                target,
                _refused_configuration_manifest(target, config_root, error),
                evidence)
            print("набор не доказан: %s" % error, file=sys.stderr)
            return None, None, 2
    if configuration_dir is not None:
        passed = Path(configuration_dir)
        if config_root is None:
            error = pair_verify.PairVerifyError(
                "Configuration передана, но не объявлена в pairs.json")
            _write_manifest(target, _refused_pair_manifest(target, error),
                            evidence)
            print("набор не доказан: %s" % error, file=sys.stderr)
            return None, None, 2
        if passed.resolve() != config_root.resolve():
            error = pair_verify.PairVerifyError(
                "путь Configuration не совпадает с pairs.json: %s"
                % config_root)
            _write_manifest(
                target,
                _refused_configuration_manifest(target, config_root, error),
                evidence)
            print("набор не доказан: %s" % error, file=sys.stderr)
            return None, None, 2
    if config_root is not None:
        try:
            nested = pair_verify.read_configuration_index(config_root)
            pair_verify.validate_configuration_declaration(
                declaration, nested)
        except Exception as error:  # noqa: BLE001 - отказ без пропуска
            _write_manifest(
                target,
                _refused_configuration_manifest(target, config_root, error),
                evidence)
            print("набор не доказан: %s" % error, file=sys.stderr)
            return None, None, 2
    return config_root, declaration, 0


def run(args, target, *, collection: str | None = None,
        pair_mode: bool = False, configuration_dir: Path | None = None) -> int:
    """Доказать набор. 0 — доказано, 2 — отказ/ошибка (набор сохранён)."""
    from ..proof import manifest as evidence
    from ..verify import pair as pair_verify
    from ..verify import round_trip

    target = Path(target)
    work = _work(args, target)
    configuration = None
    config_root = None
    declaration = None
    try:
        if pair_mode:
            config_root, declaration, refused = _bind_pair_configuration(
                target, pair_verify, configuration_dir, evidence)
            if refused:
                return refused
        ibcmd, designer = _executables(args)
        if pair_mode:
            main_inputs = pair_verify.pair_inputs_digest(target)
            result = pair_verify.verify_matrix(
                ibcmd, designer, target, work,
                platform_version=args.version or "unknown",
                xml_version=args.xml_version,
                report_type=getattr(args, "verify_report_type", "Full"),
                language=getattr(args, "language", None))
            # Отчёт `/CompareCfg` живёт в рабочем каталоге, который на
            # успехе удаляется: копируем его в набор до очистки.
            report = Path(work) / "compare.report.txt"
            if report.is_file():
                evidence.copy_within(
                    target, report, target / "compare.report.txt")
            relative = (_config_relative(target, config_root)
                        if config_root is not None else None)
            main_files = _main_files_snapshot(target, relative)
            if config_root is not None:
                try:
                    configuration = dict(
                        pair_verify.verify_configuration_pairs(
                            ibcmd, designer, config_root,
                            work / "configuration",
                            platform_version=args.version or "unknown",
                            xml_version=args.xml_version,
                            report_type=getattr(
                                args, "verify_report_type", "Full"),
                            language=getattr(args, "language", None),
                            declaration=declaration))
                    configuration["path"] = relative
                    evidence.verify_files(config_root, configuration)
                except Exception as error:  # noqa: BLE001
                    if configuration is not None:
                        configuration["evidence"] = {
                            "status": "platform_refused",
                            "refusal": str(error),
                        }
                        configuration["error"] = str(error)
                        configuration["errors"] = max(
                            int(configuration.get("errors") or 0), 1)
                    else:
                        current_files = (evidence.collect_files(config_root)
                                         if config_root.is_dir() else [])
                        configuration = {
                            "path": relative,
                            "evidence": {"status": "platform_refused",
                                         "refusal": str(error)},
                            "files": current_files,
                            "error": str(error),
                        }
            main_evidence = dict(result.get("evidence") or {})
            main_error = _main_matrix_error(
                target, main_inputs, main_files, pair_verify, evidence)
            if main_error:
                main_evidence["status"] = "platform_refused"
                main_evidence["refusal"] = main_error
                main_evidence["error"] = main_error
            main_status = main_evidence["status"]
            statuses = [main_status]
            if configuration is not None:
                statuses.append(configuration["evidence"]["status"])
            status = _combined_status(statuses)
            main_evidence["status"] = status
            main_evidence["components"] = {"pair_matrix": main_status}
            if configuration is not None:
                main_evidence["components"]["configuration"] = (
                    configuration["evidence"]["status"])
            document = {
                "schema_version": 1,
                "kind": "pair_matrix",
                "set": target.name,
                "evidence": main_evidence,
                "objects": result["objects"],
                "excluded": result["excluded"],
                "inputs_sha256": main_inputs,
                "files": main_files,
                "compare": "compare.json",
                "cf": result.get("cf") or {},
                "platform": result.get("platform") or {},
                "normalization": result.get("normalization") or {},
            }
            if configuration is not None:
                document["configuration"] = configuration
            _write_manifest(target, document, evidence)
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
            _write_manifest(target, document, evidence)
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
        try:
            if pair_mode and config_root is not None:
                refusal = _refused_configuration_manifest(
                    target, config_root, error)
            elif pair_mode:
                refusal = _refused_pair_manifest(target, error)
            else:
                refusal = {
                    "schema_version": 1,
                    "kind": "round_trip",
                    "set": target.name,
                    "evidence": {
                        "status": "platform_refused",
                        "refusal": str(error),
                    },
                    "objects": 0,
                    "files": [],
                    "variants": [],
                }
            _write_manifest(target, refusal, evidence)
        except Exception as write_error:  # noqa: BLE001
            print("манифест не записан: %s" % write_error, file=sys.stderr)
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


def _refused_configuration_pairs_document(target, error) -> dict:
    message = str(error)
    return {
        "schema_version": 1,
        "kind": "configuration_pair_matrix",
        "set": Path(target).name,
        "evidence": {"status": "platform_refused", "refusal": message},
        "objects": 0,
        "excluded": 0,
        "cases": [],
        "errors": 1,
        "normalized": 0,
        "compare": "compare.json",
        "files": [],
    }


def run_pairs(args, target) -> int:
    """`verify pairs`: выбрать отдельные пары Configuration по индексу."""
    target = Path(target)
    index = target / "pairs.json"
    case_name = None
    try:
        document = json.loads(index.read_text(encoding="utf-8"))
        if isinstance(document, dict):
            case_name = document.get("case")
    except (OSError, ValueError):
        case_name = None
    if case_name == "configuration/pair":
        return run_configuration_pairs(args, target)
    return run(args, target, pair_mode=True)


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
            report_type=getattr(args, "verify_report_type", "Full"),
            language=getattr(args, "language", None))
        files = result.get("files")
        if files is None:
            files = evidence.collect_files(target)
        else:
            evidence.verify_files(target, {"files": files})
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
            "files": files,
        }
        _write_manifest(target, document, evidence)
        print("доказательство Configuration: %s, пар %d, ошибок %d, "
              "манифест %s"
              % (result["evidence"]["status"], result["objects"],
                 result["errors"], target / "manifest.json"))
        proven = result["evidence"]["status"] == "platform_proven"
    except Exception as error:  # noqa: BLE001 - CLI: показать причину
        message = str(error)
        try:
            _write_manifest(
                target, _refused_configuration_pairs_document(target, message),
                evidence)
        except Exception as write_error:  # noqa: BLE001
            print("манифест не записан: %s" % write_error, file=sys.stderr)
        print("пары Configuration не доказаны: %s" % message,
              file=sys.stderr)
        print("рабочий каталог сохранён: %s" % work, file=sys.stderr)
        return 2

    if proven:
        workdir.remove(work, protect=(target,),
                       keep=getattr(args, "keep_work", False),
                       label="рабочий каталог")
    else:
        print("рабочий каталог сохранён: %s" % work, file=sys.stderr)
    return 0 if proven else 2
