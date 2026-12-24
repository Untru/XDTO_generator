"""RAM-диск для тяжёлых этапов и публикация только финальных артефактов.

Генерация, импорт, `.cf`, обратная выгрузка и `/CompareCfg` идут на RAM.
В конечную папку попадают только `.cf`, платформенные XML и наши
логи/манифесты — и только после успешной проверки.
"""

from __future__ import annotations

import hashlib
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
    "left",
    "right",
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


def _run_directory(kind: str, final: Path) -> Path:
    root = ensure()
    final = Path(final)
    key = hashlib.sha256(
        str(final.resolve()).encode("utf-8")).hexdigest()[:12]
    parent = root / kind / ("%s-%s" % (final.name, key))
    parent.mkdir(parents=True, exist_ok=True)
    unique = Path(tempfile.mkdtemp(prefix="run-", dir=str(parent)))
    path = unique / final.name
    path.mkdir()
    return path


def staging(final: Path) -> Path:
    """Уникальный каталог сборки на RAM для конечной папки `final`."""
    return _run_directory("xgen-staging", final)


def workdir(final: Path) -> Path:
    """Уникальный рабочий каталог проверки на RAM."""
    return _run_directory("xgen-work", final)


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


def _remove_run_dir(path) -> None:
    path = Path(path)
    shutil.rmtree(path, ignore_errors=True)
    if path.parent.name.startswith("run-"):
        shutil.rmtree(path.parent, ignore_errors=True)


def cleanup_run(staging_dir: Path, work: Path) -> None:
    """Освободить RAM после успешной публикации только свой запуск."""
    _remove_run_dir(staging_dir)
    if work:
        _remove_run_dir(work)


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


def publish_lock(final: Path) -> _PublishLock:
    """Общая блокировка конечного `final` для publish и прямой записи."""
    return _PublishLock(Path(final))


def _ordered_names(names: list[str]) -> list[str]:
    tail = [name for name in ("pairs.json", "manifest.json")
            if name in names]
    return [name for name in names if name not in tail] + tail


def _manifest_roots(document: dict) -> list[str]:
    roots = []
    for item in document.get("files") or []:
        relative = item.get("path") if isinstance(item, dict) else None
        if not _safe_relative(relative):
            raise RamDiskError(
                "недопустимый путь файла в манифесте: %r" % (relative,))
        root = relative.split("/", 1)[0]
        if root not in roots:
            roots.append(root)
    return roots


def _document_roots(document: dict) -> list[str]:
    roots = _manifest_roots(document)
    if isinstance(document, dict):
        declaration = document.get("configuration")
        if isinstance(declaration, dict):
            path = declaration.get("path")
            if _safe_relative(path):
                root = str(path).split("/", 1)[0]
                if root not in roots:
                    roots.append(root)
    return roots


def _verify_manifest(root: Path, document: dict, label: str) -> None:
    from .proof import manifest as manifest_proof

    try:
        manifest_proof.verify_files(root, document)
    except Exception as error:  # noqa: BLE001 - fail-closed
        raise RamDiskError(
            "%s не подтверждён манифестом: %s" % (label, error)) from error


def _publish_work(final: Path) -> Path:
    """Детерминированный каталог публикации рядом с `final`."""
    return Path(final).parent / (Path(final).name + ".publish-work")


def _same_content(left: Path, right: Path) -> bool:
    from .proof import digest

    if left.is_dir() and right.is_dir():
        try:
            return digest.tree_files(left) == digest.tree_files(right)
        except OSError:
            return False
    if left.is_file() and right.is_file():
        try:
            return left.read_bytes() == right.read_bytes()
        except OSError:
            return False
    return False


def _recover_stale_publish(final: Path) -> None:
    """Восстановить старое состояние после прерванной публикации под lock."""
    import json

    work = _publish_work(final)
    if not work.exists():
        return
    new = work / "new"
    backup = work / "backup"
    final_manifest = final / "manifest.json"
    new_manifest = new / "manifest.json"
    if final_manifest.is_file() and new_manifest.is_file():
        try:
            same = final_manifest.read_bytes() == new_manifest.read_bytes()
            if same:
                document = json.loads(
                    final_manifest.read_text(encoding="utf-8"))
                _verify_manifest(final, document, "опубликованный набор")
        except Exception:  # noqa: BLE001 - нужен откат к backup
            pass
        else:
            shutil.rmtree(work, ignore_errors=True)
            return
    errors = []
    backup_names = set()
    if backup.is_dir():
        backup_names = {path.name for path in backup.iterdir()}
    installed = None
    try:
        state = json.loads((work / "state.json").read_text(encoding="utf-8"))
        if isinstance(state, dict) and isinstance(state.get("installed"),
                                                    list):
            installed = [name for name in state["installed"]
                         if _safe_relative(name)]
    except (OSError, ValueError):
        installed = None
    if installed is None and new.is_dir():
        installed = [
            path.name for path in sorted(new.iterdir())
            if path.name not in backup_names and path.name != "manifest.json"
            and (final / path.name).exists()
            and _same_content(final / path.name, path)
        ]
    for name in installed or []:
        target = final / name
        if not target.exists():
            continue
        try:
            _remove_path(target)
        except BaseException as error:  # noqa: BLE001
            errors.append("удалить %s: %s" % (name, error))
    if backup.is_dir():
        for path in sorted(backup.iterdir()):
            if path.name == "manifest.json":
                continue
            try:
                target = final / path.name
                if target.exists():
                    _remove_path(target)
                _move_path(path, target)
            except BaseException as error:  # noqa: BLE001
                errors.append("восстановить %s: %s" % (path.name, error))
        saved_manifest = backup / "manifest.json"
        if saved_manifest.exists():
            try:
                if final_manifest.exists():
                    _remove_path(final_manifest)
                if not errors:
                    _move_path(saved_manifest, final_manifest)
            except BaseException as error:  # noqa: BLE001
                errors.append("восстановить manifest.json: %s" % error)
    if not (backup / "manifest.json").exists() and final_manifest.exists() \
            and new_manifest.is_file() \
            and final_manifest.read_bytes() == new_manifest.read_bytes():
        try:
            _remove_path(final_manifest)
        except BaseException as error:  # noqa: BLE001
            errors.append("убрать manifest.json: %s" % error)
    if errors:
        raise RamDiskError(
            "восстановление прерванной публикации не завершено: %s; "
            "backup сохранён: %s" % ("; ".join(errors), work))
    shutil.rmtree(work, ignore_errors=True)


