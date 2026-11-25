# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""СТОРОЖ ИНВАРИАНТА: «ничего гостедоступного не бесплатно».

Для КАЖДОЙ гостедоступной операции (встройка, метод str/list/tuple/dict, функция/константа math,
метод/член tre-семейства, член probe) проверяем, что её impl СПИСЫВАЕТ серотонин САМ — зовём impl
напрямую с голодным `Serotonin(1)` (минуя заряд диспетчера resolve_method) и требуем выгорания.

Зачем в изоляции: так проверяется САМОДОСТАТОЧНОСТЬ слоя — операция списывает на своём входе, а не только
потому что диспетчер списал за неё. Если будущая правка снимет заряд у диспетчера/эвалюатора — операция
всё равно платит. Это страховочная сеть: открыли новый метод и забыли списать — сторож падает.

Принуждение полноты: сторож идёт по РЕАЛЬНЫМ таблицам диспетчеризации; если для ключа нет сэмпла
аргументов — тест ПАДАЕТ. То есть нельзя добавить операцию в ИЗВЕСТНУЮ таблицу, не покрыв её сторожем.

ГРАНИЦА сторожа (важно!): он принуждает полноту лишь ВНУТРИ известных таблиц. Появление НОВОЙ
таблицы/поверхности (например, новый реестр статиков или новый модуль) он сам
НЕ обнаружит. Завёл новую гостедоступную поверхность → ОБЯЗАН добавить сюда новый тест-метод, который
её перечисляет и проверяет на голодном Serotonin(1). См. маяки «ИНВАРИАНТ ОТКРЫТИЯ» в реестрах.
"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.evaluator import Evaluator, _Exit
import typhon_light.builtins as B
from typhon_light.values import DANGER_methods as M
from typhon_light.values import DANGER_math as MATH
from typhon_light.values import DANGER_regex as RX
from typhon_light.values import DANGER_probe as PROBE
from typhon_light.values import DANGER_decimal as DEC
from typhon_light.values.DANGER_dictionary import TyphonDict
from typhon_light.values.DANGER_set import TyphonSet

RICH = 10 ** 7          # богатый запас — для построения вспомогательных объектов (Pattern/Match/словарь)


def _rich_dict():
    return TyphonDict(Serotonin(RICH), [("q", 1)])


# ── сэмплы валидных аргументов (валидные — чтобы операция дошла до своего заряда, а не упала на типе) ──

_BUILTIN_ARGS = {
    "getattr": (1, "missing", None),
    "dir": ([],), "hasattr": ([], "append"),
    "abs": (-1,), "all": ([1],), "any": ([1],), "bin": (5,), "bool": (1,), "chr": (65,),
    "divmod": (7, 2), "float": (1,), "hash": (1,), "hex": (255,), "id": (object(),),
    "int": ("5",), "len": ([1, 2],), "print": ("x",), "max": (1, 2), "min": (1, 2), "oct": (8,), "ord": ("a",),
    "pow": (2, 3), "repr": (1,), "round": (1.5,), "sorted": ([3, 1, 2],), "str": (1,),
    "sum": ([1, 2, 3],), "type": (1,), "enumerate": ([1],), "reversed": ([1, 2],),
    "zip": ([1], [2]), "range": (3,), "eval": ("1+1",), "exec": ("1+1",), "exit": (), "quit": (),
    "Decimal": ("1.5",), "dict": (), "list": ((1, 2),), "tuple": ((1, 2),),
    "set": ((1, 2, 3),),
    "bytes": (3,),
    "isinstance": (1, "int"), "tre": (), "probe": (),
}

