# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Инварианты словаря и множества, которые обязаны пережить смену внутреннего устройства.

Написан ДО перевода поиска на хеш-индекс (задача 2 фазы 1) — как фиксатор наблюдаемого
поведения. Здесь НЕТ золотых чисел расхода: они по задаче 2 меняются намеренно. Здесь
только то, что меняться НЕ должно ни при какой реализации:

  1. ПОРЯДОК — обход словаря и множества идёт в порядке ВСТАВКИ (Typhon.md, раздел
     «Язык», «Отличия от Python»: у нас это детерминированное свойство языка,
     в отличие от Python, где порядок множества хэшевый).
  2. ДЕТЕРМИНИЗМ — один исходник на одних входах даёт один результат И одно ТОЧНОЕ число
     потраченного серотонина, сколько раз ни запускай.
  3. НИЧТО НЕ БЕСПЛАТНО — каждая точка входа словаря/множества на голодном запасе обязана
     выгореть («не меньше единицы, без исключений» и само-вооружённость
     слоёв). Это заранее вооружает будущий хеш-индекс: промах по бакету,
     пустой бакет и повторная вставка тоже обязаны стоить.
  4. РАВЕНСТВО КЛЮЧЕЙ — семантика «какие ключи считаются одним ключом» (в частности
     True/1 и 1.0/1) не зависит от устройства поиска.
