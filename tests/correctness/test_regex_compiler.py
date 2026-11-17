# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты компилятора регекс-AST → байткод (слой 7).

Проверяем: структуру выпущенного байткода (через дизассемблер), ЛИНЕЙНЫЙ размер на больших границах
`{n,m}` (счётчиком, не разворотом), жадный/ленивый/притяжательный режимы, разрешение именованных ссылок
в номера, стресс за инструкции. Матчинг (что паттерн реально совпадает как надо) — следующая ступень,
матчер-ВМ; здесь только корректность компиляции.
"""

import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.regex import compile
from typhon_light.regex.bytecode import disasm

B = 10 ** 7


def prog(pattern, serotonin=B):
    return compile(Serotonin(serotonin), pattern)


def dis(pattern, serotonin=B):
    return disasm(compile(Serotonin(serotonin), pattern))


class TestCompileBasic(unittest.TestCase):
    def test_concat(self):
        self.assertEqual(dis("abc"),
                         ["0: save 0", "1: char 'a'", "2: char 'b'", "3: char 'c'",
                          "4: save 1", "5: match"])

    def test_top_wraps_group0(self):
        # всё совпадение всегда обёрнуто save 0 … save 1 ; match
        d = dis("x")
        self.assertEqual(d[0], "0: save 0")
        self.assertTrue(d[-2].endswith("save 1"))
        self.assertTrue(d[-1].endswith("match"))

    def test_alternation_chain(self):
        self.assertEqual(dis("a|b|c"),
                         ["0: save 0", "1: split 2 4", "2: char 'a'", "3: jmp 8",
                          "4: split 5 7", "5: char 'b'", "6: jmp 8", "7: char 'c'",
                          "8: save 1", "9: match"])

    def test_capturing_group_slots(self):
        # группа k → слоты 2k и 2k+1
        self.assertEqual(dis("(ab)"),
                         ["0: save 0", "1: save 2", "2: char 'a'", "3: char 'b'",
                          "4: save 3", "5: setlast 1", "6: save 1", "7: match"])

    def test_noncapturing_no_save(self):
        d = dis("(?:ab)")
        self.assertFalse(any("save 2" in line for line in d))   # незахватная — без save группы


class TestCompileQuantifiers(unittest.TestCase):
    def test_star_greedy_vs_lazy(self):
        # жадный: split предпочитает тело; ленивый — выход (порядок целей split меняется).
        # mark стоит перед split (защита от пустого цикла), поэтому split — на индексе 2.
        self.assertEqual(dis("a*")[2], "2: split 3 6")    # тело(3) раньше выхода(6)
        self.assertEqual(dis("a*?")[2], "2: split 6 3")   # выход(6) раньше тела(3)

    def test_plus_loops_back(self):
        # mark/progress — защита от пустого цикла; split возвращается на тело (greedy)
        self.assertEqual(dis("a+"),
                         ["0: save 0", "1: mark 0", "2: char 'a'", "3: progress 0 5",
                          "4: split 1 5", "5: save 1", "6: match"])

    def test_opt(self):
        self.assertEqual(dis("a?"),
                         ["0: save 0", "1: split 2 3", "2: char 'a'", "3: save 1", "4: match"])

    def test_counted_uses_one_body_copy(self):
        # {2,4} — счётчиком: ровно ОДНА инструкция char 'a', а не четыре
        d = dis("a{2,4}")
        self.assertEqual(sum(1 for line in d if "char 'a'" in line), 1)
        self.assertEqual(prog("a{2,4}").ncounters, 1)
        self.assertTrue(any("zero" in line for line in d))
        self.assertTrue(any("cmplt" in line for line in d))
        self.assertTrue(any("cmpge" in line for line in d))

    def test_open_upper_is_exactly_plus_star(self):
        # {n,} (n>=2) раскладывается в e{n} (обязательно, конечный счётчик) · e* (с защитой):
        # → есть zero/cmpge (обязательная часть), есть mark/progress (звезда), две копии тела
        d = dis("a{3,}")
        self.assertEqual(sum(1 for line in d if "char 'a'" in line), 2)
        self.assertTrue(any("zero" in line for line in d))
        self.assertTrue(any("cmpge 0 3" in line for line in d))
        self.assertTrue(any("mark" in line for line in d))
        self.assertTrue(any("progress" in line for line in d))
        self.assertFalse(any("cmplt" in line for line in d))   # exactly использует cmpge, не cmplt


class TestCompileLinearSize(unittest.TestCase):
    def test_huge_bounds_stay_tiny(self):
        # ключевое: {1000000} НЕ разворачивается — байткод остаётся крошечным
        self.assertLess(len(prog("a{1000000}").code), 20)
        self.assertLess(len(prog("a{500,1000000}").code), 20)
        self.assertLess(len(prog("(abc){999999}").code), 30)


class TestCompileSpecial(unittest.TestCase):
    def test_possessive_is_atomic(self):
        # x*+ компилируется в атомарную обёртку вокруг жадного x*
        d = dis("a*+")
        self.assertTrue(any(line.strip().startswith("1: atomic") for line in d))

    def test_atomic_group(self):
        d = dis("(?>a)")
        self.assertTrue(any("atomic" in line for line in d))

    def test_conditional(self):
        self.assertEqual(dis("(a)(?(1)x|y)"),
                         ["0: save 0", "1: save 2", "2: char 'a'", "3: save 3", "4: setlast 1",
                          "5: cond 1 8", "6: char 'x'", "7: jmp 9", "8: char 'y'",
                          "9: save 1", "10: match"])

    def test_lookahead_subprogram(self):
        d = dis("(?=ab)c")
        self.assertTrue(any("look False False" in line for line in d))   # вперёд, положительный

    def test_lookbehind_subprogram(self):
        d = dis("(?<=ab)c")
        self.assertTrue(any("look True False" in line for line in d))    # назад, положительный


class TestCompileRefs(unittest.TestCase):
    def test_numbered_backref(self):
        d = dis(r"(a)\1")
        self.assertTrue(any("backref 1" in line for line in d))

    def test_named_backref_resolved_to_index(self):
        # (?P=n) → backref по НОМЕРУ группы (имя разрешено в компиляторе)
        d = dis(r"(?P<n>a)(?P=n)")
        self.assertTrue(any("backref 1" in line for line in d))

    def test_named_conditional_resolved(self):
        d = dis(r"(?P<n>a)(?(n)x|y)")
        self.assertTrue(any("cond 1" in line for line in d))


class TestCompileSerotoninAndMeta(unittest.TestCase):
    def test_stresses_serotonin(self):
        f = Serotonin(B)
        compile(f, "abc")
        self.assertLess(f.remaining, B)

    def test_group_count_in_program(self):
        self.assertEqual(prog("(a)(b)(?:c)(d)").ngroups, 3)

    def test_all_phase_a_patterns_compile(self):
        from tests.correctness.test_regex_realworld import PHASE_A
        for name, pat in PHASE_A:
            with self.subTest(pattern=name):
                p = compile(Serotonin(10 ** 8), pat)
                self.assertGreater(len(p.code), 0)


if __name__ == "__main__":
    unittest.main()