_BYTES_ARGS = {
    "decode": ("utf-8",), "hex": (),
    "upper": (), "lower": (),
    "strip": (), "lstrip": (), "rstrip": (),
    "split": (), "rsplit": (), "join": ([b"x", b"y"],),
    "replace": (b"a", b"z"),
    "startswith": (b"a",), "endswith": (b"c",),
    "find": (b"a",), "rfind": (b"a",), "index": (b"a",), "rindex": (b"a",),
    "count": (b"a",),
    "isalpha": (), "isdigit": (), "isspace": (), "isalnum": (), "isupper": (), "islower": (),
    "istitle": (), "isascii": (),
    "title": (), "capitalize": (), "swapcase": (),
    "zfill": (10,), "ljust": (10,), "rjust": (10,), "center": (10,),
    "partition": (b"b",), "rpartition": (b"b",), "splitlines": (),
    "removeprefix": (b"a",), "removesuffix": (b"c",), "expandtabs": (),
    "translate": (None,),
}

_STR_ARGS = {
    "upper": (), "lower": (), "strip": (), "lstrip": (), "rstrip": (), "split": (),
    "join": ([],), "replace": ("a", "b"), "startswith": ("a",), "endswith": ("c",),
    "find": ("a",), "count": ("a",), "isalpha": (), "isdigit": (), "isspace": (),
    "index": ("a",), "rfind": ("a",), "rindex": ("a",), "rsplit": (), "splitlines": (),
    "partition": ("b",), "rpartition": ("b",),
    "isalnum": (), "isnumeric": (), "isdecimal": (), "islower": (), "isupper": (), "istitle": (),
    "isascii": (), "isidentifier": (), "isprintable": (),
    "title": (), "capitalize": (), "swapcase": (), "casefold": (),
    "zfill": (10,), "ljust": (10,), "rjust": (10,), "center": (10,),
    "removeprefix": ("a",), "removesuffix": ("c",), "expandtabs": (),
    "translate": (_rich_dict(),), "format": (), "format_map": (_rich_dict(),),
    "encode": ("utf-8",),
}

_LIST_ARGS = {
    "append": (9,), "clear": (), "copy": (), "count": (1,), "extend": ([7],), "index": (1,),
    "insert": (0, 9), "pop": (), "remove": (1,), "reverse": (), "sort": (),
}

_TUPLE_ARGS = {"count": (1,), "index": (1,)}

_SET_ARGS = {
    "add": (1,), "discard": (1,), "remove": (1,), "pop": (), "clear": (), "copy": (),
    "union": ([4, 5],), "intersection": ([2, 3],), "difference": ([2],),
    "symmetric_difference": ([3, 4],),
    "update": ([4, 5],), "difference_update": ([2],), "intersection_update": ([2, 3],),
    "symmetric_difference_update": ([3, 4],),
    "issubset": ([1, 2, 3, 4],), "issuperset": ([1],), "isdisjoint": ([9],),
}

_DICT_ARGS = {
    "clear": (), "copy": (), "get": ("a",), "items": (), "keys": (), "pop": ("a",),
    "setdefault": ("z", 9), "update": (_rich_dict(),), "values": (), "popitem": (),
}

_INT_ARGS = {"bit_length": (), "as_integer_ratio": ()}

_FLOAT_ARGS = {"is_integer": (), "hex": (), "as_integer_ratio": ()}

_DEC_ARGS = {
    "is_nan": (), "is_infinite": (), "is_finite": (), "is_zero": (),
    "is_signed": (), "is_qnan": (), "is_snan": (),
}

_STATIC_ARGS = {
    ("float", "fromhex"): ("1.0",),
    ("dict", "fromkeys"): ([1, 2, 3],),
    ("str", "maketrans"): ("ab", "xy"),
    ("bytes", "maketrans"): (b"ab", b"xy"),
}

