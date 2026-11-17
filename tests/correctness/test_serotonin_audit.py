# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Сверка оплаты с работой: места, где работа росла с размером входа, а плата — нет.

Каждый тест мерит РАСХОД серотонина, а не время: время зависит от машины, расход — нет.
Проверка всегда одна по смыслу — работа, которая растёт с величиной X, обязана стоить не
меньше X. Величины берутся маленькими, чтобы тест был быстрым; на больших та же форма
давала минуты процессора при запасе по умолчанию.

Отдельно — пути, которые раньше кончались внутренней ошибкой или падением процесса вместо
чистого отказа: они тоже про учёт, потому что расчёт цены не должен сам ломаться на
величине, заданной входом."""

import struct
import unittest

from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.evaluator import __run_internal as run_proc
from typhon_light.serotonin import Serotonin
from typhon_light.values import DANGER_serialize as S

ЗАПАС = 1_000_000_000


def расход(исходник, запас=ЗАПАС):
    r = run_proc(исходник, запас)
    if not r.ok:
        raise AssertionError("прогон упал: %s" % (r.error,))
    return запас - r.serotonin_remaining


def ошибка(исходник, запас=ЗАПАС):
    r = run_proc(исходник, запас)
    if r.ok:
        raise AssertionError("прогон прошёл, а должен был отказать")
    return r.error


class Регулярки(unittest.TestCase):
    """Копии массива захватов и регистров: длина задана шаблоном, копий — по одной на
    стартовую позицию, точку отката или окружение."""

    def test_search_pays_for_captures_per_position(self):
        группы, длина = 200, 300
        до = расход('p = tre.compile("x" + "()" * %d)\n0' % группы)
        после = расход('p = tre.compile("x" + "()" * %d)\np.search("y" * %d)' % (группы, длина))
        self.assertGreaterEqual(после - до, группы * длина)

    def test_lazy_backtrack_points_pay_for_registers(self):
        k = 300
        до = расход('p = tre.compile("a*?" * %d)\n0' % k)
        после = расход('p = tre.compile("a*?" * %d)\np.match("")' % k)
        self.assertGreaterEqual(после - до, k * k)

    def test_lookaround_pays_for_capture_snapshot(self):
        группы, повторов = 200, 300
        шаблон = '"()" * %d + "(?:(?!b)){%d}"' % (группы, повторов)
        до = расход('p = tre.compile(%s)\n0' % шаблон)
        после = расход('p = tre.compile(%s)\np.match("")' % шаблон)
        self.assertGreaterEqual(после - до, группы * повторов)

    def test_oversized_numbers_are_clean_errors(self):
        for исходник in ('tre.compile("a{" + "9" * 5000 + "}")',
                         'tre.compile("(?" + "9" * 5000 + ")")',
                         'tre.compile("(?(" + "9" * 5000 + ")a|b)")',
                         'tre.match("(a)", "a").expand("\\\\g<" + "9" * 5000 + ">")',
                         'tre.match("(a)", "a").expand("\\\\g<²>")'):
            with self.subTest(исходник=исходник):
                self.assertNotEqual(ошибка(исходник).kind, ErrorKind.INTERNAL)


class Формат(unittest.TestCase):

    def test_field_wider_than_machine_int_is_refused(self):
        e = ошибка('("{:" + "1" * 100000 + "}").format("a")')
        self.assertEqual(e.kind, ErrorKind.VALUE)
        self.assertIn("Too many decimal digits", e.message)

    def test_float_precision_is_paid_before_digits(self):
        точность = 200_000
        self.assertGreaterEqual(расход('x = 1.5\ny = f"{x:.%df}"\n0' % точность), точность)

    def test_index_digits_are_not_internal(self):
        for исходник in ('"{0[²]}".format({"²": 5})',
                         '"{99999999999999999999}".format(1)',
                         '"{0[99999999999999999999]}".format([1])'):
            with self.subTest(исходник=исходник):
                r = run_proc(исходник, ЗАПАС)
                if not r.ok:
                    self.assertNotEqual(r.error.kind, ErrorKind.INTERNAL)


class Методы(unittest.TestCase):

    def test_list_shift_pays_for_tail(self):
        n, раз = 20_000, 50
        база = расход("a = [0] * %d\n0" % n)
        for вызов in ("a.insert(0, 1)", "a.pop(0)", "a.remove(0)"):
            with self.subTest(вызов=вызов):
                исходник = "a = [0] * %d\nfor i in range(%d):\n    %s\n0" % (n, раз, вызов)
                self.assertGreaterEqual(расход(исходник) - база, (n - раз) * раз)

    def test_insert_index_past_ends_is_clamped(self):
        r = run_proc("a = [1, 2]\na.insert(100, 3)\na.insert(-100, 0)\na.insert(-1, 9)\na", ЗАПАС)
        self.assertTrue(r.ok, r.error)
        self.assertEqual(r.value, [0, 1, 2, 9, 3])

    def test_strip_chars_pays_for_product(self):
        данные, набор = 2000, 500
        исходник = ('c = "".join([chr(1000 + i) for i in range(%d)])\ns = "a" * %d\n'
                    % (набор, данные))
        до = расход(исходник + "0")
        после = расход(исходник + "x = s.strip(c)\n0")
        self.assertGreaterEqual(после - до, данные * набор)

    def test_search_methods_pay_for_length(self):
        n = 50_000
        до = расход('s = "x" * %d\n0' % n)
        for вызов in ('s.find("y")', 's.count("y")', 's.removeprefix("y")',
                      's.removesuffix("y")', 's.encode().find(b"y")'):
            with self.subTest(вызов=вызов):
                self.assertGreaterEqual(расход('s = "x" * %d\n%s\n0' % (n, вызов)) - до, n)


class Математика(unittest.TestCase):

    def test_lcm_pays_like_multiplication(self):
        a, b = "(1 << 3000) + 1", "(1 << 3001) + 3"
        до = расход("a = %s\nb = %s\n0" % (a, b))
        после = расход("a = %s\nb = %s\nx = math.lcm(a, b)\n0" % (a, b))
        self.assertGreaterEqual(после - до, 3000 * 3000)

    def test_gcd_pays_like_division(self):
        a, b = "(1 << 3000) + 1", "(1 << 3001) + 3"
        до = расход("a = %s\nb = %s\n0" % (a, b))
        после = расход("a = %s\nb = %s\nx = math.gcd(a, b)\n0" % (a, b))
        self.assertGreaterEqual(после - до, 3000 * 3000)

    def test_gcd_lcm_values(self):
        import math
        for аргументы in ((), (0, -4), (-3, 4), (0, 5), (-6,), (12, 18, 30)):
            with self.subTest(аргументы=аргументы):
                исходник = "[math.gcd(%s), math.lcm(%s)]" % (
                    ", ".join(map(str, аргументы)), ", ".join(map(str, аргументы)))
                r = run_proc(исходник, ЗАПАС)
                self.assertTrue(r.ok, r.error)
                self.assertEqual(r.value, [math.gcd(*аргументы), math.lcm(*аргументы)])

    def test_trivial_power_of_long_exponent_is_cheap(self):
        r = run_proc("e = (1 << 20000) + 1\n[1 ** e, 0 ** e, (-1) ** e, (-1) ** (e + 1)]", ЗАПАС)
        self.assertTrue(r.ok, r.error)
        self.assertEqual(r.value, [1, 0, -1, 1])

    def test_decimal_hash_pays_for_exponent(self):
        from typhon_light.values import DANGER_decimal as dv
        s = Serotonin(ЗАПАС)
        d = dv.make_fin(s, 0, (1,), 1 << 100_000)
        до = s.remaining
        hash(d)
        self.assertGreaterEqual(до - s.remaining, 100_000)


class Интерпретатор(unittest.TestCase):

    def test_global_pays_for_each_name(self):
        имён, вызовов = 300, 100
        def исходник(n):
            return ("def f():\n    global %s\nfor i in range(%d):\n    f()\n0"
                    % (", ".join("g%d" % k for k in range(n)), вызовов))
        self.assertGreaterEqual(расход(исходник(имён)) - расход(исходник(1)),
                                (имён - 1) * вызовов)

    def test_long_name_pays_on_every_access(self):
        длина, раз = 5000, 200
        имя = "a" * длина
        исходник = "%s = 1\nfor i in range(%d):\n    %s\n0" % (имя, раз, имя)
        короткий = "b = 1\nfor i in range(%d):\n    b\n0" % раз
        self.assertGreaterEqual(расход(исходник) - расход(короткий), длина * раз)

    def test_many_comprehension_fors_burn_not_crash(self):
        исходник = "[1 " + " ".join("for a%d in [1]" % k for k in range(400)) + "]"
        e = ошибка(исходник, 10_000_000)
        self.assertEqual(e.kind, ErrorKind.BURNOUT)

    def test_range_length_overflow_is_clean(self):
        self.assertEqual(ошибка("len(range(2 ** 70))").kind, ErrorKind.VALUE)


class Индекс(unittest.TestCase):
    """Честные ключи не должны сваливаться в считанные бакеты: длинный бакет оплачивается
    квадратично, и словарь из обычных ключей выжигал весь запас."""

    def test_power_of_two_multiples_spread(self):
        self.assertLess(расход("d = {}\nfor i in range(2000):\n    d[i * 4096] = 1\nlen(d)"),
                        5_000_000)

    def test_fractional_keys_spread(self):
        self.assertLess(расход("d = {}\nfor i in range(2000):\n    d[i + 0.5] = 1\nlen(d)"),
                        5_000_000)

    def test_equal_numbers_of_different_types_still_meet(self):
        исходник = ("d = {}\nfor i in range(100):\n    d[i + 0.5] = i\n"
                    "d[10 ** 30] = 'big'\nd[1e300] = 'f'\n"
                    "[d[Decimal('3.5')], d[Decimal('1E+30')], d[int(1e300)], Decimal('0.50') in d]")
        r = run_proc(исходник, ЗАПАС)
        self.assertTrue(r.ok, r.error)
        self.assertEqual(r.value, [3, "big", "f", True])


def _u32(x):
    return struct.pack(">I", x)


def _кадр(записи):
    return (_u32(S.MAGIC_START) + _u32(len(записи)) + b"".join(записи)
            + _u32(len(записи) - 1) + _u32(S.MAGIC_END))


class Распаковка(unittest.TestCase):
    """Кадр от исполнителя — недоверенный вход. Распаковка на стороне хоста платит за свою
    работу и не даёт кадру уронить процесс."""

    def test_tuple_chain_is_linear(self):
        n = 20_000
        записи = [bytes([S._T_TUPLE]) + _u32(0)]
        записи += [bytes([S._T_TUPLE]) + _u32(1) + _u32(i - 1) for i in range(1, n + 1)]
        s = Serotonin(ЗАПАС)
        S.unpack(s, _кадр(записи))
        self.assertLess(ЗАПАС - s.remaining, 30 * n)

    def test_shared_subtuple_key_pays_for_expanded_tree(self):
        n = 40                                      # развёрнутое дерево — 2^40 узлов
        записи = [bytes([S._T_TUPLE]) + _u32(0)]
        записи += [bytes([S._T_TUPLE]) + _u32(2) + _u32(i - 1) + _u32(i - 1)
                   for i in range(1, n + 1)]
        записи += [bytes([S._T_NONE]), bytes([S._T_DICT]) + _u32(1) + _u32(n) + _u32(n + 1)]
        with self.assertRaises(TyphonError) as e:
            S.unpack(Serotonin(ЗАПАС), _кадр(записи))
        self.assertEqual(e.exception.kind, ErrorKind.BURNOUT)

    def test_deep_tuple_key_is_refused(self):
        n = 200_000                                 # хэш такого ключа роняет процесс
        записи = [bytes([S._T_TUPLE]) + _u32(0)]
        записи += [bytes([S._T_TUPLE]) + _u32(1) + _u32(i - 1) for i in range(1, n + 1)]
        записи += [bytes([S._T_NONE]), bytes([S._T_DICT]) + _u32(1) + _u32(n) + _u32(n + 1)]
        with self.assertRaises(TyphonError) as e:
            S.unpack(Serotonin(ЗАПАС), _кадр(записи))
        self.assertEqual(e.exception.kind, ErrorKind.PROTOCOL_VIOLATION)

    def test_long_decimal_fields_are_violations(self):
        for поле in ("coeff", "exp"):
            with self.subTest(поле=поле):
                большое = b"\x01" * 2000
                короткое = b"\x01"
                coeff, exp = (большое, короткое) if поле == "coeff" else (короткое, большое)
                запись = (bytes([S._T_DEC, S._D_FINITE, 0])
                          + bytes([0]) + _u32(len(coeff)) + coeff
                          + bytes([0]) + _u32(len(exp)) + exp)
                with self.assertRaises(TyphonError) as e:
                    S.unpack(Serotonin(ЗАПАС), _кадр([запись]))
                self.assertEqual(e.exception.kind, ErrorKind.PROTOCOL_VIOLATION)


if __name__ == "__main__":
    unittest.main()
