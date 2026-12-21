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
    text = log.read_text(encoding="utf-8-sig", errors="replace") if log.exists() else ""
    if done.returncode != 0:
        raise DesignerError("DESIGNER rc=%d: %s"
                            % (done.returncode, (text or done.stdout)[:300]))
    return text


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