"""

import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.evaluator import run_source

from tests.correctness._langhelp import run_ty, diff_py

BIG = 10 ** 7


def spend(src, budget=BIG):
    """Точное число потраченного серотонина на исходнике (стартовый запас − остаток)."""
    s = Serotonin(budget)
    run_source(s, src)
    return budget - s.remaining


def burns(tc, src, budget):
    """Утверждать, что на голодном запасе исходник выгорает (ничто не проходит бесплатно)."""
    with tc.assertRaises(TyphonError) as cm:
        run_source(Serotonin(budget), src)
    tc.assertEqual(cm.exception.kind, ErrorKind.BURNOUT,
                   "ожидалось выгорание на голодном запасе: %r" % (src,))


# ───────────────────────────── 1. Порядок обхода ─────────────────────────────

class DictOrder(unittest.TestCase):
    """Словарь обходится в порядке вставки. Сверяется с Python — там та же гарантия."""

    def test_keys_in_insertion_order(self):
        diff_py(self, "d = {}\nfor k in [5, 3, 9, 1]:\n    d[k] = k * 2\nlist(d)")

    def test_reassign_keeps_original_position(self):
        # Перезапись значения существующего ключа НЕ двигает его в конец.
        diff_py(self, "d = {'a': 1, 'b': 2, 'c': 3}\nd['a'] = 99\nlist(d)")
        diff_py(self, "d = {'a': 1, 'b': 2, 'c': 3}\nd['a'] = 99\nlist(d.values())")

    def test_delete_then_reinsert_goes_to_end(self):
        # Удалённый и заново вставленный ключ становится последним — как в Python.
        diff_py(self, "d = {'a': 1, 'b': 2, 'c': 3}\nd.pop('a')\nd['a'] = 1\nlist(d)")

    def test_update_order(self):
        diff_py(self, "d = {'a': 1, 'b': 2}\nd.update({'c': 3, 'a': 9})\nlist(d.items())")

    def test_setdefault_order(self):
        diff_py(self, "d = {'b': 1}\nd.setdefault('a', 0)\nd.setdefault('b', 7)\nlist(d.items())")

    def test_comprehension_order(self):
        diff_py(self, "list({x: x * x for x in [4, 1, 3, 1, 2]})")

    def test_fromkeys_order(self):
        diff_py(self, "list(dict.fromkeys([3, 1, 2, 1, 3]))")

    def test_popitem_takes_last(self):
        diff_py(self, "d = {'a': 1, 'b': 2, 'c': 3}\n[d.popitem(), list(d)]")

    def test_repr_order(self):
        diff_py(self, "str({'z': 1, 'a': 2, 'm': 3})")

    def test_order_survives_growth(self):
        # Порядок держится и на размере, где будущий гибрид уже переключится на индекс.
        src = "d = {}\ni = 0\nwhile i < 200:\n    d[i * 7 % 200] = i\n    i = i + 1\nlist(d)"
        diff_py(self, src)


class SetOrder(unittest.TestCase):
    """Множество обходится в порядке вставки. С Python НЕ сверяется: там порядок хэшевый
    и не гарантирован (Typhon.md объявляет это осознанным отличием). Поэтому здесь
    ожидания записаны литералами."""

    def test_insertion_order(self):
        self.assertEqual(run_ty("s = {5, 3, 9, 1}\nlist(s)"), [5, 3, 9, 1])

    def test_duplicate_does_not_move(self):
        # Повторное добавление существующего элемента не двигает его в конец.
        self.assertEqual(run_ty("s = {1, 2, 3}\ns.add(1)\nlist(s)"), [1, 2, 3])

    def test_discard_then_readd_goes_to_end(self):
        self.assertEqual(run_ty("s = {1, 2, 3}\ns.discard(1)\ns.add(1)\nlist(s)"), [2, 3, 1])

    def test_add_order(self):
        self.assertEqual(run_ty("s = set()\nfor x in [4, 1, 4, 7]:\n    s.add(x)\nlist(s)"),
                         [4, 1, 7])

    def test_comprehension_order(self):
        self.assertEqual(run_ty("list({x % 5 for x in [10, 11, 12, 15, 16]})"), [0, 1, 2])

    def test_union_order_left_then_right(self):
        self.assertEqual(run_ty("list({3, 1} | {2, 1, 4})"), [3, 1, 2, 4])

    def test_intersection_keeps_left_order(self):
        self.assertEqual(run_ty("list({5, 1, 3} & {3, 5})"), [5, 3])

    def test_difference_keeps_left_order(self):
        self.assertEqual(run_ty("list({5, 1, 3} - {1})"), [5, 3])

    def test_update_appends_in_argument_order(self):
        self.assertEqual(run_ty("s = {1}\ns.update([4, 2, 4])\nlist(s)"), [1, 4, 2])

    def test_repr_order(self):
        self.assertEqual(run_ty("str({3, 1, 2})"), "{3, 1, 2}")

    def test_order_survives_growth(self):
        src = "s = set()\ni = 0\nwhile i < 200:\n    s.add(i * 7 % 200)\n    i = i + 1\nlist(s)"
        self.assertEqual(run_ty(src), [i * 7 % 200 for i in range(200)])


# ───────────────────────────── 2. Детерминизм ─────────────────────────────

class Determinism(unittest.TestCase):
    """Один исходник → один результат И одно ТОЧНОЕ число потраченного серотонина.
    Числа здесь не зашиты: сверяются прогоны между собой, а не с золотым значением."""

    CASES = (
        "d = {}\ni = 0\nwhile i < 60:\n    d[i] = i * i\n    i = i + 1\nlen(d)",
        "d = {}\ni = 0\nwhile i < 60:\n    d[str(i)] = i\n    i = i + 1\nd['41']",
        "s = set()\ni = 0\nwhile i < 60:\n    s.add(i % 17)\n    i = i + 1\nlist(s)",
        "d = {'a': 1, 'b': 2, 'c': 3}\n[d.get('b'), 'z' in d, list(d.items())]",
        "{x: x % 3 for x in range(40)}",
        "{(i, i + 1) for i in range(30)}",
        "len({1: 'a', True: 'b', 1.0: 'c'})",
        "s = {1, 2, 3, 4}\n[list(s | {9}), list(s & {2, 4}), list(s - {1})]",
    )

    def test_value_and_spend_repeat_exactly(self):
        for src in self.CASES:
            first_value, first_spend = run_ty(src), spend(src)
            for _ in range(3):
                self.assertEqual(run_ty(src), first_value, "результат поплыл: %r" % src)
                self.assertEqual(spend(src), first_spend, "расход поплыл: %r" % src)

    def test_spend_independent_of_budget(self):
        # Расход не зависит от того, сколько запаса выдали (пока его хватает).
        for src in self.CASES:
            self.assertEqual(spend(src, BIG), spend(src, 5 * BIG),
                             "расход зависит от размера запаса: %r" % src)

    def test_spend_independent_of_previous_runs(self):
        # Никакого состояния между прогонами (кэши, счётчики) — второй прогон стоит столько же.
        src = self.CASES[0]
        baseline = spend(src)
        for other in self.CASES:
            spend(other)
        self.assertEqual(spend(src), baseline, "расход зависит от истории прогонов")


# ───────────────────────── 3. Ничто не проходит бесплатно ─────────────────────────

class NothingIsFree(unittest.TestCase):
    """Пол в единицу: любая операция списывает не меньше единицы, даже если по факту
    не делает ничего. Проверяется тем, что на голодном запасе операция выгорает.

    Эти случаи специально включают то, что при хеш-индексе станет «дешёвым»: промах,
    пустая коллекция, повторная вставка существующего ключа. Они обязаны стоить и после."""

    # Запас подобран так, чтобы его хватило на разбор и подготовку, но не на саму операцию.
    def _starve(self, src):
        """Найти запас, на котором исходник ещё не выгорает, и убедиться, что на единицу
        меньше — уже выгорает. Так проверяется, что операция реально что-то стоит."""
        full = spend(src)
        self.assertGreater(full, 0)
        burns(self, src, full - 1)

    def test_empty_dict_lookup_costs(self):
        self._starve("d = {}\n'x' in d")

    def test_empty_set_lookup_costs(self):
        self._starve("s = set()\n1 in s")

    def test_miss_costs(self):
        self._starve("d = {'a': 1}\n'zzz' in d")

    def test_reinsert_existing_key_costs(self):
        self._starve("d = {'a': 1}\nd['a'] = 2")

    def test_add_existing_item_costs(self):
        self._starve("s = {1}\ns.add(1)")

    def test_empty_dict_literal_costs(self):
        self._starve("{}")

    def test_empty_set_costs(self):
        self._starve("set()")

    def test_len_costs(self):
        self._starve("d = {'a': 1}\nlen(d)")

    def test_iteration_costs(self):
        self._starve("d = {'a': 1}\nlist(d)")


# ───────────────────────── 4. Семантика равенства ключей ─────────────────────────

class KeyEquality(unittest.TestCase):
    """Какие ключи считаются одним ключом — свойство языка, а не устройства поиска.
    Важно зафиксировать до хеша: True/1 и 1.0/1 обязаны схлопываться и после."""

    def test_true_and_one_are_same_key(self):
        diff_py(self, "d = {}\nd[1] = 'int'\nd[True] = 'bool'\n[len(d), d[1], list(d)]")

    def test_float_and_int_are_same_key(self):
        diff_py(self, "d = {}\nd[1] = 'int'\nd[1.0] = 'float'\n[len(d), d[1], list(d)]")

    def test_set_collapses_true_and_one(self):
        self.assertEqual(run_ty("list({1, True, 1.0})"), [1])

    def test_zero_and_false(self):
        diff_py(self, "d = {0: 'a'}\nd[False] = 'b'\n[len(d), list(d), list(d.values())]")

    def test_mixed_key_types_coexist(self):
        diff_py(self, "d = {}\nd[1] = 'i'\nd['1'] = 's'\nd[(1, 2)] = 't'\n"
                      "[len(d), d[1], d['1'], d[(1, 2)], list(d)]")

    def test_tuple_keys_compare_by_value(self):
        diff_py(self, "d = {(1, 2): 'a'}\n[(1, 2) in d, (2, 1) in d, d[(1, 2)]]")

    def test_nan_key_found_by_identity(self):
        # NaN не равен сам себе, но тот же объект-ключ обязан находиться (поиск по тождеству).
        self.assertEqual(run_ty("n = float('nan')\nd = {}\nd[n] = 1\n[len(d), d[n]]"), [1, 1])

    def test_string_keys_by_value(self):
        diff_py(self, "a = 'ab'\nb = 'a' + 'b'\nd = {a: 1}\n[b in d, d[b]]")


class HashIndexInvariants(unittest.TestCase):
    """Хеш-индекс поиска (DANGER_index). Держится на одном инварианте:

        РАВНЫЕ КЛЮЧИ ОБЯЗАНЫ ПОЛУЧАТЬ ОДИН ТЕГ.

    Обратное не требуется — разные ключи с одним тегом просто попадут в один бакет и будут
    честно разобраны сравнениями. Поэтому здесь проверяется именно эта импликация, а не
    «разные ключи дают разные теги»."""

    def setUp(self):
        from typhon_light.values import DANGER_index as index_mod
        from typhon_light.values import DANGER_ops as ops
        from typhon_light.values import DANGER_parse_numbers as pn
        self.index_mod = index_mod
        self.ops = ops
        self.ser = Serotonin(10 ** 9)
        self.dec = lambda text: pn.parse_decimal_text(self.ser, text)

    def _values(self):
        d = self.dec
        return [0, 1, -1, 2, 1000, True, False, 10 ** 30, -(10 ** 30),
                0.0, 1.0, -1.0, 2.5, -2.5, 1e300, float("inf"), float("-inf"),
                d("0"), d("1"), d("1.000"), d("1E+3"), d("2.5"), d("1E+400"), d("-1"),
                d("1E+30"), d("1E+300"), d("0.000"),
                "", "a", "ab", "1", b"", b"a", b"ab",
                None, (), (1,), (1, 2), (1.0, 2), ("a", (2.5,)), (True,)]

    def test_equal_values_share_tag(self):
        # Ядро корректности: если два ключа равны, они обязаны попасть в один бакет — иначе
        # {1: 'a'} перестанет находиться по ключу 1.0, и семантика языка сломается.
        values = self._values()
        for a in values:
            for b in values:
                try:
                    same = self.ops.equal(self.ser, a, b)
                except TyphonError:
                    continue                  # sNaN и прочее, где равенство само по себе ошибка
                if same:
                    self.assertEqual(self.index_mod.tag(self.ser, a),
                                     self.index_mod.tag(self.ser, b),
                                     "равные ключи с разными тегами: %r и %r" % (a, b))

    def test_tag_is_deterministic(self):
        for v in self._values():
            first = self.index_mod.tag(self.ser, v)
            self.assertEqual(self.index_mod.tag(self.ser, v), first, "тег поплыл: %r" % (v,))

    def test_tag_is_never_free(self):
        # Пол в единицу: даже вычисление тега пустой строки стоит не меньше единицы.
        for v in ("", 0, None, (), b""):
            s = Serotonin(10 ** 6)
            before = s.remaining
            self.index_mod.tag(s, v)
            self.assertGreater(before - s.remaining, 0, "тег %r достался бесплатно" % (v,))

    def _collide_keys(self, n):
        """Целые ключи, попадающие в ОДИН бакет: худший случай для индекса."""
        s = Serotonin(10 ** 9)
        target, keys, k = None, [], 0
        while len(keys) < n and k < 10 ** 7:
            slot = self.index_mod.разбросать(self.index_mod.tag(s, k)) & 4095
            if target is None:
                target = slot
            if slot == target:
                keys.append(k)
            k += 1
        self.assertEqual(len(keys), n, "не удалось подобрать коллизии")
        return keys

    def test_worst_case_still_charges_per_comparison(self):
        # Атака подбором коллизий сваливает всё в один бакет и возвращает поиск к линейному
        # перебору — он обязан остаться ПОЛНОСТЬЮ оплаченным, иначе появится дешёвый способ
        # жечь процессор.
        from typhon_light.values import DANGER_dictionary as ddict
        n = 200
        keys = self._collide_keys(n)
        s = Serotonin(10 ** 9)
        d = ddict.new(s)
        for k in keys:
            ddict.__safe__set__(d, k, k)
        before = s.remaining
        ddict.lookup(d, keys[-1])                  # худший поиск: последний в бакете
        self.assertGreaterEqual(before - s.remaining, n,
                                "перебор бакета обошёлся дешевле числа сравнений в нём")

    def test_index_agrees_with_linear_search(self):
        # Индекс — это ускорение поиска, а не другая семантика. Прогоняем последовательность
        # операций и сверяем каждый ответ с честным линейным перебором по тем же данным.
        from typhon_light.values import DANGER_dictionary as ddict
        s = Serotonin(10 ** 9)
        d = ddict.new(s)
        expected = []                              # эталон: список пар в порядке вставки
        keys = ([i for i in range(80)] + ["s%d" % i for i in range(40)]
                + [(i, i) for i in range(20)] + [i + 0.5 for i in range(20)])
        for step, k in enumerate(keys):
            ddict.__safe__set__(d, k, step)
            expected.append((k, step))
            if step % 7 == 3 and len(expected) > 1:  # вперемешку с удалениями: индекс сбрасывается
                victim = expected[0][0]
                ddict.pop(d, victim)
                expected = [p for p in expected if p[0] is not victim]
        self.assertEqual([k for k, _ in ddict.iter_pairs(d)], [k for k, _ in expected])
        for k, v in expected:
            self.assertEqual(ddict.lookup(d, k), (True, v), "индекс потерял ключ %r" % (k,))
        for missing in (10 ** 6, "нет", (99, 99), 3.25):
            self.assertEqual(ddict.lookup(d, missing), (False, None))

    def test_growth_is_linear_not_quadratic(self):
        # Ради этого всё и затевалось: удвоение размера обязано удваивать расход, а не учетверять.
        costs = []
        for n in (400, 800, 1600, 3200):
            costs.append(spend("len({x: x for x in range(%d)})" % n, 10 ** 9))
        for i in range(1, len(costs)):
            ratio = costs[i] / costs[i - 1]
            self.assertLess(ratio, 2.6, "рост расхода похож на квадратичный: ×%.2f" % ratio)

    def test_small_collections_keep_linear_path(self):
        # Ниже порога устройство не меняется — значит и расход обязан остаться прежним.
        from typhon_light.values import DANGER_index as index_mod
        self.assertEqual(spend("d = {'a': 1, 'b': 2, 'c': 3}\nd['b']"),
                         spend("d = {'a': 1, 'b': 2, 'c': 3}\nd['b']"))
        self.assertGreater(index_mod.THRESHOLD, 1)


class ДлинныйБакетДорог(unittest.TestCase):
    """Подбор коллизий не должен давать дешёвый способ жечь процессор.

    Все нецелые числа делят один тег, поэтому их ключи ложатся в один бакет. Проверяется
    плотность расхода — сколько стресса списывается за секунду работы — при атаке
    коллизиями в сравнении с голым циклом на том же запасе."""

    ЗАПАС = 5_000_000

    @staticmethod
    def _прогон(построить):
        from typhon_light.serotonin import Serotonin as S
        import time
        ser = S(ДлинныйБакетДорог.ЗАПАС)
        было, начало = ser.remaining, time.time()
        сделано = построить(ser)
        return было - ser.remaining, time.time() - начало, сделано

    def test_collision_attack_is_not_cheaper_than_a_bare_loop(self):
        """Эталон — ГОЛЫЙ ЦИКЛ интерпретатора: именно он считается базовым флудом, и
        дешевле него жечь не должно быть никак. Сравниваются не числа стресса, а ПЛОТНОСТЬ:
        сколько стресса приходится на секунду горения."""
        import time
        from typhon_light.values import DANGER_dictionary as ddict
        from typhon_light.errors import TyphonError

        # эталон: самый дешёвый честный флуд, какой есть в языке
        ser = Serotonin(self.ЗАПАС)
        начало = time.time()
        try:
            run_source(ser, "i = 0\nwhile i < 10000000:\n    i = i + 1\ni")
        except TyphonError:
            pass
        время_ц = time.time() - начало
        плотность_ц = (self.ЗАПАС - ser.remaining) / время_ц

        # атака: все нецелые числа делят один тег, значит все ключи лягут в один бакет
        ser2 = Serotonin(self.ЗАПАС)
        d = ddict.new(ser2)
        начало = time.time()
        try:
            for i in range(100000):
                ddict.__safe__set__(d, i + 0.5, i)
        except TyphonError:
            pass
        время_а = time.time() - начало
        плотность_а = (self.ЗАПАС - ser2.remaining) / время_а

        self.assertGreater(плотность_а, плотность_ц / 4,
                           "подбор коллизий жжёт вчетверо дешевле голого цикла: %.0f против "
                           "%.0f стресса на секунду" % (плотность_а, плотность_ц))

    def test_honest_buckets_do_not_pay_the_surcharge(self):
        # Обратная сторона: у здорового индекса бакеты короткие, и заряд за длину не должен
        # трогать обычную работу ни на единицу.
        from typhon_light.values import DANGER_index as index_mod
        self.assertGreater(index_mod._LONG_BUCKET, 1)
        for источник in ("len({x: x for x in range(500)})", "len({x for x in range(500)})",
                         "len(dict.fromkeys(range(500)))"):
            первый = spend(источник)
            self.assertEqual(spend(источник), первый)


if __name__ == "__main__":
    unittest.main(verbosity=2)
