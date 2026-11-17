# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Интеграция слоя 8 ЧЕРЕЗ ПУБЛИЧНЫЙ `run` (а не покомпонентно — это покрыто юнит-тестами слоёв).

Проверяется связка целиком через настоящий процесс-исполнитель:
  • маршалинг всех закрытых типов и СОХРАНЕНИЕ ТОПОЛОГИИ ссылок (общие, само- и взаимные циклы) через
    реальную границу процесса;
  • ЭКВИВАЛЕНТНОСТЬ РЕЖИМОВ: один исходник в отдельном процессе и в текущем даёт то же значение и тот же
    ВИД ошибки (но НЕ тот же остаток серотонина — в процессе он всегда меньше из-за платы за перевозку);
  • асимметрия остатка серотонина между режимами (почему сравнивать по остатку нельзя);
  • поведение пула под конкуренцией: много одновременных запусков завершаются корректно.

Запас серотонина везде заведомо большой — чтобы расхождение режимов не маскировалось выгоранием (порог
выгорания по режимам разный, это нормально и отдельно проверяется в асимметрии)."""

import asyncio
import os
import sys
import unittest
from decimal import Decimal

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from typhon_light import run, run_async, analyze, ErrorKind
from typhon_light.api import _shutdown

BIG = 50_000_000


class _Base(unittest.TestCase):
    def tearDown(self):
        _shutdown()


class TestMarshalingThroughProcess(_Base):
    """Значения, произведённые программой, доезжают наружу 1 в 1 через настоящий процесс."""

    def test_scalar_battery(self):
        cases = [
            ("None", None),
            ("True", True),
            ("False", False),
            ("0", 0),
            ("-7", -7),
            ("10 ** 50", 10 ** 50),                 # огромное целое
            ("3.14", 3.14),
            ("1e400", float("inf")),                # бесконечность как float
            ("'строка с юникодом — ✓'", "строка с юникодом — ✓"),
            ("''", ""),
        ]
        for src, expected in cases:
            r = run(src, BIG)
            self.assertTrue(r.ok, "%s -> %s" % (src, None if r.ok else r.error.kind))
            self.assertEqual(r.value, expected, src)

    def test_container_battery(self):
        cases = [
            ("[1, 2, 3]", [1, 2, 3]),
            ("(1, 'a', None)", (1, "a", None)),
            ("{'a': 1, 'b': [2, 3]}", {"a": 1, "b": [2, 3]}),
            ("[[1], [2, [3, [4]]]]", [[1], [2, [3, [4]]]]),
            ("[x * x for x in [1, 2, 3, 4]]", [1, 4, 9, 16]),
            ("{k: len(k) for k in ['a', 'bb', 'ccc']}", {"a": 1, "bb": 2, "ccc": 3}),
            ("{1, 2, 3}", {1, 2, 3}),
            ("{1, 2, 3} | {3, 4, 5}", {1, 2, 3, 4, 5}),
            ("{x * x for x in [1, 2, 3, 2]}", {1, 4, 9}),
            ("set()", set()),
            ("{'a': {1, 2}, 'b': [{3, 4}]}", {"a": {1, 2}, "b": [{3, 4}]}),
        ]
        for src, expected in cases:
            r = run(src, BIG)
            self.assertTrue(r.ok, "%s -> %s" % (src, None if r.ok else r.error.kind))
            self.assertEqual(r.value, expected, src)

    def test_empty_and_edge_containers(self):
        cases = [
            ("[]", []),
            ("{}", {}),
            ("()", ()),
            ("[[], {}, ()]", [[], {}, ()]),
            ("{'k': []}", {"k": []}),
        ]
        for src, expected in cases:
            r = run(src, BIG)
            self.assertTrue(r.ok, "%s -> %s" % (src, None if r.ok else r.error.kind))
            self.assertEqual(r.value, expected, src)

    def test_decimal_and_huge_int_via_inputs(self):        # Decimal в языке литералом не построить — прогоняем как ВХОД через процесс
        r = run("x", BIG, inputs={"x": Decimal("1.50")})
        self.assertTrue(r.ok)
        self.assertEqual(r.value, Decimal("1.50"))
        self.assertIsInstance(r.value, Decimal)
        r = run("x + 1", BIG, inputs={"x": 10 ** 60})
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 10 ** 60 + 1)


class TestTopologyThroughProcess(_Base):
    """Совместное владение и циклы переживают перевозку через процесс."""

    def test_shared_reference(self):
        r = run("a = [1, 2]\n[a, a]", BIG)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, [[1, 2], [1, 2]])
        self.assertIs(r.value[0], r.value[1])          # одна ссылка, не две копии

    def test_self_cycle(self):
        r = run("a = []\na.append(a)\na", BIG)
        self.assertTrue(r.ok)
        self.assertIs(r.value[0], r.value)             # список содержит сам себя

    def test_mutual_cycle(self):
        # ВОЗВРАЩАЕМ структуру напрямую (a содержит b, b содержит a). Оборачивать в новую коллекцию
        # нельзя — построение коллекции считает стоимость полной развёрткой и цикл выжигает серотонин
        # (см. test_wrapping_a_cycle_burns_by_design). Возврат же идёт через from_typhon с дедупом.
        r = run("a = []\nb = []\na.append(b)\nb.append(a)\na", BIG)
        self.assertTrue(r.ok)
        self.assertIs(r.value[0][0], r.value)          # a -> b -> a: тождество сохранено

    def test_wrapping_a_cycle_burns_by_design(self):
        # Построение НОВОЙ коллекции вокруг циклической структуры считает стоимость без дедупа —
        # цикл намеренно выжигает серотонин (безопасный конечный отказ, не переполнение стека).
        r = run("a = []\na.append(a)\n[a]", BIG)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_shared_inside_dict(self):
        r = run("a = [1]\n{'x': a, 'y': a}", BIG)
        self.assertTrue(r.ok)
        self.assertIs(r.value["x"], r.value["y"])

    def test_input_internal_topology_preserved(self):
        # Тождество ВНУТРИ одного входного значения переживает перевозку.
        s = [1, 2]
        r = run("[x[0] is x[1], x]", BIG, inputs={"x": [s, s]})
        self.assertTrue(r.ok)
        self.assertTrue(r.value[0])                    # x[0] is x[1] внутри песочницы
        self.assertIs(r.value[1][0], r.value[1][1])    # и в выданном наружу значении

    def test_shared_across_inputs_preserved(self):
        # Один объект, пришедший в РАЗНЫХ входах, остаётся общим внутри песочницы — в обоих режимах
        # (топология входа теперь зеркалит топологию выхода).
        s = [1, 2]
        for danger in (False, True):
            r = run("x is y", BIG, inputs={"x": s, "y": s}, DANGER_run_in_current_process=danger)
            self.assertTrue(r.ok, "danger=%s" % danger)
            self.assertTrue(r.value, "общий вход разошёлся на копии, danger=%s" % danger)
        r = run("[x, y]", BIG, inputs={"x": s, "y": s})
        self.assertTrue(r.ok)
        self.assertIs(r.value[0], r.value[1])          # одна ссылка и в выданном наружу значении


# Один исходник в обоих режимах должен дать одинаковый итог по значению / виду ошибки.
_EQUIV_OK = [
    "2 + 3 * 4",
    "'ab' + 'cd'",
    "[1, 2, 3][1]",
    "{'k': 5}['k']",
    "len('abcde')",
    "[x + 1 for x in [10, 20]]",
    "(1, 2) + (3,)",
    "'a,b,c'.split(',')",
    "[[1, 2], [3, 4]][1][0]",
    "{'n': [1, 2, 3]}['n'][2]",
    "len([x for x in [1, 2, 3, 4] if x > 2])",
    "tre.findall('\\\\d', 'a1b2')",                    # регекс через язык (в процессе — в исполнителе)
    "tre.sub('\\\\d', 'X', 'a1b2')",
]
_EQUIV_ERR = [
    ("1 / 0", ErrorKind.ZERO_DIVISION),
    ("nope_undefined", ErrorKind.NAME),
    ("[1, 2][9]", ErrorKind.INDEX),
    ("{}['missing']", ErrorKind.KEY),
    ("1 + 'a'", ErrorKind.TYPE),
    ("(1, 2", ErrorKind.SYNTAX),
]


class TestCrossModeEquivalence(_Base):
    """Значение и ВИД ошибки совпадают между процессом и текущим процессом (остаток серотонина — нет)."""

    def test_success_values_match(self):
        for src in _EQUIV_OK:
            proc = run(src, BIG)
            cur = run(src, BIG, DANGER_run_in_current_process=True)
            self.assertTrue(proc.ok and cur.ok, "%s: ok=%s/%s" % (src, proc.ok, cur.ok))
            self.assertEqual(proc.value, cur.value, "значение разошлось: %s" % src)

    def test_error_kinds_match(self):
        for src, kind in _EQUIV_ERR:
            proc = run(src, BIG)
            cur = run(src, BIG, DANGER_run_in_current_process=True)
            self.assertFalse(proc.ok or cur.ok, "%s неожиданно ок" % src)
            self.assertEqual(proc.error.kind, kind, "процесс: %s" % src)
            self.assertEqual(cur.error.kind, kind, "текущий: %s" % src)
            self.assertEqual(proc.error.kind, cur.error.kind, "вид ошибки разошёлся: %s" % src)


class TestSerotoninAsymmetry(_Base):
    """В отдельном процессе остаток серотонина МЕНЬШЕ (плата за перевозку) — поэтому по нему не сравнивают."""

    def test_process_leaves_less_than_current(self):
        src = "[x * x for x in [1, 2, 3, 4, 5]]"
        proc = run(src, BIG)
        cur = run(src, BIG, DANGER_run_in_current_process=True)
        self.assertTrue(proc.ok and cur.ok)
        self.assertEqual(proc.value, cur.value)                  # значение то же
        self.assertLess(proc.serotonin_remaining, cur.serotonin_remaining)  # а остаток — меньше


class TestIsolationBetweenRuns(_Base):
    """Переиспользование исполнителя пулом не протекает состоянием: каждый запуск — чистое пространство имён."""

    def test_no_state_leak(self):
        first = run("z = 5\nz", BIG)
        self.assertTrue(first.ok)
        self.assertEqual(first.value, 5)
        second = run("z", BIG)                          # тот же пул/исполнитель, но z уже не существует
        self.assertFalse(second.ok)
        self.assertEqual(second.error.kind, ErrorKind.NAME)


class TestInvalidInputRejection(_Base):
    """Недопустимый тип входа (frozenset/bytearray) отвергается ОДИНАКОВО в обоих режимах — чистый TYPE, не BURNOUT."""

    def test_frozenset_and_bytearray_rejected_as_type(self):
        for bad in (frozenset([1, 2, 3]), bytearray(b"raw")):
            proc = run("x", BIG, inputs={"x": bad})
            cur = run("x", BIG, inputs={"x": bad}, DANGER_run_in_current_process=True)
            self.assertFalse(proc.ok, "процесс принял %s" % type(bad).__name__)
            self.assertFalse(cur.ok, "текущий принял %s" % type(bad).__name__)
            self.assertEqual(proc.error.kind, ErrorKind.TYPE, "процесс: %s" % type(bad).__name__)
            self.assertEqual(cur.error.kind, ErrorKind.TYPE, "текущий: %s" % type(bad).__name__)


class TestPoolConcurrency(_Base):
    """Много одновременных запусков через пул завершаются корректно, без зависаний и путаницы результатов."""

    def test_concurrent_async_runs(self):
        async def go():
            tasks = [run_async("x * x", BIG, inputs={"x": n}) for n in range(12)]
            return await asyncio.gather(*tasks)

        results = asyncio.run(go())
        self.assertEqual([r.ok for r in results], [True] * 12)
        self.assertEqual([r.value for r in results], [n * n for n in range(12)])


class TestInputReadsThroughProcess(_Base):
    """Счётчик чтений входов доезжает до хоста через настоящий процесс (serialize/кадр/воркер/пул)."""

    def test_reads_counted(self):
        r = run("x + x", BIG, inputs={"x": 5})
        self.assertTrue(r.ok)
        self.assertEqual(r.input_reads, {"x": 2})

    def test_untouched_is_zero(self):
        r = run("1 + 1", BIG, inputs={"x": 5, "y": 7})
        self.assertTrue(r.ok)
        self.assertEqual(r.input_reads, {"x": 0, "y": 0})

    def test_mixed(self):
        r = run("a + b + b", BIG, inputs={"a": 1, "b": 2, "c": 3})
        self.assertTrue(r.ok)
        self.assertEqual(r.input_reads, {"a": 1, "b": 2, "c": 0})

    def test_no_inputs(self):
        r = run("2 + 2", BIG)
        self.assertTrue(r.ok)
        self.assertEqual(r.input_reads, {})


class TestAnalyzeThroughProcess(_Base):
    """Статический анализ доезжает до хоста через настоящий процесс (стата едет значением-результатом)."""

    def test_free_vars(self):
        r = analyze("x + y", BIG)
        self.assertTrue(r.ok)
        self.assertEqual(r.free, frozenset({"x", "y"}))
        self.assertFalse(r.uses_dynamic)

    def test_assigned_excluded(self):
        r = analyze("a = 1\na + b", BIG)
        self.assertTrue(r.ok)
        self.assertEqual(r.free, frozenset({"b"}))

    def test_dynamic_flag(self):
        r = analyze("eval(name)", BIG)
        self.assertTrue(r.ok)
        self.assertTrue(r.uses_dynamic)

    def test_builtins_excluded(self):
        r = analyze("len(data) + offset", BIG)
        self.assertTrue(r.ok)
        self.assertEqual(r.free, frozenset({"data", "offset"}))

    def test_syntax_error_clean(self):
        r = analyze("x +", BIG)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.SYNTAX)

    def test_lazy_input_flow(self):
        # сам сценарий: проанализировал -> вычислил только нужное -> запустил
        a = analyze("price * qty", BIG)
        self.assertTrue(a.ok and not a.uses_dynamic)
        computed = {name: 6 for name in a.free}              # "вычисляем" только нужное
        r = run("price * qty", BIG, inputs=computed)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 36)


if __name__ == "__main__":
    unittest.main()
