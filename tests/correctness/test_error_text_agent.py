# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тексты ошибок, видимые агенту: английские, в духе Python, без внутренних подробностей.

Проверяется прогоном языка — то, что агент реально получает, а не литералы в коде:
модули печатаются как в Python, имена типов в текстах питоновские, встроенные имена Python
отвергаются как `blocked`, а не «not defined», отладочный текст (`debug`) не пересекает
границу процесса.
"""

import re
import unittest

import typhon_light
from typhon_light import ErrorKind, TyphonError

КИРИЛЛИЦА = re.compile("[\u0400-\u04FF]")
ЗАПАС = 3_000_000


def _выполнить(исходник, запас=ЗАПАС):
    return typhon_light.run(исходник, запас, DANGER_run_in_current_process=True)


class ЖиваяПроба(unittest.TestCase):
    """То, что агент встречает ПЕРВЫМ, — прогоном, а не чтением кода."""

    ПРОБЫ = ["[1,2][5]", "{1:2}[9]", "'a' + 1", "len(1)", "for x in 5:\n    x", "1 // 0",
             "int('x')", "[].pop()", "a, b = [1]", "(5).foo", "5()", "'abc'[1:2:0]", "x",
             "{[1]: 2}", "float('x')", "'a' * 'b'", "abs('a')", "sorted([1,'a'])", "max([])",
             "'{}'.format()", "chr(-1)", "Decimal('x')", "tre.compile('(')", "range(1,2,0)",
             "'a'.index('z')", "[1].remove(9)", "getattr", "'abc'['a':2]",
             "list(zip([1], 5))", "list(enumerate(5))", "[1] + 5", "bytes(1.5)",
             "n = 0\ndef f():\n    n = n + 1\nf()", "i=0\nwhile i<10**9:\n    i=i+1",
             "f = lambda x: x", "import os", "class A:\n    pass", "'%d' % 5"]

    def test_modules_print_like_python(self):
        """`str(math)` агент видит напрямую — раньше это было «<модуль math>»."""
        self.assertEqual(_выполнить("str(math)").value, "<module 'math'>")
        self.assertEqual(_выполнить("str(tre)").value, "<module 'tre'>")

    def test_type_names_in_texts_are_pythonic(self):
        """Имя типа в тексте (подставляется через `type_name()`) — питоновское."""
        r = _выполнить("'a' + 1")
        self.assertIn("'str'", r.error.message)
        self.assertIn("'int'", r.error.message)


class ВстроенныеPython(unittest.TestCase):
    """Эталон, п. 8: имя, которое есть в Python, но нет здесь, — `blocked`, а не «not defined».

    Прежнее решение («запрещённое имя не определено, чтобы агент не отличал фильтр от опечатки»)
    ОТМЕНЕНО. О `next` сказать «name 'next' is not defined» — ложь, выдающая подмену: каждый
    питонист знает, что `next` определён."""

    def test_python_builtins_are_blocked(self):
        for имя in ("vars", "next", "open", "ExceptionGroup", "__import__", "setattr"):
            r = _выполнить(имя)
            self.assertFalse(r.ok)
            self.assertEqual(r.error.kind, ErrorKind.PYTHON_MISMATCH, имя)
            self.assertEqual(r.error.mismatch, "blocked-builtin", имя)
            self.assertIn("blocked", r.error.message, имя)

    def test_a_typo_is_still_a_typo(self):
        """Настоящая опечатка по-прежнему «not defined» — её нет и в Python."""
        for имя in ("someTypo", "нетТакогоИмени", "lenn"):
            r = _выполнить(имя)
            self.assertEqual(r.error.kind, ErrorKind.NAME, имя)
            self.assertIn("is not defined", r.error.message)

    def test_the_list_comes_from_python_itself(self):
        """Из `dir(builtins)`, а не руками: список руками отстал бы от версии интерпретатора."""
        import builtins
        from typhon_light import evaluator
        self.assertEqual(evaluator._ВСТРОЙКИ_PYTHON, frozenset(dir(builtins)))


class DebugНеУезжает(unittest.TestCase):
    """⚠ ГЛАВНАЯ ПРОВЕРКА. Сокрытие держится на СТРУКТУРЕ, а не на аккуратности перевода.

    Debug физически не кладётся в кадр результата. Проверяется через НАСТОЯЩИЙ воркер: без
    этого «не едет» — обещание, а не факт."""

    def test_debug_is_not_in_the_frame_bytes(self):
        """Уровень байтов: секрета нет в упакованном кадре вовсе."""
        from typhon_light.pool import message
        from typhon_light.serotonin import Serotonin
        e = TyphonError(ErrorKind.TYPE, "public text", None, debug="СЕКРЕТ serotonin")
        тело = message.pack_result(Serotonin(10 ** 6), False, None, e)
        self.assertNotIn("СЕКРЕТ".encode("utf-8"), тело)
        self.assertNotIn(b"serotonin", тело)
        self.assertIn(b"public text", тело)

    def test_debug_does_not_cross_a_real_worker(self):
        """Уровень прогона: ошибка с правдой в debug рождается в воркере, агент видит public.

        `'é'.encode('ascii')` — public «encoding failed», а в debug подробность кодека. Через
        воркер должна доехать только первая."""
        r = typhon_light.run("'é'.encode('ascii')", ЗАПАС)          # отдельный процесс
        self.assertFalse(r.ok)
        # номер строки ставит инструкция; через воркер доезжает только public-текст с ним
        self.assertEqual(r.error.message, "line 1: encoding failed")
        self.assertEqual(r.error.debug, "line 1: encoding failed",
                         "debug пересёк границу процесса через воркер")

    def test_in_process_keeps_the_truth(self):
        """Внутри процесса правда в debug на месте — отладка не потеряна."""
        r = _выполнить("'é'.encode('ascii')")
        self.assertEqual(r.error.message, "line 1: encoding failed")
        self.assertIn("не удалось закодировать", r.error.debug)

    def test_internal_crash_keeps_the_truth_in_debug(self):
        """Непредвиденный сбой: public «internal error», а debug — КАКОЙ сбой.

        Первая версия отдавала «internal error» в обоих полях, и отладка теряла всё."""
        from typhon_light import serotonin as S
        исходный = S.Serotonin.stress

        def сломанный(self, n):
            raise ValueError("проба сбоя")
        S.Serotonin.stress = сломанный
        try:
            r = _выполнить("1 + 1")
        finally:
            S.Serotonin.stress = исходный
        self.assertEqual(r.error.message, "internal error")
        self.assertIn("ValueError", r.error.debug)
        self.assertIn("проба сбоя", r.error.debug)


if __name__ == "__main__":
    unittest.main(verbosity=2)
