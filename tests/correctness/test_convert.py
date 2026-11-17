# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты корректности границы значений (convert, слой 2)."""

import unittest
from typhon_light.values.DANGER_decimal import Dec

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values import DANGER_convert as convert
from tests.correctness._dicthelp import td, dget, dnat_deep
from typhon_light.values.DANGER_parse_numbers import parse_decimal_text as _parse_dec
def Decimal(s):                            # значение Typhon: наш Dec из строки
    return _parse_dec(Serotonin(10**12), str(s))


def F(serotonin=10 ** 9):
    return Serotonin(serotonin)


class TestToTyphon(unittest.TestCase):
    def test_scalars_pass(self):
        for v in (None, True, 1, 1.5, "s"):
            self.assertEqual(convert.to_typhon(F(), v), v)
        d = Decimal("2")                       # Dec сравниваем через as_tuple (без оператора ==)
        self.assertEqual(convert.to_typhon(F(), d).as_tuple(), d.as_tuple())

    def test_dec_rebound_to_run_serotonin(self):
        # Dec из входа пересобирается на серотонине ЗАПУСКА. Операторы Dec списывают self._serotonin — если
        # вернуть пришедший объект как есть, работа над ним шла бы мимо серотонина запуска, на его
        # встроенном (чужом/большом) серотонине. Проверяем для fin/inf/nan: серотонин наш, значение цело.
        run_serotonin = F()
        for foreign in (Dec(Serotonin(10 ** 9), "fin", 0, (1, 2, 3), -2),
                        Dec(Serotonin(10 ** 9), "inf", 0, (0,), 0),
                        Dec(Serotonin(10 ** 9), "nan", 0, (0,), 0)):
            out = convert.to_typhon(run_serotonin, foreign)
            self.assertIs(out._serotonin, run_serotonin)                    # привязан к нашему счётчику
            self.assertEqual(out.as_tuple(), foreign.as_tuple())  # значение/тип цело

    def test_nested_rebuilt(self):
        src = {"a": [1, 2, (3, 4)], "b": {"c": 5}}
        out = convert.to_typhon(F(), src)
        self.assertEqual(dnat_deep(out), src)
        # пересобрано, а не та же ссылка (отвязано от внешних данных)
        self.assertIsNot(dget(out, "a"), src["a"])

    def test_rejects_forbidden_types(self):
        for bad in (bytearray(b"x"), complex(1, 2), frozenset([1])):
            with self.assertRaises(TyphonError) as c:
                convert.to_typhon(F(), bad)
            self.assertEqual(c.exception.kind, ErrorKind.TYPE)

    def test_tuple_key_of_scalars_ok(self):
        # Кортеж из скаляров — допустимый ключ; словарь с ним проходит границу.
        out = convert.to_typhon(F(), {(1, 2): "v", "s": 3})
        self.assertEqual(dget(out, (1, 2)), "v")
        self.assertEqual(dget(out, "s"), 3)

    def test_subclass_rejected(self):
        class MyList(list):
            pass
        with self.assertRaises(TyphonError) as c:
            convert.to_typhon(F(), MyList([1, 2]))
        self.assertEqual(c.exception.kind, ErrorKind.TYPE)


