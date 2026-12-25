"""Бюджеты архитектуры: размеры, зависимости, запрещённые приёмы."""

import ast
import re
import sys
import unittest

from xgen import paths

MAX_MODULE_LINES = 1500
MAX_KEY_MODULE_LINES = 3000
# Увеличен с 16 500 до 20 000: профиль форм, проверка полноты по версии
# платформы, состояние загрузки формы, интерпретатор правил элементов и
# проверки перед записью форм/тел (PR #3), перерасчёты и измерения, корневые
# тела конфигурации/Interface, домен Color, проверка и публикация корневых
# пар. Затем увеличен до 25 000: свойства color/font/picture элементов форм
# и версионные правила их сериализации, исправления Cube.Dimension, sheets
# и coverage. Бюджет расширен вместо сжатия кода.
MAX_TOTAL_LINES = 25000

# Модули, которые разделять вредно: у них одна ответственность, а швы
# проходят через общий контекст (правила матрицы, домены, модель вида).
# Список — исключение из общего бюджета, а не норма: новый модуль сюда
# попадает только с обоснованием в ARCHITECTURE.md §Бюджеты.
KEY_MODULES = frozenset({
    "xgen/cases/variants.py",       # матрица: свойство, пара, зависимости
    "xgen/pair/matrix.py",          # парная матрица: виды, стороны, excluded
    "xgen/generate.py",             # сборка объекта из шаблона
    "xgen/values.py",               # реестр доменов значений
    "xgen/coverage.py",             # карта покрытия
})

ABSOLUTE_PATH = re.compile(r"(?<![\w])[A-Za-z]:[\\/]")
STDLIB = set(sys.stdlib_module_names)


def modules():
    return sorted(paths.PROJECT_ROOT.glob("xgen/**/*.py"))


def relative(path) -> str:
    return path.relative_to(paths.PROJECT_ROOT).as_posix()


def module_budget(path) -> int:
    return (MAX_KEY_MODULE_LINES if relative(path) in KEY_MODULES
            else MAX_MODULE_LINES)


class Sizes(unittest.TestCase):
    def test_module_budget(self):
        for path in modules():
            with self.subTest(module=path.name):
                lines = len(path.read_text(encoding="utf-8").splitlines())
                self.assertLessEqual(lines, module_budget(path),
                                     "%s: %d строк" % (path, lines))

    def test_key_modules_exist(self):
        """Список исключений не должен накапливать мёртвые имена."""
        known = {relative(path) for path in modules()}
        for name in sorted(KEY_MODULES):
            self.assertIn(name, known, "нет ключевого модуля %s" % name)

    def test_total_budget(self):
        total = sum(len(path.read_text(encoding="utf-8").splitlines())
                    for path in modules())
        self.assertLessEqual(total, MAX_TOTAL_LINES, "ядро: %d строк" % total)


class Dependencies(unittest.TestCase):
    def test_only_stdlib_and_xgen(self):
        for path in modules():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    if node.level:
                        continue
                    names = [(node.module or "").split(".")[0]]
                else:
                    continue
                for name in names:
                    self.assertTrue(name in STDLIB or name == "xgen",
                                    "%s: внешний импорт %s" % (path.name, name))

    def test_no_sys_path(self):
        for path in modules():
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("sys.path", text, path.name)

    def test_no_absolute_paths(self):
        for path in modules():
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(ABSOLUTE_PATH.search(text), path.name)


class Style(unittest.TestCase):
    def test_every_module_has_docstring(self):
        for path in modules():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            self.assertTrue(ast.get_docstring(tree), path.name)

    def test_no_literal_xml_blobs(self):
        """Большие XML-строки должны жить в data/, а не в коде."""
        for path in modules():
            text = path.read_text(encoding="utf-8")
            for match in re.finditer(r'"([^"\n]{200,})"', text):
                fragment = match.group(1)
                self.assertNotIn("</", fragment,
                                 "%s: XML-блоб в коде" % path.name)


if __name__ == "__main__":
    unittest.main()
