"""Проверка «минимально загружаемых без контроля» через Конфигуратор.

Пустая ИБ создаётся ``1cv8.exe CREATEINFOBASE`` (без ``ibcmd``), загрузка
идёт ``DESIGNER /LoadConfigFromFiles ... -NoCheck``, выгрузка —
``/DumpConfigToFiles -Format Hierarchical``. Это работает с 8.3.20.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from ..errors import XgenError
from ..platform import designer as designer_platform
from ..platform import ibcmd as platform
from ..proof import digest, manifest

ROUNDS = ("CREATEINFOBASE -> DESIGNER /LoadConfigFromFiles -NoCheck -> "
          "/DumpConfigToFiles (1); single round")


class MinimalVerifyError(XgenError):
    """Проверка минимально загружаемого набора не удалась."""


def _files(tree: Path) -> list[dict]:
    return [{"path": path, "size": len(data),
             "sha256": digest.sha256(data)}
            for path, data in digest.tree_files(tree).items()]


def verify(designer_exe, tree, work, *, set_name: str,
           platform_version: str, xml_version: str) -> dict:
    work = Path(work).resolve()
    tree = Path(tree).resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    inputs = digest.tree_digest(tree)
    sha = platform.sha256(designer_exe)
    database = work / "ib"
    try:
        designer_platform.create_infobase(designer_exe, work / "create",
                                          database)
        designer_platform.load_unchecked(designer_exe, work / "load",
                                         database, tree)
    except designer_platform.DesignerError as error:
        return _document(
            set_name, platform_version, xml_version, sha, inputs, [],
            status="platform_refused", refusal=str(error)[:300])
    try:
        designer_platform.dump_config(designer_exe, work / "dump",
                                      database, work / "export")
    except designer_platform.DesignerError as error:
        raise MinimalVerifyError("DumpConfigToFiles: %s" % error) from error
    document = _document(
        set_name, platform_version, xml_version, sha, inputs,
        _files(tree), status="platform_accepted", refusal=None)
    document["export_files"] = _files(work / "export")
    return document


def _document(set_name, platform_version, xml_version, sha, inputs,
              files, *, status, refusal) -> dict:
    document = manifest.build(
        set_name, "mixed", platform_version=platform_version,
        xml_version=xml_version, ibcmd_sha256=None,
        inputs_sha256=inputs, files=files, cf=None, variants=[],
        status=status, rounds=ROUNDS, refusal=refusal)
    document["evidence"]["tool"] = "DESIGNER"
    document["evidence"]["designer_sha256"] = sha
    return document