_MATH_ARGS = {
    "sin": (0.5,), "cos": (0.5,), "tan": (0.5,), "asin": (0.5,), "acos": (0.5,), "atan": (0.5,),
    "sinh": (0.5,), "cosh": (0.5,), "tanh": (0.5,), "asinh": (0.5,), "acosh": (2.0,), "atanh": (0.5,),
    "exp": (1.0,), "expm1": (0.5,), "exp2": (1.0,), "log2": (2.0,), "log10": (2.0,), "log1p": (0.5,),
    "sqrt": (2.0,), "cbrt": (2.0,), "fabs": (-1.5,), "degrees": (1.0,), "radians": (1.0,),
    "gamma": (2.0,), "lgamma": (2.0,), "erf": (0.5,), "erfc": (0.5,),
    "atan2": (1.0, 2.0), "pow": (2.0, 3.0), "copysign": (1.0, -1.0), "fmod": (5.0, 3.0),
    "remainder": (5.0, 3.0),
    "log": (8.0,), "ldexp": (1.0, 2), "frexp": (8.0,), "modf": (3.5,), "ulp": (1.0,),
    "nextafter": (1.0, 2.0), "isclose": (1.0, 1.0),
    "isnan": (0.0,), "isinf": (0.0,), "isfinite": (0.0,),
    "trunc": (2.5,), "floor": (2.5,), "ceil": (2.5,),
    "isqrt": (10,), "gcd": (12, 8), "lcm": (4, 6),
    "fsum": ([1.0, 2.0],), "hypot": (3.0, 4.0), "dist": ([0.0], [1.0]),
    "factorial": (5,), "perm": (5, 2), "comb": (5, 2), "prod": ([2, 3],),
}

_REMODULE_ARGS = {
    "search": ("a", "xax"), "match": ("a", "ax"), "fullmatch": ("a", "a"),
    "findall": ("a", "aaa"), "finditer": ("a", "aaa"), "sub": ("a", "x", "aaa"),
    "subn": ("a", "x", "aaa"), "split": ("a", "xax"), "escape": ("a.b",), "compile": ("a",),
}

_PATTERN_ARGS = {
    "search": ("xax",), "match": ("ax",), "fullmatch": ("a",), "findall": ("aaa",),
    "finditer": ("aaa",), "split": ("xax",), "sub": ("x", "aaa"), "subn": ("x", "aaa"),
}

_MATCH_ARGS = {
    "group": (0,), "groups": (), "groupdict": (), "start": (0,), "end": (0,), "span": (0,),
    "expand": ("z",),
}


