"""Паритет с исходным генератором: то, что легко потерять при переносе.

Два стража:

* каждый вид из дескрипторов собирает матрицу без падения (слоты, типы,
  значения стилей, минимальные дети);
* каждая ссылка `refPool` указывает на служебный объект, который мы умеем
  собрать (`update_dbcfg.json`), иначе ссылки висят в пустоте.
"""

import unittest

from xgen.cases import helpers


class MatrixGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from xgen import generate
        from xgen.model import platform, xdto

        cls.generate = generate
        cls.model = xdto.XDToModel.from_platform_bin(platform.find())

    def test_every_descriptor_builds(self):
        for kind in sorted(self.generate.descriptors()):
            with self.subTest(kind=kind):
                pairs = self.generate.matrix(self.model, kind, kind + "_Guard",
                                             limit=1)
                self.assertGreaterEqual(len(pairs), 1)

    def test_ref_pool_is_resolvable(self):
        import json

        from xgen import paths

        rules = json.loads((paths.TEMPLATES / "matrix_rules.json")
                           .read_text(encoding="utf-8"))
        known = helpers.ref_names()
        missing = sorted({ref for refs in (rules.get("refPool") or {}).values()
                          for ref in refs if ref not in known})
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
