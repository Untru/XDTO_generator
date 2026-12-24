"""RAM-диск для тяжёлых этапов и публикация только финальных артефактов.

Генерация, импорт, `.cf`, обратная выгрузка и `/CompareCfg` идут на RAM.
В конечную папку попадают только `.cf`, платформенные XML и наши
логи/манифесты — и только после успешной проверки.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .errors import XgenError


class RamDiskError(XgenError):
    """RAM-диск не смонтирован и создать его не удалось."""


DEFAULT_DRIVE = os.environ.get("XGEN_RAM_DRIVE", "R")
DEFAULT_SIZE = os.environ.get("XGEN_RAM_SIZE", "4G")
LABEL = "XGEN-RAM"

PUBLISHED = (
    "left.cf",
    "right.cf",
    "left_platform",
    "right_platform",
    "compare.report.txt",
    "compare.json",
    "manifest.json",
    "normalization.json",
    "pairs.json",
    "Configuration",
)


def _imdisk() -> str:
    found = os.environ.get("XGEN_IMDISK") or shutil.which("imdisk")
    if found:
        return found
    raise RamDiskError("imdisk.exe не найден; установите ImDisk")


def ensure(drive: str | None = None, size: str | None = None) -> Path:
    """Смонтировать RAM-диск (если нужно) и вернуть его корень."""
    drive = (drive or DEFAULT_DRIVE).rstrip(":\\")
    size = size or DEFAULT_SIZE
    root = Path(drive + ":\\")
    if root.is_dir():
        probe = root / ".xgen-write-test"
        try:
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return root
        except OSError:
            pass
    command = [
        _imdisk(), "-a", "-s", size, "-m", drive + ":",
        "-p", "/fs:ntfs /q /y /v:%s" % LABEL,
    ]
    result = subprocess.run(command, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RamDiskError(
            "не удалось смонтировать %s: %s"
            % (drive, (result.stderr or result.stdout).strip()[:500]))
    for _ in range(40):
        if root.is_dir():
            try:
                probe = root / ".xgen-write-test"
                probe.write_text("ok", encoding="utf-8")
                probe.unlink()
                return root
            except OSError:
                pass
        time.sleep(0.25)
    raise RamDiskError("RAM-диск %s не появился" % drive)


def staging(final: Path) -> Path:
    """Каталог сборки на RAM для конечной папки `final`."""
    root = ensure()
    path = root / "xgen-staging" / final.name
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    return path


def workdir(final: Path) -> Path:
    """Рабочий каталог проверки на RAM."""
    root = ensure()
    path = root / "xgen-work" / final.name
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    return path


def prepare_environment(root: Path, run: str = "default") -> None:
    """TMP/TEMP и сессионные каталоги `ibcmd` — на RAM.

    Каталоги разводятся по имени набора (`run`): два одновременных прогона
    на общем `ibcmd-session` дерутся за `snccntx.dat`.

    `--data` (ipc/perf/temp) оставляем на обычном томе: ImDisk-путь
    `ibcmd` не умеет канонизировать (`canonical: ...`). Основной объём —
    сессионные логи — уходит на RAM через `IBCMD_SESSION_DATA`.
    """
    for name in ("tmp", "temp", "ibcmd-session"):
        (root / name / run).mkdir(parents=True, exist_ok=True)
    # `ibcmd` строит lock.pid от `--data`; путь должен быть абсолютным.
    service = Path(os.environ.get("XGEN_SERVICE_ROOT")
                   or "xgen-service").resolve()
    if service.exists():
        shutil.rmtree(service, ignore_errors=True)
    service.mkdir(parents=True, exist_ok=True)
    os.environ["TMP"] = str(root / "tmp" / run)
    os.environ["TEMP"] = str(root / "temp" / run)
    os.environ["IBCMD_DATA_ROOT"] = str(service)
    os.environ["IBCMD_SESSION_DATA"] = str(root / "ibcmd-session" / run)


def cleanup_service() -> None:
    """Удалить service-каталог `--data` после прогона."""
    value = os.environ.get("XGEN_SERVICE_ROOT")
    if value:
        shutil.rmtree(Path(value).resolve(), ignore_errors=True)


def cleanup_run(staging_dir: Path, work: Path) -> None:
    """Освободить RAM после успешной публикации."""
    shutil.rmtree(Path(staging_dir), ignore_errors=True)
    if work:
        shutil.rmtree(Path(work), ignore_errors=True)


def _safe_relative(name: str) -> bool:
    from .pair import index as pair_index

    return pair_index.safe_relative(name)


def _indexed_paths(staging_dir: Path) -> list[str]:
    """Пути, на которые ссылается pairs.json набора."""
    pairs = staging_dir / "pairs.json"
    if not pairs.is_file():
        return []
    import json

    try:
        document = json.loads(pairs.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RamDiskError("не читается pairs.json: %s" % error) from error
    result = []

    def add(name: str) -> None:
        if not name:
            return
        if not _safe_relative(name):
            raise RamDiskError("недопустимый путь публикации: %s" % name)
        if name not in result:
            result.append(name)

    configuration = document.get("configuration")
    if isinstance(configuration, dict):
        add(str(configuration.get("path") or ""))
    if document.get("case") == "configuration/pair":
        for case in document.get("cases") or []:
            if not isinstance(case, dict):
                continue
            for side in ("left", "right"):
                relative = str(case.get(side) or "")
                if relative:
                    if not _safe_relative(relative):
                        raise RamDiskError(
                            "недопустимый путь публикации: %s" % relative)
                    add(relative.split("/", 1)[0])
    return result


def _remove_path(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def _move_path(source: Path, target: Path) -> None:
    """Атомарно переименовать путь в пределах одного тома.

    Без копирующего fallback: частично скопированный backup не должен
    считаться резервной копией оригинала.
    """
    if os.path.lexists(str(target)):
        raise RamDiskError("цель переноса уже существует: %s" % target)
    try:
        os.rename(str(source), str(target))
    except OSError as error:
        raise RamDiskError(
            "перенос не удался: %s -> %s: %s"
            % (source, target, error)) from error


class _PublishLock:
    """Межпроцессная блокировка публикации рядом с `final`."""

    def __init__(self, final: Path):
        self.final = Path(final)
        self.path = self.final.parent / (self.final.name + ".publish.lock")
        self.handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"\0")
                    handle.flush()
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(),
                            fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            handle.close()
            raise RamDiskError(
                "публикация уже выполняется: %s" % self.path) from error
        self.handle = handle
        return self

    def __exit__(self, exc_type, exc, traceback):
        handle = self.handle
        self.handle = None
        if handle is None:
            return False
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            handle.close()
        return False


def _ordered_names(names: list[str]) -> list[str]:
    tail = [name for name in ("pairs.json", "manifest.json")
            if name in names]
    return [name for name in names if name not in tail] + tail


def _prepare_publish(staging_dir: Path, names: list[str], final: Path):
    work = Path(tempfile.mkdtemp(
        prefix=final.name + ".publish-", dir=str(final.parent)))
    prepared = work / "new"
    backup = work / "backup"
    prepared.mkdir()
    backup.mkdir()
    try:
        for name in names:
            source = staging_dir / name
            target = prepared / name
            if source.is_dir():
                shutil.copytree(source, target)
            elif source.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
    except Exception as error:  # noqa: BLE001
        shutil.rmtree(work, ignore_errors=True)
        raise RamDiskError(
            "подготовка публикации не удалась: %s" % error) from error
    return work, prepared, backup


def _rollback_published(backup: Path, final: Path, installed: list[str],
                        backed: list[str], existed: bool) -> list[str]:
    errors = []
    for name in reversed(installed):
        target = final / name
        try:
            if target.exists():
                _remove_path(target)
        except BaseException as error:  # noqa: BLE001 - собрать все ошибки
            errors.append("удалить %s: %s" % (name, error))
    for name in reversed(backed):
        saved = backup / name
        if not saved.exists():
            continue
        target = final / name
        try:
            if target.exists():
                _remove_path(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            _move_path(saved, target)
        except BaseException as error:  # noqa: BLE001
            errors.append("восстановить %s: %s" % (name, error))
    if not existed and final.exists():
        try:
            shutil.rmtree(final)
        except BaseException as error:  # noqa: BLE001
            errors.append("удалить %s: %s" % (final, error))
    return errors


def _install_published(work: Path, prepared: Path, backup: Path,
                       final: Path, names: list[str]) -> list[str]:
    """Установить подготовленные пути с backup и откатом при ошибке.

    Старый `manifest.json` переносится в backup до любых замен, поэтому при
    жёсткой остановке процесса положительный манифест не остаётся рядом с
    частично обновлённым набором; новый манифест ставится последним.
    Замена выполняется по одному пути: промежуточное состояние `final`
    видно читателям; при сбое старые пути восстанавливаются из backup, а
    незавершённый откат сохраняет каталог backup для разбора. Автоматического
    восстановления после принудительного завершения процесса нет.
    """
    existed = final.exists()
    final.mkdir(parents=True, exist_ok=True)
    installed, backed, copied = [], [], []
    try:
        old_manifest = final / "manifest.json"
        if old_manifest.exists():
            backed.append("manifest.json")
            _move_path(old_manifest, backup / "manifest.json")
        for name in names:
            source = prepared / name
            if not source.exists():
                continue
            target = final / name
            if target.exists():
                saved = backup / name
                saved.parent.mkdir(parents=True, exist_ok=True)
                backed.append(name)
                _move_path(target, saved)
            installed.append(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            _move_path(source, target)
            copied.append(name)
    except BaseException as error:
        errors = _rollback_published(
            backup, final, installed, backed, existed)
        if errors:
            message = (
                "публикация прервана; откат не завершён: %s; "
                "резервные копии сохранены: %s"
                % ("; ".join(errors), work))
            raise RamDiskError(message) from error
        shutil.rmtree(work, ignore_errors=True)
        if isinstance(error, Exception):
            raise RamDiskError("публикация не удалась: %s" % error) from error
        raise
    shutil.rmtree(work, ignore_errors=True)
    return copied


def publish(staging_dir: Path, final: Path) -> list[str]:
    """Опубликовать доказанный набор с резервированием и откатом.

    Полный набор готовится рядом с `final`; затем пути заменяются по одному
    с backup/rollback, старый `manifest.json` убирается в backup первым,
    новый ставится последним, а `pairs.json` — предпоследним. Публикации
    одного `final` сериализуются ОС-блокировкой lock-файла рядом с ним;
    занятая блокировка — ошибка без изменений `final`. Промежуточное
    состояние `final` доступно внешним читателям. Принудительная остановка
    процесса не восстанавливает `final` автоматически: backup остаётся в
    соседнем `<final>.publish-*`.
    """
    import json

    staging_dir = Path(staging_dir)
    manifest = staging_dir / "manifest.json"
    if not manifest.is_file():
        raise RamDiskError("нечего публиковать: нет %s" % manifest)
    document = json.loads(manifest.read_text(encoding="utf-8"))
    status = (document.get("evidence") or {}).get("status")
    if status != "platform_proven":
        raise RamDiskError(
            "нечего публиковать: статус набора %s" % (status or "неизвестен"))
    indexed = _indexed_paths(staging_dir)
    names = list(dict.fromkeys([*PUBLISHED, *indexed]))
    for name in indexed:
        if not (staging_dir / name).exists():
            raise RamDiskError(
                "индекс ссылается на отсутствующий путь: %s" % name)
    names = _ordered_names(
        [name for name in names if (staging_dir / name).exists()])
    final = Path(final)
    final.parent.mkdir(parents=True, exist_ok=True)
    with _PublishLock(final):
        work, prepared, backup = _prepare_publish(staging_dir, names, final)
        return _install_published(work, prepared, backup, final, names)
