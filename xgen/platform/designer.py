"""DESIGNER (`1cv8.exe`): загрузка, сравнение и объединение конфигураций.

`ibcmd` закрывает импорт/экспорт, но `/CompareCfg` и `/MergeCfg` есть только
в Конфигураторе. Вызовы — batch: без диалогов, лог в рабочую папку.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from ..errors import XgenError
from . import compare_report

FLAGS = ("/DisableStartupDialogs", "/DisableStartupMessages")


class DesignerError(XgenError):
    """DESIGNER завершился с ошибкой."""


def run(exe, work, ib, *args, timeout: int = 900) -> str:
    """Вызов DESIGNER на файловой ИБ. Возвращает текст лога."""
    work = Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    log = work / "designer.log"
    command = [str(exe), "DESIGNER", *FLAGS, "/F", str(ib), *map(str, args),
               "/Out", str(log)]
    env = dict(os.environ, TEMP=str(work), TMP=str(work))
    done = subprocess.run(command, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout,
                          env=env)
    raw = log.read_bytes() if log.exists() else b""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1251", errors="replace")
    if done.returncode != 0:
        raise DesignerError("DESIGNER rc=%d: %s"
                            % (done.returncode, (text or done.stdout)[:300]))
    return text


def _environment(work: Path) -> dict:
    work = Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    return dict(os.environ, TEMP=str(work), TMP=str(work))


def create_infobase(exe, work, database, *, timeout: int = 120) -> None:
    """`CREATEINFOBASE File=...`: пустая файловая ИБ без `ibcmd`.

    Строка команды собирается вручную: `File="путь с пробелами"` должен
    получить кавычки именно вокруг значения, иначе 1С не разбирает путь.
    """
    database = Path(database).resolve()
    database.parent.mkdir(parents=True, exist_ok=True)
    command = '"%s" CREATEINFOBASE File="%s" %s' % (
        exe, database, " ".join(FLAGS))
    done = subprocess.run(command, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout,
                          env=_environment(work))
    if done.returncode != 0 or not (database / "1Cv8.1CD").is_file():
        raise DesignerError("CREATEINFOBASE rc=%d: %s"
                            % (done.returncode,
                               (done.stdout + done.stderr)[:300]))


def load_unchecked(exe, work, ib, tree, *, timeout: int = 900) -> str:
    """`/LoadConfigFromFiles ... -NoCheck` (Конфигуратор >= 8.3.20)."""
    return run(exe, work, ib, "/LoadConfigFromFiles",
               str(Path(tree).resolve()), "-NoCheck", timeout=timeout)


def dump_config(exe, work, ib, target, *, timeout: int = 900) -> str:
    """`/DumpConfigToFiles ... -Format Hierarchical`."""
    target = Path(target).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    return run(exe, work, ib, "/DumpConfigToFiles", str(target),
               "-Format", "Hierarchical", timeout=timeout)


def load_external(exe, work, ib, xml_file, target_bin, *,
                  timeout: int = 120) -> str:
    """`/LoadExternalDataProcessorOrReportFromFiles`."""
    target_bin = Path(target_bin).resolve()
    target_bin.parent.mkdir(parents=True, exist_ok=True)
    return run(exe, work, ib, "/LoadExternalDataProcessorOrReportFromFiles",
               str(Path(xml_file).resolve()), str(target_bin),
               timeout=timeout)


def dump_external(exe, work, ib, source_bin, xml_file, *,
                  timeout: int = 120) -> str:
    """`/DumpExternalDataProcessorOrReportToFiles ... -Format Hierarchical`."""
    xml_file = Path(xml_file).resolve()
    xml_file.parent.mkdir(parents=True, exist_ok=True)
    return run(exe, work, ib, "/DumpExternalDataProcessorOrReportToFiles",
               str(xml_file), str(Path(source_bin).resolve()),
               "-Format", "Hierarchical", timeout=timeout)


def compare_cfg(exe, work, ib, cf, report, *, mapping: str = "ByObjectIDs",
                report_type: str = "Brief", language: str | None = None,
                timeout: int = 900) -> dict:
    """`/CompareCfg`: двусторонняя разница без изменения базы.

    `report_type`: `Brief` — только объекты и свойства, `Full` — подробный
    отчёт платформы (структура разбирается тем же `compare_report.parse`).
    `language`: код языка сеанса (`en` → `/Len`), меняет язык отчёта.
    """
    report = Path(report).resolve()
    language_flag = ["/L" + language] if language else []
    run(exe, work, ib,
        "/CompareCfg",
        "-FirstConfigurationType", "MainConfiguration",
        "-SecondConfigurationType", "File",
        "-SecondConfigurationKey", str(Path(cf).resolve()),
        "-MappingRule", mapping,
        "-IncludeChangedObjects", "-IncludeDeletedObjects", "-IncludeAddedObjects",
        "-ReportType", report_type, "-ReportFormat", "txt",
        "-ReportFile", str(report),
        *language_flag,
        timeout=timeout)
    return compare_report.read_report(report)


def merge_cfg(exe, work, ib, cf, settings, *, timeout: int = 900) -> None:
    """`/MergeCfg`: объединить основную конфигурацию с файлом."""
    run(exe, work, ib,
        "/MergeCfg", str(Path(cf).resolve()),
        "-Settings", str(Path(settings).resolve()),
        "-IncludeUnresolvedReferences", "auto",
        timeout=timeout)
