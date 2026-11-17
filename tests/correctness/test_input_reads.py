# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Аудит доступа: счётчик чтений входных переменных (RunResult.input_reads).

Считаются обращения к ИМЕНИ входной переменной (единственная точка чтения — _name; через неё же идёт и
`x += 1`). Это не глубина использования данных, а факт обращения. Твёрдая гарантия: 0 == код к данным
входа не прикасался (добраться до значения, не прочитав имя, нельзя). Все входы присутствуют в словаре,
непрочитанный — со значением 0. Учёт заполняется и при ошибке (до точки сбоя).

Здесь — в текущем процессе (__run_internal). Проброс через настоящий процесс проверяется в
test_integration_process.
"""

import unittest

from typhon_light.evaluator import __run_internal as run
from typhon_light.errors import ErrorKind

BIG = 10 ** 7


class TestInputReads(unittest.TestCase):

    def _reads(self, src, inputs):
        return run(src, BIG, inputs=inputs).input_reads

    def test_single_read(self):
        self.assertEqual(self._reads("x", {"x": 5}), {"x": 1})

    def test_multiple_reads(self):
        self.assertEqual(self._reads("x + x + x", {"x": 5}), {"x": 3})

    def test_untouched_input_is_zero(self):
        # y присутствует и виден непрочитанным
        self.assertEqual(self._reads("x", {"x": 5, "y": 7}), {"x": 1, "y": 0})

    def test_not_read_at_all(self):
        self.assertEqual(self._reads("1 + 1", {"x": 5}), {"x": 0})

    def test_augmented_assignment_counts_read(self):
        # "x += 1" читает x (1) через _name, затем финальное "x" (1) → всего 2
        self.assertEqual(self._reads("x += 1\nx", {"x": 5}), {"x": 2})

    def test_only_input_names_counted(self):
        # x прочитан один раз (в правой части); y — не вход, не считается
        self.assertEqual(self._reads("y = x\ny + y + y", {"x": 5}), {"x": 1})

    def test_indexing_and_call_each_read_the_name(self):
        # data[0] читает data, len(data) читает data → 2
        self.assertEqual(self._reads("data[0] + len(data)", {"data": [1, 2, 3]}), {"data": 2})

    def test_iteration_reads_the_name_once(self):
        # for i in data: ... — обращение к имени data одно (итерируется уже полученное значение)
        self.assertEqual(self._reads("s = 0\nfor v in data:\n    s = s + v\ns", {"data": [1, 2, 3]}),
                         {"data": 1})

    def test_fstring_reads_the_name(self):
        self.assertEqual(self._reads('f"{x}"', {"x": 5}), {"x": 1})

    def test_membership_reads_the_name(self):
        self.assertEqual(self._reads("3 in data", {"data": [1, 2, 3]}), {"data": 1})

    def test_partial_count_on_error(self):
        # x прочитан до деления на ноль — учёт сохраняется, ok=False
        r = run("x\n1 / 0", BIG, inputs={"x": 5})
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.ZERO_DIVISION)
        self.assertEqual(r.input_reads, {"x": 1})

    def test_no_inputs_empty_dict(self):
        self.assertEqual(self._reads("1 + 1", None), {})

    def test_several_inputs_mixed(self):
        reads = self._reads("a + a + b", {"a": 1, "b": 2, "c": 3})
        self.assertEqual(reads, {"a": 2, "b": 1, "c": 0})

    def test_rebinding_input_still_counts_by_name(self):
        # перекос в безопасную сторону: после x = 5 чтение x всё равно считается (мы считаем по имени)
        self.assertEqual(self._reads("x = 5\nx + x", {"x": 99}), {"x": 2})

    def test_zero_is_hard_guarantee(self):
        # сложная программа, не упоминающая secret → secret строго 0
        src = "t = [i * i for i in range(5)]\nsum(t) + len(t)"
        self.assertEqual(self._reads(src, {"secret": [1, 2, 3], "n": 10}), {"secret": 0, "n": 0})


if __name__ == "__main__":
    unittest.main()
