"""Безопасная уборка рабочих каталогов: только разрешённые корни."""

import shutil
import tempfile
import unittest
from pathlib import Path

from xgen import paths, workdir


class SafeRemove(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.work = self.root / "work"
        self.work.mkdir()
        (self.work / "file.txt").write_text("x", encoding="utf-8")

    def test_removes_inside_temp(self):
        self.assertTrue(workdir.remove(self.work))
        self.assertFalse(self.work.exists())

    def test_keep(self):
        self.assertFalse(workdir.remove(self.work, keep=True))
        self.assertTrue(self.work.exists())

    def test_protected_path(self):
        target = self.root / "target"
        target.mkdir()
        inside = target / "work"
        inside.mkdir()
        self.assertFalse(workdir.remove(inside, protect=(target,)))
        self.assertTrue(inside.exists())

    def test_outside_roots(self):
        # `data/` проекта не входит в разрешённые корни.
        outside = paths.PROJECT_ROOT / "data" / "kinds"
        ok, reason = workdir.is_safe(outside)
        self.assertFalse(ok, reason)

    def test_root_itself(self):
        temp_root = Path(tempfile.gettempdir())
        ok, reason = workdir.is_safe(temp_root)
        self.assertFalse(ok, reason)


if __name__ == "__main__":
    unittest.main()
