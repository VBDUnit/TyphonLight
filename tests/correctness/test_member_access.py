# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Чтение и запись членов значений по белым спискам (фундаментная языковая возможность).

Проверяем три уровня:
  1) разрешение напрямую (resolve_member_read/write): стресс, бан подчёркиваний, отсутствие члена;
  2) чтение членов Match через язык (m.string / m.pos / m.endpos);
  3) запись членов на одноразовом пробнике (читать a/b/c, писать a/b, c — нельзя), + составное `+=`.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.evaluator import run_source
from typhon_light.values import DANGER_ops as ops
from typhon_light.values import DANGER_probe as probe
from typhon_light import config


def run(src, serotonin=10 ** 7):
    return run_source(Serotonin(serotonin), src)


class TestResolveDirect(unittest.TestCase):
    def test_read_getter(self):
        f = Serotonin(100)
        g = ops.resolve_member_read(f, probe.PROBE, "a")
        self.assertEqual(g(f), probe.PROBE.a)

    def test_read_unknown_member(self):
        with self.assertRaises(TyphonError) as cm:
            ops.resolve_member_read(Serotonin(100), probe.PROBE, "zzz")
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_read_underscore_banned(self):
        with self.assertRaises(TyphonError) as cm:
            ops.resolve_member_read(Serotonin(100), probe.PROBE, "_secret")
        self.assertEqual(cm.exception.kind, ErrorKind.VALUE)

    def test_write_not_in_whitelist(self):
        with self.assertRaises(TyphonError) as cm:
            ops.resolve_member_write(Serotonin(100), probe.PROBE, "c")   # c читаемый, но НЕ записываемый
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_read_stresses_serotonin(self):
        f = Serotonin(2)
        g = ops.resolve_member_read(f, probe.PROBE, "a")     # списал 1 → остаток 1 (>0, ок)
        with self.assertRaises(TyphonError) as cm:
            g(f)                                             # геттер берёт ещё 1 → 0 ≤ 0 → конец
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


class TestMatchMembers(unittest.TestCase):
    def test_string(self):
        self.assertEqual(run(r'tre.search("ab", "xaby").string'), "xaby")

    def test_pos_endpos(self):
        self.assertEqual(run(r'tre.search("ab", "xaby").pos'), 0)
        self.assertEqual(run(r'tre.search("ab", "xaby").endpos'), 4)

    def test_method_without_parens_is_error(self):
        # имя метода без вызова — НЕ читаемый член
        with self.assertRaises(TyphonError) as cm:
            run(r'tre.search')
        self.assertEqual(cm.exception.kind, ErrorKind.PYTHON_MISMATCH)   # функция — не значение

    def test_flag_constants_now_live(self):
        # tre.I введён на этапе 2 — отдаёт инт (1-в-1 с питоном: re.I == 2)
        self.assertEqual(run(r'tre.I'), 2)
        self.assertEqual(run(r'tre.IGNORECASE'), 2)


class TestProbeWrite(unittest.TestCase):
    def setUp(self):
        self._probe_flag = config.EXPOSE_PROBE
        config.EXPOSE_PROBE = True                              # языковое имя `probe` нужно этим тестам
        probe.PROBE.a, probe.PROBE.b, probe.PROBE.c = 1, 2, 3   # сброс singleton между тестами

    def tearDown(self):
        config.EXPOSE_PROBE = self._probe_flag                 # вернуть как было (в работе выключен)

    def test_read_all_three(self):
        self.assertEqual(run(r'probe.a'), 1)
        self.assertEqual(run(r'probe.b'), 2)
        self.assertEqual(run(r'probe.c'), 3)

    def test_write_allowed(self):
        self.assertEqual(run('probe.a = 5\nprobe.a'), 5)
        self.assertEqual(run('probe.b = 7\nprobe.b'), 7)

    def test_write_forbidden_member(self):
        with self.assertRaises(TyphonError) as cm:
            run('probe.c = 9')
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_augmented_on_writable(self):
        self.assertEqual(run('probe.b = 10\nprobe.b += 3\nprobe.b'), 13)

    def test_augmented_property_reads_before_rhs(self):
        self.assertEqual(run('def rhs(): probe.b = 100; return 5\nprobe.b += rhs()\nprobe.b'), 7)

    def test_augmented_on_readonly_fails(self):
        with self.assertRaises(TyphonError) as cm:
            run('probe.c += 1')                                # c читается, но не пишется
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_aliasing(self):
        # две ссылки на один объект видят изменение (ссылочная семантика записи)
        self.assertEqual(run('x = probe\nx.a = 42\nprobe.a'), 42)


class TestImmutableAndAbsent(unittest.TestCase):
    def _kind(self, src, kind):
        with self.assertRaises(TyphonError) as cm:
            run(src)
        self.assertEqual(cm.exception.kind, kind, "ожидался %s на %r" % (kind, src))

    def test_string_has_no_members(self):
        self._kind(r'"abc".foo', ErrorKind.TYPE)        # нет такого читаемого члена
        self._kind(r'"abc".upper', ErrorKind.PYTHON_MISMATCH)   # метод без скобок — не значение

    def test_string_member_write_rejected(self):
        self._kind('s = "abc"\ns.foo = 1', ErrorKind.TYPE)

    def test_int_has_no_members(self):
        self._kind(r'(5).foo', ErrorKind.TYPE)


if __name__ == "__main__":
    unittest.main()
