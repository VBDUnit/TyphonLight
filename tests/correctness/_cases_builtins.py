# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""_cases_builtins.py — случаи прямой работы для встроенных функций, статик типов и math.

Ожидаемые значения даёт настоящий Python (см. `_positive.py`). Для `math` сверка идёт
с допуском: `Typhon.md` (раздел «Язык», «Отличия от Python») оговаривает, что последний разряд дробной тригонометрии и
логарифмов может зависеть от платформы.

`eval`/`exec` исполняют Typhon, а не Python, поэтому оракулом здесь служит не питоновский
`eval`, а ожидаемое значение — эти два случая вынесены в `САМОПРОВЕРКА` и сверяются напрямую.
"""

СЛУЧАИ = {
    "builtin.dir": ["'append' in dir([])"],
    "builtin.hasattr": ["hasattr([], 'append')", "hasattr(1, 'missing')"],
    # ── преобразования и числа ──
    "builtin.getattr": ["getattr(math, 'pi')", "getattr([], 'missing', None)"],
    "builtin.abs": ["abs(-5)", "abs(5)", "abs(-1.5)", "abs(0)"],
    "builtin.bin": ["bin(5)", "bin(0)", "bin(-5)"],
    "builtin.oct": ["oct(8)", "oct(0)", "oct(-8)"],
    "builtin.hex": ["hex(255)", "hex(0)", "hex(-255)"],
    "builtin.chr": ["chr(65)", "chr(1071)", "chr(48)"],
    "builtin.ord": ["ord('A')", "ord('я')", "ord('0')"],
    "builtin.int": ["int('42')", "int(1.9)", "int('ff', 16)", "int('101', 2)", "int(True)"],
    "builtin.float": ["float('1.5')", "float(2)", "float('-0.25')"],
    "builtin.bool": ["bool(1)", "bool(0)", "bool('')", "bool([1])", "bool([])"],
    "builtin.round": ["round(1.567)", "round(1.567, 2)", "round(2.5)", "round(1234, -2)"],
    "builtin.divmod": ["divmod(7, 2)", "divmod(-7, 2)", "divmod(7.5, 2)"],
    "builtin.pow": ["pow(2, 3)", "pow(2, 3, 5)", "pow(2, 0)", "pow(2.0, 3)"],
    "builtin.Decimal": ["str(Decimal('1.5'))", "str(Decimal('1.5') + Decimal('2'))",
                        "str(Decimal(3))"],

    # ── последовательности ──
    "builtin.len": ["len('abc')", "len([1, 2])", "len({1: 2})", "len({1, 2})", "len(())"],
    "builtin.list": ["list('ab')", "list((1, 2))", "list({1: 2})", "list([])"],
    "builtin.tuple": ["tuple([1, 2])", "tuple('ab')", "tuple([])"],
    "builtin.dict": ["dict([(1, 2)])", "dict()", "len(dict([(1, 2), (3, 4)]))"],
    "builtin.set": ["set([1, 2, 2])", "set('ab')", "set()"],
    "builtin.str": ["str(5)", "str([1, 2])", "str(None)", "str(True)"],
    "builtin.repr": ["repr('a')", "repr([1, 'b'])", "repr(None)"],
    "builtin.bytes": ["bytes([97, 98])", "bytes('ab', 'utf-8')", "bytes(3)"],
    "builtin.range": ["list(range(3))", "list(range(1, 4))", "list(range(1, 10, 3))",
                      "list(range(3, 0, -1))"],
    "builtin.enumerate": ["list(enumerate(['a', 'b']))", "list(enumerate(['a'], 5))"],
    "builtin.zip": ["list(zip([1, 2], 'ab'))", "list(zip([1], [2], [3]))", "list(zip([], []))"],
    "builtin.reversed": ["list(reversed([1, 2, 3]))", "list(reversed('ab'))"],
    "builtin.sorted": ["sorted([3, 1, 2])", "sorted([3, 1, 2], reverse=True)",
                       "sorted('cba')", "sorted([])"],

    # ── свёртки ──
    "builtin.sum": ["sum([1, 2, 3])", "sum([1, 2], 10)", "sum([])", "sum([1.5, 2.5])"],
    "builtin.max": ["max([1, 3, 2])", "max(1, 3)", "max('abc')"],
    "builtin.min": ["min([1, 3, 2])", "min(1, 3)", "min('abc')"],
    "builtin.all": ["all([True, True])", "all([True, False])", "all([])"],
    "builtin.any": ["any([False, True])", "any([False, False])", "any([])"],

    # ── рефлексия ──
    # ── статики типов ──
    "static.dict": ["dict.fromkeys([1, 2])", "dict.fromkeys([1], 'z')", "dict.fromkeys([])"],
    "static.float": ["float.fromhex('0x1.8p+0')", "float.fromhex('0x1p+0')"],
    "static.str": ["'abc'.translate(str.maketrans('a', 'z'))",
                   "'abc'.translate(str.maketrans('ab', 'zy'))"],
    "static.bytes": ["b'abc'.translate(bytes.maketrans(b'a', b'z'))",
                     "b'abc'.translate(bytes.maketrans(b'ab', b'zy'))"],

    # ── math: константы ──
    "math.pi": ["math.pi", "math.pi > 3"],
    "math.e": ["math.e", "math.e > 2"],
    "math.tau": ["math.tau", "math.tau > 6"],
    "math.inf": ["math.inf", "math.inf > 0"],
    "math.nan": ["math.isnan(math.nan)"],

    # ── math: тригонометрия ──
    "math.sin": ["math.sin(0)", "math.sin(1)"],
    "math.cos": ["math.cos(0)", "math.cos(1)"],
    "math.tan": ["math.tan(0)", "math.tan(1)"],
    "math.asin": ["math.asin(0)", "math.asin(0.5)"],
    "math.acos": ["math.acos(1)", "math.acos(0.5)"],
    "math.atan": ["math.atan(0)", "math.atan(1)"],
    "math.atan2": ["math.atan2(1, 1)", "math.atan2(0, 1)"],
    "math.sinh": ["math.sinh(0)", "math.sinh(1)"],
    "math.cosh": ["math.cosh(0)", "math.cosh(1)"],
    "math.tanh": ["math.tanh(0)", "math.tanh(1)"],
    "math.asinh": ["math.asinh(0)", "math.asinh(1)"],
    "math.acosh": ["math.acosh(1)", "math.acosh(2)"],
    "math.atanh": ["math.atanh(0)", "math.atanh(0.5)"],
    "math.degrees": ["math.degrees(math.pi)", "math.degrees(0)"],
    "math.radians": ["math.radians(180)", "math.radians(0)"],

    # ── math: степени и корни ──
    "math.sqrt": ["math.sqrt(4)", "math.sqrt(2)", "math.sqrt(0)"],
    "math.cbrt": ["math.cbrt(8)", "math.cbrt(27)"],
    "math.isqrt": ["math.isqrt(17)", "math.isqrt(16)", "math.isqrt(0)"],
    "math.exp": ["math.exp(0)", "math.exp(1)"],
    "math.exp2": ["math.exp2(3)", "math.exp2(0)"],
    "math.expm1": ["math.expm1(0)", "math.expm1(1)"],
    "math.log": ["math.log(1)", "math.log(math.e)", "math.log(8, 2)"],
    "math.log10": ["math.log10(100)", "math.log10(1)"],
    "math.log2": ["math.log2(8)", "math.log2(1)"],
    "math.log1p": ["math.log1p(0)", "math.log1p(1)"],
    "math.pow": ["math.pow(2, 3)", "math.pow(2, 0)"],
    "math.ldexp": ["math.ldexp(1, 3)", "math.ldexp(0.5, 2)"],
    "math.frexp": ["math.frexp(8)", "math.frexp(0)"],

    # ── math: округление и знак ──
    "math.ceil": ["math.ceil(1.2)", "math.ceil(-1.2)", "math.ceil(2)"],
    "math.floor": ["math.floor(1.8)", "math.floor(-1.8)", "math.floor(2)"],
    "math.trunc": ["math.trunc(1.8)", "math.trunc(-1.8)"],
    "math.fabs": ["math.fabs(-2)", "math.fabs(2)"],
    "math.copysign": ["math.copysign(3, -1)", "math.copysign(3, 1)"],
    "math.fmod": ["math.fmod(7, 3)", "math.fmod(-7, 3)"],
    "math.remainder": ["math.remainder(7, 3)", "math.remainder(5, 2)"],
    "math.modf": ["math.modf(1.5)", "math.modf(-1.5)"],
    "math.nextafter": ["math.nextafter(1, 2) > 1", "math.nextafter(1, 0) < 1"],
    "math.ulp": ["math.ulp(1) > 0", "math.ulp(1000) > math.ulp(1)"],

    # ── math: комбинаторика и целые ──
    "math.factorial": ["math.factorial(5)", "math.factorial(0)"],
    "math.comb": ["math.comb(5, 2)", "math.comb(5, 0)"],
    "math.perm": ["math.perm(5, 2)", "math.perm(5)"],
    "math.gcd": ["math.gcd(12, 18)", "math.gcd(7, 13)", "math.gcd(12, 18, 24)"],
    "math.lcm": ["math.lcm(4, 6)", "math.lcm(3, 5)", "math.lcm(2, 3, 4)"],

    # ── math: агрегаты и предикаты ──
    "math.fsum": ["math.fsum([0.1, 0.2, 0.3])", "math.fsum([])"],
    "math.prod": ["math.prod([2, 3, 4])", "math.prod([])", "math.prod([2, 3], start=10)"],
    "math.hypot": ["math.hypot(3, 4)", "math.hypot(3, 4, 12)"],
    "math.dist": ["math.dist([0, 0], [3, 4])", "math.dist([1], [2])"],
    "math.isclose": ["math.isclose(1.0, 1.0)", "math.isclose(1.0, 1.1)",
                     "math.isclose(1.0, 1.1, rel_tol=0.2)"],
    "math.isfinite": ["math.isfinite(1)", "math.isfinite(math.inf)"],
    "math.isinf": ["math.isinf(math.inf)", "math.isinf(1)"],
    "math.isnan": ["math.isnan(math.nan)", "math.isnan(1)"],
    "math.erf": ["math.erf(0)", "math.erf(1)"],
    "math.erfc": ["math.erfc(0)", "math.erfc(1)"],
    "math.gamma": ["math.gamma(5)", "math.gamma(1)"],
    "math.lgamma": ["math.lgamma(5)", "math.lgamma(1)"],
}


# `eval`/`exec`/`exit`/`quit` исполняют Typhon и не имеют питоновского эквивалента,
# поэтому сверяются с ожидаемым значением напрямую, а не через оракул.
САМОПРОВЕРКА = {
    # `print` у нас не печатает в консоль процесса, а отдаёт вывод вызывающему: потоком по
    # ходу работы и списком в результате прогона. Питоновский `print` пишет в stdout и
    # оракулом служить не может — сверяем обещанное поведение: возвращает «ничего», а
    # напечатанное доступно снаружи (это проверяется в `test_functions.py`).
    "builtin.print": [("print('x')", None), ("print(1, 2)", None), ("print()", None),
                      ("x = print('a')\nx", None)],
    # Рефлексия. ⚠ ПЕРЕПИСАНО: типы стали ЗНАЧЕНИЯМИ, `type()` возвращает тип, а не строку,
    # и `isinstance` принимает тип. Строковая форма убрана из языка совсем.
    #
    # Сравнение делается ВНУТРИ языка (`type(x) == int`), а не сверкой возвращённого
    # значения: наружу тип уезжает строкой с префиксом `"typhon_int"`, и сверять с ней
    # значило бы проверять формат перевозки вместо поведения типа.
    #
    # Оракулом по-прежнему служит ожидаемое значение: в Python `type(1) == int` тоже True,
    # но у нас типы свои, и прямая сверка с питоновским `int` невозможна.
    "builtin.type": [("type(1) == int", True), ("type('a') == str", True),
                     ("type([1]) == list", True), ("type(b'x') == bytes", True),
                     ("type({1, 2}) == set", True), ("type((1,)) == tuple", True),
                     ("type({1: 2}) == dict", True), ("type(None) == none", True),
                     ("type(True) == bool", True), ("type(1.5) == float", True),
                     ("type(Decimal('1')) == decimal", True),
                     ("type(1) == str", False),
                     ("str(type(1))", "<class 'int'>")],
    "builtin.isinstance": [("isinstance(1, int)", True), ("isinstance('a', int)", False),
                           ("isinstance(b'x', bytes)", True),
                           ("isinstance({1, 2}, set)", True),
                           ("isinstance(True, bool)", True),
                           ("isinstance(1, (str, int))", True),
                           ("isinstance(1, (str, list))", False)],
    # Хэш у нас свой; сверяются не значения, а обещанные свойства.
    "builtin.hash": [("hash(5) == hash(5)", True), ("hash('a') == hash('a')", True),
                     ("hash((1, 2)) == hash((1, 2))", True), ("hash(1) == hash(True)", True),
                     ("hash(5) >= 0", True), ("hash('abc') >= 0", True)],
    # `id()` виртуализован: порядковый номер вместо адреса, поэтому разные объекты ВСЕГДА
    # различаются — в отличие от Python, где временные объекты могут переиспользовать адрес.
    "builtin.id": [("x = [1]\nid(x) == id(x)", True), ("id([1]) != id([2])", True),
                   ("x = [1]\ny = x\nid(x) == id(y)", True)],
    "builtin.eval": [("eval('1 + 2')", 3), ("x = 5\neval('x * 2')", 10),
                     ("eval('[1, 2][0]')", 1)],
    "builtin.exec": [("exec('y = 7')\ny", 7), ("exec('a = 1\\nb = a + 1')\nb", 2)],
    "builtin.exit": [("exit()", None)],
    "builtin.quit": [("quit()", None)],
}


ПАРЫ = [
    ("builtin.int", "base", "int('101')", "int('101', 2)"),
    ("builtin.round", "ndigits", "round(1.567)", "round(1.567, 2)"),
    ("builtin.pow", "mod", "pow(2, 3)", "pow(2, 3, 5)"),
    ("builtin.sum", "start", "sum([1, 2])", "sum([1, 2], 10)"),
    ("builtin.sorted", "reverse", "sorted([3, 1, 2])", "sorted([3, 1, 2], reverse=True)"),
    ("builtin.range", "step", "list(range(1, 10))", "list(range(1, 10, 3))"),
    ("builtin.range", "start", "list(range(3))", "list(range(1, 3))"),
    ("builtin.enumerate", "start", "list(enumerate(['a']))", "list(enumerate(['a'], 5))"),
    # Кодировка обязана менять результат — на ASCII-строке она его не меняет, и пара была бы
    # пустой: `bytes('a','utf-8')` и `bytes([97])` дают одно и то же.
    ("builtin.bytes", "encoding", "bytes('é', 'utf-8')", "bytes('é', 'latin-1')"),
    ("static.dict", "value", "dict.fromkeys([1])", "dict.fromkeys([1], 'z')"),
    ("math.log", "base", "math.log(8)", "math.log(8, 2)"),
    ("math.isclose", "rel_tol", "math.isclose(1.0, 1.1)", "math.isclose(1.0, 1.1, rel_tol=0.2)"),
    ("math.perm", "k", "math.perm(5)", "math.perm(5, 2)"),
    ("math.prod", "start", "math.prod([2, 3])", "math.prod([2, 3], start=10)"),
]
