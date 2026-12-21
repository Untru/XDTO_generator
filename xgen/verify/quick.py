"""Быстрая проверка: импорт -> один экспорт, без второго круга и `.cf`.

Нужна для набора из многих маленьких конфигураций (`Configuration`), где
полный `round_trip` из пяти запусков платформы занимает десятки секунд на
каждую. Статус `platform_accepted`: платформа приняла дерево и выгрузила
его обратно; побитовая идентичность двух кругов здесь не проверяется.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from ..errors import XgenError
from ..platform import ibcmd as platform
from ..platform import load
from ..proof import digest, manifest

ROUNDS = "import -> export (1); single round, no cf reload"


class QuickVerifyError(XgenError):
    """Быстрая проверка не смогла выполнить импорт/экспорт."""


def verify(ibcmd: Path, tree, work, *, set_name: str, platform_version: str,
           xml_version: str, designer_exe=None) -> dict:
    work = Path(work).resolve()
    tree = Path(tree).resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    inputs = digest.tree_digest(tree)

    ok, output = load.load_tree(ibcmd, designer_exe, work, tree, work / "ib")
    if not ok:
        return manifest.build(
            set_name, "mixed", platform_version=platform_version,
            xml_version=xml_version, ibcmd_sha256=platform.sha256(ibcmd),
            inputs_sha256=inputs, files=[], cf=None, variants=[],
            status="platform_refused", rounds=ROUNDS,
            refusal=platform.first_error(output))

    ok, output = platform.export_config(ibcmd, work, work / "ib",
                                        work / "export")
    if not ok:
        raise QuickVerifyError("export(1): %s" % platform.first_error(output))

    files = [{"path": path, "size": len(data),
              "sha256": digest.sha256(data)}
             for path, data in digest.tree_files(work / "export").items()]
    return manifest.build(
        set_name, "mixed", platform_version=platform_version,
        xml_version=xml_version, ibcmd_sha256=platform.sha256(ibcmd),
        inputs_sha256=inputs, files=files, cf=None, variants=[],
        status="platform_accepted", rounds=ROUNDS)
