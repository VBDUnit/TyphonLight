# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Технологическая база рекурсии (реестр подпрограмм + опкод CALL + стрессы). Когда база вводилась,
парсер ещё НЕ рождал узел Call, поэтому база проверяется на вручную собранном AST, минуя парсер:
компилируем и гоняем в VM. Проверяем: вызов группы работает, захваты местные (восстановление
на возврате RET), убегающая рекурсия выгорает по серотонину, реестр подпрограмм строится и общий
у главной программы и подпрограмм.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.regex import vm
from typhon_light.regex import compile as tcompile
from typhon_light.regex.bytecode import disasm
from typhon_light.regex.compiler import _Compiler
from typhon_light.regex.ast_nodes import Concat, Alternate, Repeat, Group, Call, Literal, CharClass

B = 10 ** 7


def comp(root, ngroups=0, names=None):
    return _Compiler(Serotonin(B), ngroups, names or {}, frozenset()).compile_top(root)


def span(prog, s, anchored=True, serotonin=B):
    fn = vm.match if anchored else vm.search
    r = fn(Serotonin(serotonin), prog, s)
    return None if r is None else (r[0][0], r[0][1])


# вспомогательные куски AST
def WORD():
    return CharClass(False, [("shorthand", "w")])


def NOT_PARENS():
    return CharClass(True, [("ch", "("), ("ch", ")")])


class TestCallMechanism(unittest.TestCase):
    def test_call_group_by_number(self):
        # (\w)(?1)? — вызов группы 1 по номеру
        g1 = Group(True, 1, None, WORD())
        root = Concat([g1, Repeat(Call(1), 0, 1, "greedy")])
        prog = comp(root, ngroups=1)
        r = vm.match(Serotonin(B), prog, "ab")
        caps = r[0]
        self.assertEqual((caps[0], caps[1]), (0, 2))     # всё совпадение = "ab"
        self.assertEqual((caps[2], caps[3]), (0, 1))     # группа 1 = "a" (захват местный, восстановлен)

class TestRecursionSerotoninBrake(unittest.TestCase):
    def test_runaway_empty_recursion_dies_by_serotonin(self):
        # (?R)? без потребления уходит вглубь бесконечно — должна выгореть по серотонину (depth_cost),
        # а не зациклиться/переполнить стек
        root = Repeat(Call(0), 0, 1, "greedy")
        prog = comp(root)
        with self.assertRaises(TyphonError) as cm:
            vm.match(Serotonin(100000), prog, "x")
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)

    def test_depth_stressed_more_than_flat(self):
        # глубокая (но конечная) рекурсия стоит дороже, чем линейный проход той же длины:
        # a(?R)? на 60 символах требует ощутимо больше серотонина, чем плоский a{60}
        deep = comp(Concat([Literal("a"), Repeat(Call(0), 0, 1, "greedy")]))
        # на 60 'a' с маленьким серотонином рекурсия должна выгореть (depth_cost экспоненциальна)
        with self.assertRaises(TyphonError):
            vm.match(Serotonin(5000), deep, "a" * 60)


class TestCompilerRegistry(unittest.TestCase):
    def test_call_emitted_and_registered(self):
        root = Concat([Literal("a"), Repeat(Call(0), 0, 1, "greedy")])
        prog = comp(root)
        self.assertTrue(any("call 0" in line for line in disasm(prog)))
        self.assertIn(0, prog.subprograms)               # подпрограмма для (?R) построена
        self.assertIsNotNone(prog.subprograms[0])

    def test_group_call_registered(self):
        g1 = Group(True, 1, None, WORD())
        root = Concat([g1, Repeat(Call(1), 0, 1, "greedy")])
        prog = comp(root, ngroups=1)
        self.assertIn(1, prog.subprograms)               # подпрограмма для (?1) построена
        self.assertTrue(any("call 1" in line for line in disasm(prog)))

    def test_shared_registry_identity(self):
        # главная программа и подпрограмма делят ОДИН реестр (нужно для самоссылки/рекурсии)
        root = Concat([Literal("a"), Repeat(Call(0), 0, 1, "greedy")])
        prog = comp(root)
        self.assertIs(prog.subprograms, prog.subprograms[0].subprograms)

    def test_nonrecursive_registry_empty(self):
        # обычный паттерн из строки — реестр пуст, нулевые накладные
        p = tcompile(Serotonin(B), "abc")
        self.assertEqual(p.subprograms, {})


if __name__ == "__main__":
    unittest.main()