class TestGuardrailNothingFree(unittest.TestCase):

    # ── общий механизм: импл по bound-обёртке должен выгореть на Serotonin(1) ──

    def _burns_bound(self, bound, args, label):
        self.assertIsNotNone(bound, "%s: не нашёлся (None)" % label)
        s = Serotonin(1)
        try:
            r = bound(s, list(args), {})
        except TyphonError as e:
            self.assertEqual(e.kind, ErrorKind.BURNOUT,
                             "%s: ошибка %s, а ждали выгорание (значит не списал/упал на типе)" % (label, e.kind))
            return
        self.fail("%s: НЕ СПИСАЛ — вернул %r (остаток %d). Операция бесплатна!" % (label, r, s.remaining))

    def _check_method_table(self, value_factory, table, samples, label):
        for name in sorted(table):
            self.assertIn(name, samples, "%s.%s: НЕТ СЭМПЛА в стороже — добавь аргументы" % (label, name))
            with self.subTest("%s.%s" % (label, name)):
                value = value_factory()
                bound = M.lookup(value, name)
                self._burns_bound(bound, samples[name], "%s.%s" % (label, name))

    # ── встройки (через Evaluator с голодным серотонином) ──

    def test_builtins_self_charge(self):
        reg = B._REGISTRY
        for name in sorted(reg):
            self.assertIn(name, _BUILTIN_ARGS, "встройка %s: НЕТ СЭМПЛА в стороже" % name)
            with self.subTest(name):
                s = Serotonin(1)
                ev = Evaluator(s)
                try:
                    r = reg[name](ev, list(_BUILTIN_ARGS[name]), {})
                except TyphonError as e:
                    self.assertEqual(e.kind, ErrorKind.BURNOUT,
                                     "встройка %s: ошибка %s, ждали выгорание" % (name, e.kind))
                    continue
                except _Exit:
                    self.fail("встройка %s: дошла до _Exit без выгорания (не списала до выхода)" % name)
                self.fail("встройка %s: НЕ СПИСАЛА — вернула %r" % (name, r))

    # ── методы типов ──

    def test_str_methods_self_charge(self):
        self._check_method_table(lambda: "abcabc", M._STR_METHODS, _STR_ARGS, "str")

    def test_bytes_methods_self_charge(self):
        self._check_method_table(lambda: b"abcabc", M._BYTES_METHODS, _BYTES_ARGS, "bytes")

    def test_list_methods_self_charge(self):
        self._check_method_table(lambda: [1, 2, 3], M._LIST_METHODS, _LIST_ARGS, "list")

    def test_tuple_methods_self_charge(self):
        self._check_method_table(lambda: (1, 2, 3), M._TUPLE_METHODS, _TUPLE_ARGS, "tuple")

    def test_dict_methods_self_charge(self):
        # словарю и вызову — ОДИН голодный серотонин (что бы импл ни заряжал — выгорит)
        for name in sorted(M._DICT_METHODS):
            self.assertIn(name, _DICT_ARGS, "dict.%s: НЕТ СЭМПЛА" % name)
            with self.subTest("dict.%s" % name):
                s = Serotonin(1)
                d = TyphonDict(s, [("a", 1), ("b", 2)])
                bound = M.lookup(d, name)
                self._burns_bound(bound, _DICT_ARGS[name], "dict.%s" % name)

    def test_set_methods_self_charge(self):
        # множеству и вызову — голодный серотонин; конструктор сырой, поэтому постройка бесплатна,
        # а любой метод обязан списать (с self._serotonin или с переданного) → выгорание
        for name in sorted(M._SET_METHODS):
            self.assertIn(name, _SET_ARGS, "set.%s: НЕТ СЭМПЛА" % name)
            with self.subTest("set.%s" % name):
                s = Serotonin(1)
                st = TyphonSet(s, [1, 2, 3])
                bound = M.lookup(st, name)
                self._burns_bound(bound, _SET_ARGS[name], "set.%s" % name)

    # ── числа: int / float / Decimal ──

    def test_int_methods_self_charge(self):
        self._check_method_table(lambda: 123456789, M._INT_METHODS, _INT_ARGS, "int")

    def test_float_methods_self_charge(self):
        self._check_method_table(lambda: 2.5, M._FLOAT_METHODS, _FLOAT_ARGS, "float")

    def test_dec_methods_self_charge(self):
        # Dec минтим фабрикой (1.5); приёмнику дадим богатый запас, метод проверяем голодным Serotonin(1)
        self._check_method_table(lambda: DEC.make_fin(Serotonin(RICH), 0, (1, 5), -1),
                                 M._DEC_METHODS, _DEC_ARGS, "Decimal")

    # ── внутренние O(1)-хелперы math списывают сами (защита по слоям, независимо от диспетчера) ──

    def test_math_helpers_self_charge(self):
        cases = [
            ("_arity", lambda: MATH._arity(Serotonin(1), (1,), 1, 1, "x")),
            ("_to_int", lambda: MATH._to_int(Serotonin(1), 5, "x")),
            ("_to_float", lambda: MATH._to_float(Serotonin(1), 5)),       # тривиальная ветка int/float
            ("_domain", lambda: MATH._domain(Serotonin(1), abs, -1)),
        ]
        for label, call in cases:
            with self.subTest(label):
                with self.assertRaises(TyphonError) as cm:
                    call()
                self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT,
                                 "хелпер math.%s не списал сам" % label)

    # ── статические методы типов (float.fromhex, dict.fromkeys) ──

    def test_statics_self_charge(self):
        for tname, table in sorted(B._STATICS.items()):
            for attr in sorted(table):
                key = (tname, attr)
                self.assertIn(key, _STATIC_ARGS, "%s.%s: НЕТ СЭМПЛА в стороже" % (tname, attr))
                with self.subTest("%s.%s" % (tname, attr)):
                    s = Serotonin(1)
                    ev = Evaluator(s)
                    try:
                        r = table[attr](s, list(_STATIC_ARGS[key]), {})
                    except TyphonError as e:
                        self.assertEqual(e.kind, ErrorKind.BURNOUT,
                                         "%s.%s: ошибка %s, ждали выгорание" % (tname, attr, e.kind))
                        continue
                    self.fail("%s.%s НЕ СПИСАЛ -> %r" % (tname, attr, r))

    # ── math: функции и константы ──

    def test_math_functions_self_charge(self):
        self._check_method_table(lambda: MATH.MATH_MODULE, MATH._DISPATCH, _MATH_ARGS, "math")

    def test_math_constants_self_charge(self):
        for name in sorted(MATH._CONSTS):
            with self.subTest("math.%s" % name):
                getter = M.member_read_lookup(MATH.MATH_MODULE, name)
                self.assertIsNotNone(getter, "math.%s: член не нашёлся" % name)
                s = Serotonin(1)
                with self.assertRaises(TyphonError) as cm:
                    getter(s)
                self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT, "math.%s не списала" % name)

    # ── tre-семейство: модуль, шаблон, совпадение + члены ──

    def test_remodule_methods_self_charge(self):
        self._check_method_table(lambda: RX.RE_MODULE, RX._RE_DISPATCH, _REMODULE_ARGS, "tre")

    def test_pattern_methods_self_charge(self):
        def make_pat():
            return M.lookup(RX.RE_MODULE, "compile")(Serotonin(RICH), ["a(b)c"], {})
        self._check_method_table(make_pat, RX._PAT_DISPATCH, _PATTERN_ARGS, "Pattern")

    def test_match_methods_self_charge(self):
        def make_match():
            rich = Serotonin(RICH)
            comp = M.lookup(RX.RE_MODULE, "compile")(rich, ["a(b)c"], {})
            return M.lookup(comp, "search")(rich, ["xabcy"], {})
        self._check_method_table(make_match, RX._MATCH_DISPATCH, _MATCH_ARGS, "Match")

    def test_match_members_self_charge(self):
        rich = Serotonin(RICH)
        comp = M.lookup(RX.RE_MODULE, "compile")(rich, ["a(b)c"], {})
        match = M.lookup(comp, "search")(rich, ["xabcy"], {})
        for name in sorted(RX._MATCH_READ):
            with self.subTest("Match.%s" % name):
                getter = M.member_read_lookup(match, name)
                self.assertIsNotNone(getter, "Match.%s: член не нашёлся" % name)
                s = Serotonin(1)
                with self.assertRaises(TyphonError) as cm:
                    getter(s)
                self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT, "Match.%s не списала" % name)

    def test_re_flags_self_charge(self):
        for name in sorted(RX._RE_FLAG_VALUES):
            with self.subTest("tre.%s" % name):
                getter = M.member_read_lookup(RX.RE_MODULE, name)
                self.assertIsNotNone(getter, "tre.%s: флаг не нашёлся" % name)
                s = Serotonin(1)
                with self.assertRaises(TyphonError) as cm:
                    getter(s)
                self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT, "tre.%s не списала" % name)

    # ── probe (пробник для тестов; в работе выключен флагом, но и он не бесплатен) ──

    def test_probe_members_self_charge(self):
        for name in ("a", "b", "c"):
            with self.subTest("probe.%s" % name):
                getter = M.member_read_lookup(PROBE.PROBE, name)
                self.assertIsNotNone(getter, "probe.%s: член не нашёлся" % name)
                s = Serotonin(1)
                with self.assertRaises(TyphonError) as cm:
                    getter(s)
                self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT, "probe.%s не списала" % name)


if __name__ == "__main__":
    unittest.main()