class TestFromTyphon(unittest.TestCase):
    def test_clean_value_converts_to_native(self):
        # from_typhon пересобирает в нативное: TyphonDict -> dict, контейнеры — новые объекты
        v = [1, td([("k", (2, 3))]), "s"]
        out = convert.from_typhon(F(), v)
        self.assertEqual(out, [1, {"k": (2, 3)}, "s"])
        self.assertIs(type(out[1]), dict)          # словарь распакован в нативный
        self.assertIsNot(out, v)                   # новый объект, не тот же

    def test_dirty_value_rejected(self):
        with self.assertRaises(TyphonError) as c:
            convert.from_typhon(F(), [1, {1, 2}])   # множество внутри
        self.assertEqual(c.exception.kind, ErrorKind.TYPE)

    def test_stresses_serotonin(self):
        f = F()
        before = f.remaining
        convert.from_typhon(f, [1, 2, 3])
        self.assertLess(f.remaining, before)

    def test_dict_unpacked_to_native(self):
        out = convert.from_typhon(F(), td([("a", 1), ("b", 2)]))
        self.assertIs(type(out), dict)             # не TyphonDict
        self.assertEqual(out, {"a": 1, "b": 2})

    def test_output_aliasing_preserved(self):
        # общий подобъект на выходе остаётся общим: равное по ссылке -> равное по ссылке
        a = [1, 2, 3]
        out = convert.from_typhon(F(), [a, a])     # дважды один и тот же список
        self.assertIs(out[0], out[1])              # общий остался общим
        self.assertIsNot(out[0], a)                # но это КЛОН, не исходный объект
        self.assertEqual(out[0], [1, 2, 3])

    def test_output_cycle_finite_and_cyclic(self):
        cyc = []
        cyc.append(cyc)                            # список содержит сам себя
        f = F(10 ** 6)
        out = convert.from_typhon(f, cyc)
        self.assertIs(out[0], out)                 # цикл сохранён на выходе
        self.assertGreater(f.remaining, 10 ** 6 - 1000)   # конечно и дёшево, без виса

    def test_output_dec_to_python_decimal(self):
        import decimal as _pydec
        out = convert.from_typhon(F(), Decimal("1.23"))   # наш Dec -> питоновский Decimal
        self.assertIsInstance(out, _pydec.Decimal)
        self.assertEqual(out, _pydec.Decimal("1.23"))

    def test_output_compact_dag_does_not_explode(self):
        d = [0]
        for _ in range(25):
            d = [d, d]                              # 26 уникальных узлов, 2**25 как дерево
        f = F(10 ** 5)
        out = convert.from_typhon(f, d)
        self.assertLess(10 ** 5 - f.remaining, 10000)     # O(узлы+рёбра), не миллионы
        self.assertIs(out[0], out[1])              # разделение сохранено


if __name__ == "__main__":
    unittest.main()


class TestToTyphonTopology(unittest.TestCase):
    """Импорт через память по тождеству: топология сохранена, циклы конечны,
    нуль-скаляры не падают, компактный сильно-разделённый DAG не разворачивается в дерево."""

    def test_aliasing_preserved(self):
        a = [1, 2, 3]
        b = [4, 5, 6]
        imp = convert.to_typhon(F(), [[a, b], [b, a]])
        self.assertIs(imp[0][0], imp[1][1])        # общий a остался общим
        self.assertIs(imp[0][1], imp[1][0])        # общий b остался общим
        self.assertIsNot(imp[0][0], a)             # но это КЛОН, не внешний объект

    def test_shared_tuple_preserved(self):
        t = (1, 2)
        imp = convert.to_typhon(F(), [t, t])
        self.assertIs(imp[0], imp[1])              # общий кортеж — один клон

    def test_cycle_imports_finitely_and_is_cyclic(self):
        cyc = []
        cyc.append(cyc)
        f = F(10 ** 6)
        imp = convert.to_typhon(f, cyc)
        self.assertIs(imp[0], imp)                 # цикл сохранён
        self.assertGreater(f.remaining, 10 ** 6 - 100)   # импорт конечен и дёшев

    def test_zero_scalars_do_not_crash(self):
        self.assertEqual(convert.to_typhon(F(), 0), 0)        # bit_length(0)=0 — не stress(0)
        self.assertEqual(convert.to_typhon(F(), ""), "")      # len("")=0 — не stress(0)
        self.assertEqual(convert.to_typhon(F(), [0, ""]), [0, ""])

    def test_compact_dag_does_not_explode(self):
        d = [0]
        for _ in range(25):
            d = [d, d]                              # 26 уникальных узлов, 2**25 как дерево
        f = F(10 ** 5)
        out = convert.to_typhon(f, d)
        self.assertIsNotNone(out)
        self.assertLess(10 ** 5 - f.remaining, 10000)        # O(узлы+рёбра), не миллионы
        self.assertIs(out[0], out[1])              # разделение сохранено
