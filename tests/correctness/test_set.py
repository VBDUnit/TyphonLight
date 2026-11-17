# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Множества, шаг М1: тип TyphonSet как список уникальных элементов с дедупликацией через ops.equal.

Ядро типа проверяется напрямую через модуль (наполняем, ищем, удаляем), язык — через литералы,
конструктор, методы и сверку с Python. Дедупликация — по значению (кросс-типово, как в Python),
элемент-NaN достаётся тождеством, изменяемое элементом быть не может.
"""

import unittest

from decimal import Decimal

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.evaluator import run_source
from typhon_light.values import DANGER_set as SV
from typhon_light.values import DANGER_dictionary as DD
from typhon_light.values import DANGER_decimal as dv
from typhon_light.values import DANGER_ops as ops
from typhon_light.values import DANGER_render as R
from typhon_light.values import DANGER_convert as CONV
from typhon_light.evaluator import __run_internal as run_proc
import typhon_light.builtins as B
from tests.correctness._langhelp import diff_py


def S(budget=10 ** 7):
    return Serotonin(budget)


class TestSetCoreM1(unittest.TestCase):

    def test_empty(self):
        s = SV.new(S())
        self.assertEqual(SV.length(s), 0)
        self.assertFalse(bool(s))
        self.assertFalse(SV.contains(s, 1))

    def test_dedup_on_build(self):
        s = SV.new(S(), [1, 1, 2, 2, 3, 3, 3])
        self.assertEqual(SV.iter_items(s), [1, 2, 3])     # порядок добавления сохранён
        self.assertEqual(SV.length(s), 3)

    def test_cross_type_dedup(self):
        # 1, 1.0 и настоящий Dec(1) равны → остаётся один (первый), как {1, 1.0, Decimal(1)} == {1}
        one = dv.from_components(S(), 0, (1,), 0)
        s = SV.new(S(), [1, 1.0, one])
        self.assertEqual(SV.length(s), 1)
        self.assertEqual(SV.iter_items(s), [1])

    def test_membership_value_and_identity(self):
        s = SV.new(S(), [1, 2, 3])
        self.assertTrue(SV.contains(s, 2))
        self.assertFalse(SV.contains(s, 9))
        self.assertTrue(SV.contains(s, 1.0))              # 1.0 равно 1 → членство по значению

    def test_nan_reached_by_identity_only(self):
        nan = float("nan")
        s = SV.new(S(), [nan])
        self.assertTrue(SV.contains(s, nan))              # тот же объект — тождество
        self.assertFalse(SV.contains(s, float("nan")))    # другой NaN — по значению недостижим

    def test_mutable_element_rejected(self):
        for bad in ([1, 2], DD.new(S())):
            with self.assertRaises(TyphonError) as cm:
                SV.add(SV.new(S()), bad)
            self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_bytes_elements(self):
        s = SV.new(S(), [b"a", b"b", b"a"])
        self.assertEqual(SV.iter_items(s), [b"a", b"b"])
        self.assertTrue(SV.contains(s, b"b"))

    def test_tuple_of_scalars_element(self):
        s = SV.new(S(), [(1, 2), (1, 2), (3, 4)])         # кортежи из скаляров допустимы и дедупятся
        self.assertEqual(SV.length(s), 2)

    def test_add_dedup_no_growth(self):
        s = SV.new(S(), [1, 2])
        SV.add(s, 2)                                      # уже есть — не растёт
        SV.add(s, 1.0)                                    # равно 1 — не растёт
        self.assertEqual(SV.iter_items(s), [1, 2])
        SV.add(s, 3)                                      # новый — добавился
        self.assertEqual(SV.iter_items(s), [1, 2, 3])

    def test_discard(self):
        s = SV.new(S(), [1, 2, 3])
        self.assertTrue(SV.discard(s, 2))
        self.assertEqual(SV.iter_items(s), [1, 3])
        self.assertFalse(SV.discard(s, 9))                # нет такого — False

    def test_stress_grows_with_size(self):
        # Раньше поиск был полным перебором, и промах по множеству из 100 элементов стоил
        # не меньше 100. С хеш-индексом промах больше НЕ перебирает всё множество, поэтому
        # старый порог перестал отражать реальную работу (см. задачу 2 фазы 1). Проверяем
        # то, что от закона осталось верным:
        #   1) промах никогда не бесплатен;
        #   2) когда сравнения ДЕЙСТВИТЕЛЬНО происходят (все элементы в одном бакете),
        #      цена по-прежнему растёт с размером — каждое сравнение оплачено.
        ser = Serotonin(10 ** 7)
        s = SV.new(ser, list(range(100)))
        before = ser.remaining
        SV.contains(s, 999)                               # промах по индексу: сравнений почти нет
        self.assertGreater(before - ser.remaining, 0)     # но бесплатным он не бывает

        # Все элементы в одном бакете → перебор, как раньше. Ключи подбираются под бакет
        # (маска шире любой ёмкости этого теста), а не берутся «с одинаковым тегом»: дробные
        # больше не делят один тег на всех.
        from typhon_light.values import DANGER_index as IX
        подбор = Serotonin(10 ** 9)
        мишень, collide_keys, k = None, [], 0
        while len(collide_keys) < 101:
            бакет = IX.разбросать(IX.tag(подбор, k)) & 4095
            if мишень is None:
                мишень = бакет
            if бакет == мишень:
                collide_keys.append(k)
            k += 1
        ser2 = Serotonin(10 ** 7)
        collide = SV.new(ser2, collide_keys[:100])
        before2 = ser2.remaining
        SV.contains(collide, collide_keys[100])           # промах, но с полным перебором бакета
        self.assertGreaterEqual(before2 - ser2.remaining, 100)


class _Ev:
    """Минимальный носитель серотонина для прямого вызова встроек в тестах."""
    def __init__(self, budget=10 ** 7):
        self.serotonin = Serotonin(budget)


def _mk(items):
    return SV.new(S(), items)


class TestSetOperatorsM2(unittest.TestCase):
    """Операторы и членство множества на уровне ops (так их зовёт интерпретатор).
    Множества строятся напрямую через SV.new."""

    def test_type_name(self):
        self.assertEqual(ops.type_name(_mk([1])), "set")

    def test_truthiness(self):
        self.assertFalse(ops.truthiness(S(), _mk([])))
        self.assertTrue(ops.truthiness(S(), _mk([1])))

    def test_equality_order_independent(self):
        self.assertTrue(ops.equal(S(), _mk([1, 2, 3]), _mk([3, 2, 1])))
        self.assertTrue(ops.equal(S(), _mk([]), _mk([])))

    def test_equality_differences(self):
        self.assertFalse(ops.equal(S(), _mk([1, 2]), _mk([1, 2, 3])))     # разная длина
        self.assertFalse(ops.equal(S(), _mk([1, 2, 3]), _mk([1, 2, 4])))  # разный элемент

    def test_equality_cross_type(self):
        one = dv.from_components(S(), 0, (1,), 0)
        self.assertTrue(ops.equal(S(), _mk([1]), _mk([1.0])))
        self.assertTrue(ops.equal(S(), _mk([1]), _mk([one])))

    def test_set_not_equal_other_containers(self):
        self.assertFalse(ops.equal(S(), _mk([1, 2]), [1, 2]))             # множество ≠ список
        self.assertFalse(ops.equal(S(), _mk([1]), 1))                     # множество ≠ скаляр

    def test_membership(self):
        s = _mk([1, 2, 3])
        self.assertTrue(ops.contains(S(), 2, s))
        self.assertFalse(ops.contains(S(), 9, s))
        self.assertTrue(ops.contains(S(), 1.0, s))                        # кросс-тип: 1.0 равно 1

    def test_membership_unhashable_rejected(self):
        with self.assertRaises(TyphonError) as cm:
            ops.contains(S(), [9], _mk([1, 2]))                           # список как элемент — нельзя
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_iteration_keeps_dedup_order(self):
        self.assertEqual(ops.iter_elements(S(), _mk([3, 1, 2, 1])), [3, 1, 2])

    def test_len_builtin(self):
        self.assertEqual(B._REGISTRY["len"](_Ev(), [_mk([1, 2, 3])], {}), 3)
        self.assertEqual(B._REGISTRY["len"](_Ev(), [_mk([])], {}), 0)


class TestSetComparisonsM3(unittest.TestCase):
    """Сравнения множеств: подмножество/надмножество (частичный порядок). Сверено с Python."""

    def test_proper_and_nonstrict_subset(self):
        a, b = _mk([1, 2]), _mk([1, 2, 3])
        self.assertTrue(ops.lt(S(), a, b))      # {1,2} ⊂ {1,2,3}
        self.assertTrue(ops.le(S(), a, b))      # ⊆
        self.assertFalse(ops.gt(S(), a, b))
        self.assertFalse(ops.ge(S(), a, b))

    def test_superset(self):
        a, b = _mk([1, 2, 3]), _mk([1])
        self.assertTrue(ops.gt(S(), a, b))      # ⊃
        self.assertTrue(ops.ge(S(), a, b))      # ⊇

    def test_equal_sets(self):
        a, b = _mk([1, 2]), _mk([2, 1])
        self.assertFalse(ops.lt(S(), a, b))     # не строгое
        self.assertTrue(ops.le(S(), a, b))      # ⊆ (рефлексивно)
        self.assertFalse(ops.gt(S(), a, b))
        self.assertTrue(ops.ge(S(), a, b))

    def test_incomparable_both_false(self):
        a, b = _mk([1, 2]), _mk([2, 3])         # несравнимы
        self.assertFalse(ops.lt(S(), a, b))
        self.assertFalse(ops.le(S(), a, b))
        self.assertFalse(ops.gt(S(), a, b))
        self.assertFalse(ops.ge(S(), a, b))

    def test_empty(self):
        e, one = _mk([]), _mk([1])
        self.assertTrue(ops.lt(S(), e, one))    # ∅ ⊂ {1}
        self.assertTrue(ops.le(S(), e, one))
        self.assertFalse(ops.lt(S(), e, _mk([])))   # ∅ ⊄ ∅
        self.assertTrue(ops.le(S(), e, _mk([])))    # ∅ ⊆ ∅

    def test_set_vs_nonset_is_type_error(self):
        for other in ([1], 5, "x"):
            with self.assertRaises(TyphonError) as cm:
                ops.lt(S(), _mk([1]), other)
            self.assertEqual(cm.exception.kind, ErrorKind.TYPE)


class TestSetAlgebraM4(unittest.TestCase):
    """Алгебра множеств: | & - ^. Содержимое результата сверено с Python."""

    def _items(self, s):
        return set(SV.iter_items(s))

    def test_union(self):
        r = ops.bit_or(S(), _mk([1, 2, 3]), _mk([3, 4, 5]))
        self.assertEqual(self._items(r), {1, 2, 3, 4, 5})

    def test_intersection(self):
        r = ops.bit_and(S(), _mk([1, 2, 3]), _mk([2, 3, 4]))
        self.assertEqual(self._items(r), {2, 3})

    def test_difference(self):
        r = ops.sub(S(), _mk([1, 2, 3]), _mk([2, 3, 4]))
        self.assertEqual(self._items(r), {1})

    def test_symmetric_difference(self):
        r = ops.bit_xor(S(), _mk([1, 2, 3]), _mk([2, 3, 4]))
        self.assertEqual(self._items(r), {1, 4})

    def test_empty_operands(self):
        self.assertEqual(self._items(ops.bit_or(S(), _mk([]), _mk([]))), set())
        self.assertEqual(self._items(ops.bit_and(S(), _mk([1, 2]), _mk([]))), set())
        self.assertEqual(self._items(ops.sub(S(), _mk([1, 2]), _mk([]))), {1, 2})

    def test_result_is_new_set_operands_unchanged(self):
        a, b = _mk([1, 2]), _mk([2, 3])
        r = ops.bit_or(S(), a, b)
        self.assertIsNot(r, a)
        self.assertIsNot(r, b)
        self.assertEqual(SV.iter_items(a), [1, 2])      # операнды не тронуты
        self.assertEqual(SV.iter_items(b), [2, 3])

    def test_cross_type_dedup_in_union(self):
        r = ops.bit_or(S(), _mk([1]), _mk([1.0, 2]))    # 1.0 равно 1 → не задвоится
        self.assertEqual(SV.length(r), 2)

    def test_set_with_nonset_is_type_error(self):
        for fn in (ops.bit_or, ops.bit_and, ops.bit_xor, ops.sub):
            for pair in ((_mk([1]), 5), (5, _mk([1])), (_mk([1]), [1])):
                with self.assertRaises(TyphonError) as cm:
                    fn(S(), *pair)
                self.assertEqual(cm.exception.kind, ErrorKind.TYPE)


class TestSetForbiddenAsKeyM5(unittest.TestCase):
    """Множество нехэшируемо: не может быть ключом словаря, элементом множества, частью кортежа-ключа.
    Единая точка — ops.check_dict_key. Как в Python (mutable set unhashable)."""

    def _is_type(self, fn):
        with self.assertRaises(TyphonError) as cm:
            fn()
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_set_as_dict_key(self):
        self._is_type(lambda: ops.check_dict_key(S(), _mk([1, 2])))
        self._is_type(lambda: ops.make_dict(S(), [(_mk([1]), 9)]))

    def test_set_as_set_element(self):
        self._is_type(lambda: SV.add(_mk([]), _mk([1])))     # add идёт через check_dict_key

    def test_set_inside_tuple_key(self):
        self._is_type(lambda: ops.check_dict_key(S(), (1, _mk([2]))))

    def test_set_as_membership_item(self):
        self._is_type(lambda: ops.contains(S(), _mk([1]), _mk([1, 2])))   # set in set
        self._is_type(lambda: ops.contains(S(), _mk([1]), DD.new(S())))   # set in dict

    def test_tuple_of_scalars_still_allowed(self):
        s = _mk([(1, 2), (1, 2), (3, 4)])                    # кортежи из скаляров — можно, дедупятся
        self.assertEqual(SV.length(s), 2)


class TestSetReprM6(unittest.TestCase):
    """Печать множества: {e, ...}; пустое — set() (не {}); элементы через repr; порядок добавления."""

    def test_nonempty(self):
        self.assertEqual(R.to_text(S(), _mk([1, 2, 3])), "{1, 2, 3}")
        self.assertEqual(R.to_repr(S(), _mk([1, 2, 3])), "{1, 2, 3}")   # str и repr совпадают

    def test_empty_is_set_call(self):
        self.assertEqual(R.to_text(S(), _mk([])), "set()")              # не "{}" — это словарь
        self.assertEqual(R.to_repr(S(), _mk([])), "set()")

    def test_elements_use_repr(self):
        self.assertEqual(R.to_repr(S(), _mk(["a", "b"])), "{'a', 'b'}")
        self.assertEqual(R.to_text(S(), _mk(["a", "b"])), "{'a', 'b'}")  # внутри коллекции — repr

    def test_insertion_order_preserved(self):
        self.assertEqual(R.to_text(S(), _mk([3, 1, 2])), "{3, 1, 2}")

    def test_nested(self):
        self.assertEqual(R.to_text(S(), [_mk([1, 2]), 9]), "[{1, 2}, 9]")

    def test_ascii_escapes_nonascii(self):
        self.assertEqual(R.to_ascii(S(), _mk(["я"])), r"{'\u044f'}")

    def test_format_value(self):
        self.assertEqual(R.format_value(S(), _mk([1, 2]), ""), "{1, 2}")


def _run(src):
    return run_source(Serotonin(10 ** 7), src)


class TestSetLiteralM7(unittest.TestCase):
    """Разбор {...} в языке: множество vs словарь vs пустой {}; литералы и генераторы.
    Результат — не голое множество (его выдача наружу — М10), а число/строка/логическое."""

    def test_literal_vs_dict_vs_empty(self):
        self.assertEqual(_run("len({1, 2, 3})"), 3)
        self.assertEqual(_run("len({1, 2, 2, 3, 3})"), 3)        # дедуп
        self.assertEqual(_run("len({})"), 0)                     # пустой {} — словарь
        self.assertEqual(_run("len({1: 10, 2: 20})"), 2)         # словарь
        self.assertEqual(_run("{1: 10}[1]"), 10)                 # словарь работает

    def test_membership_equality_print(self):
        self.assertTrue(_run("2 in {1, 2, 3}"))
        self.assertFalse(_run("9 in {1, 2, 3}"))
        self.assertTrue(_run("{1, 2, 3} == {3, 2, 1}"))         # порядконезависимо
        self.assertFalse(_run("{1, 2} == {1, 2, 3}"))
        self.assertEqual(_run("str({3, 1, 2})"), "{3, 1, 2}")   # печать, порядок добавления

    def test_algebra_and_subset_in_language(self):
        self.assertEqual(_run("len({1,2,3} | {3,4,5})"), 5)
        self.assertEqual(_run("len({1,2,3} & {2,3,4})"), 2)
        self.assertTrue(_run("{1,2} <= {1,2,3}"))

    def test_set_comprehension(self):
        self.assertEqual(_run("len({x for x in [1, 1, 2, 3]})"), 3)        # дедуп
        self.assertEqual(_run("len({x * x for x in [1, 2, 3]})"), 3)
        self.assertTrue(_run("{x for x in [1,2,3] if x > 1} == {2, 3}"))   # с условием
        self.assertEqual(_run("str({x for x in [3, 1, 2, 1]})"), "{3, 1, 2}")

    def test_invalid_element_is_type_error(self):
        with self.assertRaises(TyphonError) as cm:
            _run("{1, [2]}")                                     # список элементом — нельзя
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_bare_set_value_is_typhon_set(self):
        # run_source отдаёт внутреннее значение; ворота выдачи наружу — М10
        self.assertIsInstance(_run("{1, 2, 3}"), SV.TyphonSet)


class TestSetConstructorM8(unittest.TestCase):
    """Конструктор set(...): пустое и из перебираемого с дедупом. Сверено с Python."""

    def test_empty_and_from_iterables(self):
        self.assertEqual(_run("len(set())"), 0)
        self.assertEqual(_run("len(set([1, 2, 2, 3]))"), 3)        # дедуп
        self.assertEqual(_run("len(set(\"abcca\"))"), 3)           # строка по символам
        self.assertEqual(_run("len(set(range(3)))"), 3)            # range
        self.assertEqual(_run("len(set({1: 10, 2: 20}))"), 2)      # словарь → ключи
        self.assertEqual(_run("len(set({7, 8, 9}))"), 3)           # копия множества
        self.assertEqual(_run("len(set(b\"abca\"))"), 3)           # байты → числа

    def test_contents(self):
        self.assertTrue(_run("set([3, 1, 2, 1]) == {1, 2, 3}"))
        self.assertTrue(_run("\"a\" in set(\"abc\")"))
        self.assertTrue(_run("97 in set(b\"abc\")"))
        self.assertEqual(_run("str(set([3, 1, 2]))"), "{3, 1, 2}")

    def test_errors(self):
        with self.assertRaises(TyphonError) as cm:
            _run("set(5)")                                         # не перебираемое
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)
        with self.assertRaises(TyphonError) as cm:
            _run("set([[1]])")                                     # список элементом — unhashable
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)
        with self.assertRaises(TyphonError) as cm:
            _run("set([1], [2])")                                  # лишний аргумент
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)


class TestSetMethodsM9(unittest.TestCase):
    """Методы множества. Алгебра-методы и предикаты принимают перебираемое; мутирующие → None.
    Сверено с Python."""

    def test_mutating(self):
        self.assertEqual(_run("s={1,2}\ns.add(3)\nlen(s)"), 3)
        self.assertEqual(_run("s={1,2}\ns.add(2)\nlen(s)"), 2)           # дедуп
        self.assertEqual(_run("s={1,2,3}\ns.remove(2)\nlen(s)"), 2)
        self.assertEqual(_run("s={1,2,3}\ns.discard(9)\nlen(s)"), 3)     # без ошибки
        self.assertEqual(_run("s={1,2,3}\nx=s.pop()\nlen(s)"), 2)
        self.assertEqual(_run("s={1,2,3}\ns.clear()\nlen(s)"), 0)

    def test_remove_pop_errors(self):
        with self.assertRaises(TyphonError) as cm:
            _run("s={1,2}\ns.remove(9)")                                 # нет элемента
        self.assertEqual(cm.exception.kind, ErrorKind.KEY)
        with self.assertRaises(TyphonError) as cm:
            _run("s=set()\ns.pop()")                                     # пустое
        self.assertEqual(cm.exception.kind, ErrorKind.KEY)

    def test_copy_is_independent(self):
        self.assertEqual(_run("s={1,2,3}\nc=s.copy()\nc.add(4)\nlen(s)"), 3)   # оригинал цел

    def test_update_family(self):
        self.assertEqual(_run("s={1,2}\ns.update([3,4],[5])\nlen(s)"), 5)       # мультиаргумент
        self.assertEqual(_run("s={1,2,3}\ns.difference_update([2])\nlen(s)"), 2)
        self.assertEqual(_run("s={1,2,3}\ns.intersection_update([2,3,4])\nlen(s)"), 2)
        self.assertEqual(_run("s={1,2,3}\ns.symmetric_difference_update([2,3,4])\nlen(s)"), 2)

    def test_algebra_methods_accept_iterables(self):
        self.assertTrue(_run("{1,2}.union([2,3]) == {1,2,3}"))
        self.assertTrue(_run("{1}.union([2],[3]) == {1,2,3}"))                  # мультиаргумент
        self.assertTrue(_run("{1,2,3}.intersection([2,3,4]) == {2,3}"))
        self.assertTrue(_run("{1,2,3}.difference([2]) == {1,3}"))
        self.assertTrue(_run("{1,2,3}.symmetric_difference([2,3,4]) == {1,4}"))

    def test_predicates_accept_iterables(self):
        self.assertTrue(_run("{1,2}.issubset([1,2,3])"))
        self.assertFalse(_run("{1,2}.issubset([1])"))
        self.assertTrue(_run("{1,2,3}.issuperset([1,2])"))
        self.assertTrue(_run("{1,2}.isdisjoint([3,4])"))
        self.assertFalse(_run("{1,2}.isdisjoint([2,3])"))

    def test_unhashable_in_arg_is_type_error(self):
        with self.assertRaises(TyphonError) as cm:
            _run("{1}.union([[2]])")
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)


class TestSetConvertM10(unittest.TestCase):
    """Ворота преобразования множества: нативный set ↔ TyphonSet, с memo (алиасинг). frozenset — отказ."""

    BIG = 10 ** 8

    def test_in_and_out(self):
        inside = CONV.to_typhon(S(), {1, 2, 3})
        self.assertIsInstance(inside, SV.TyphonSet)
        self.assertEqual(set(SV.iter_items(inside)), {1, 2, 3})
        out = CONV.from_typhon(S(), inside)
        self.assertIs(type(out), set)
        self.assertEqual(out, {1, 2, 3})

    def test_round_trip_nested(self):
        native = {"k": {1, 2, 3}, "n": [{4, 5}]}
        back = CONV.from_typhon(S(), CONV.to_typhon(S(), native))
        self.assertEqual(back, native)

    def test_aliasing_preserved_both_ways(self):
        shared = {7, 8}
        ins = CONV.to_typhon(S(), [shared, shared])
        self.assertIs(ins[0], ins[1])                    # тот же объект на входе
        out = CONV.from_typhon(S(), ins)
        self.assertIs(out[0], out[1])                    # и на выходе

    def test_frozenset_rejected(self):
        with self.assertRaises(TyphonError) as cm:
            CONV.to_typhon(S(), frozenset([1, 2]))
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_through_process_boundary(self):
        r = run_proc("{1, 2, 3}", self.BIG)              # голое множество наружу
        self.assertTrue(r.ok)
        self.assertEqual(r.value, {1, 2, 3})
        self.assertIs(type(r.value), set)
        r2 = run_proc("x", self.BIG, inputs={"x": {10, 20, 30}})   # множество на вход
        self.assertTrue(r2.ok)
        self.assertEqual(r2.value, {10, 20, 30})
        r3 = run_proc("x", self.BIG, inputs={"x": frozenset([1, 2])})  # frozenset — отказ
        self.assertFalse(r3.ok)
        self.assertEqual(r3.error.kind, ErrorKind.TYPE)


class TestSetOracleM12(unittest.TestCase):
    """Оракул-сверка множеств: тот же код в Typhon и в настоящем Python дают одно (по содержимому).
    Только порядконезависимые программы — результат множество/булево/длина/членство, не итерация
    в список (порядок множества у нас детерминирован, а у Python — нет)."""

    PROGRAMS = [
        # равенство/членство/длина
        "{1, 2, 3} == {3, 2, 1}",
        "{1, 2} == {1, 2, 3}",
        "2 in {1, 2, 3}",
        "9 in {1, 2, 3}",
        "len({1, 2, 2, 3, 3})",
        "len(set())",
        # литерал/конструктор/генератор (результат — множество, сверяется по содержимому)
        "{1, 2, 3}",
        "{1, 1, 2, 3}",
        "set([1, 1, 2, 3])",
        "set('abcca')",
        "set(range(5))",
        "{x for x in [1, 1, 2, 3]}",
        "{x * x for x in [1, 2, 3, 2]}",
        "{x for x in [1, 2, 3, 4] if x % 2 == 0}",
        # алгебра-операторы
        "{1, 2, 3} | {3, 4, 5}",
        "{1, 2, 3} & {2, 3, 4}",
        "{1, 2, 3} - {2}",
        "{1, 2, 3} ^ {2, 3, 4}",
        # подмножества
        "{1, 2} <= {1, 2, 3}",
        "{1, 2} < {1, 2, 3}",
        "{1, 2, 3} >= {1, 2}",
        "{1, 2} <= {2, 3}",
        # методы (алгебра и предикаты)
        "{1, 2, 3}.union([3, 4])",
        "{1, 2, 3}.intersection([2, 3, 4])",
        "{1, 2, 3}.difference([2])",
        "{1, 2, 3}.symmetric_difference([2, 3, 4])",
        "{1, 2}.issubset([1, 2, 3])",
        "{1, 2, 3}.issuperset([1, 2])",
        "{1, 2}.isdisjoint([3, 4])",
        "{1, 2}.isdisjoint([2, 3])",
        # мутация и возврат множества
        "s = {1, 2}\ns.add(3)\ns",
        "s = {1, 2, 3}\ns.discard(2)\ns",
        "s = {1, 2}\ns.update([3, 4], [5])\ns",
        # вложенные множества (сверка по содержимому рекурсивно)
        "{'a': {1, 2}, 'b': {3, 4}} == {'a': {2, 1}, 'b': {4, 3}}",
        "[{1, 2}, {3}] == [{2, 1}, {3}]",
        # кросс-тип дедуп
        "len({1, 1.0, 2})",
        "{1, 2, 3} == {1.0, 2.0, 3.0}",
    ]

    def test_oracle_matches_python(self):
        for src in self.PROGRAMS:
            with self.subTest(src=src):
                diff_py(self, src)


if __name__ == "__main__":
    unittest.main()