def recover_stale_publish(final: Path) -> None:
    """Восстановить stale backup прерванной публикации (вызывать под lock)."""
    _recover_stale_publish(Path(final))


def _prepare_publish(staging_dir: Path, names: list[str], final: Path):
    work = _publish_work(final)
    if work.exists():
        raise RamDiskError(
            "каталог прошлой публикации не восстановлен: %s" % work)
    work.mkdir(parents=True)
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
        if name == "manifest.json":
            continue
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
    if "manifest.json" in backed:
        saved_manifest = backup / "manifest.json"
        target_manifest = final / "manifest.json"
        if saved_manifest.exists():
            try:
                if not errors:
                    if target_manifest.exists():
                        _remove_path(target_manifest)
                    _move_path(saved_manifest, target_manifest)
                elif target_manifest.exists():
                    _remove_path(target_manifest)
            except BaseException as error:  # noqa: BLE001
                errors.append("обработать manifest.json: %s" % error)
    if not existed and final.exists():
        try:
            shutil.rmtree(final)
        except BaseException as error:  # noqa: BLE001
            errors.append("удалить %s: %s" % (final, error))
    return errors


def _install_published(work: Path, prepared: Path, backup: Path,
                       final: Path, names: list[str],
                       document: dict) -> list[str]:
    """Установить подготовленные пути с проверкой манифеста и откатом.

    До замены проверяется prepared по `manifest.files`; старый манифест
    убирается в backup первым, новый ставится последним. После установки
    `final` проверяется по манифесту до удаления backup. При неполном откате
    старый `manifest.json` остаётся в backup и не возвращается в `final`.
    """
    import json

    existed = final.exists()
    installed, backed, copied = [], [], []
    state_path = work / "state.json"
    journal = {"installed": []}

    def mark_installed(name: str) -> None:
        journal["installed"].append(name)
        state_path.write_text(json.dumps(journal), encoding="utf-8")

    try:
        _verify_manifest(prepared, document, "подготовленный набор")
        final.mkdir(parents=True, exist_ok=True)
        old_manifest = final / "manifest.json"
        old_document = None
        if old_manifest.exists():
            try:
                old_document = json.loads(
                    old_manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                old_document = None
            backed.append("manifest.json")
            _move_path(old_manifest, backup / "manifest.json")
            if isinstance(old_document, dict):
                for root_name in _document_roots(old_document):
                    if root_name in names or root_name == "manifest.json":
                        continue
                    stale = final / root_name
                    if stale.exists():
                        backed.append(root_name)
                        _move_path(stale, backup / root_name)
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
            mark_installed(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            _move_path(source, target)
            copied.append(name)
        _verify_manifest(final, document, "опубликованный набор")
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
    """Опубликовать доказанный набор с проверкой манифеста и откатом.

    Полный набор готовится рядом с `final`; prepared и итоговый `final`
    проверяются по `manifest.files` (наличие, размер, SHA-256), пока backup
    ещё сохранён. Старый `manifest.json` убирается в backup первым, новый
    ставится последним, `pairs.json` — предпоследним. Публикации и прямая
    запись `final` сериализуются ОС-блокировкой рядом с ним. Прерванная
    публикация оставляет детерминированный `<final>.publish-work`; следующий
    `publish` или прямая запись `gen pair` под lock восстанавливает старое
    состояние из backup или признаёт уже установленный набор, если он
    подтверждён манифестом. До следующего такого запуска `final` остаётся без
    положительного манифеста (если старый был перенесён в backup).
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
    names = list(dict.fromkeys([
        *PUBLISHED, *indexed, *_document_roots(document)]))
    for name in indexed:
        if not (staging_dir / name).exists():
            raise RamDiskError(
                "индекс ссылается на отсутствующий путь: %s" % name)
    names = _ordered_names(
        [name for name in names if (staging_dir / name).exists()])
    from .pair import index as pair_index

    for name in names:
        try:
            pair_index.resolve_within(
                staging_dir, staging_dir / name, "путь публикации")
        except pair_index.PairIndexError as error:
            raise RamDiskError(str(error)) from error
    final = Path(final)
    final.parent.mkdir(parents=True, exist_ok=True)
    with publish_lock(final):
        _recover_stale_publish(final)
        work, prepared, backup = _prepare_publish(staging_dir, names, final)
        return _install_published(
            work, prepared, backup, final, names, document)
