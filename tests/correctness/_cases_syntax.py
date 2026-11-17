# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""_cases_syntax.py — случаи прямой работы для регулярок, операторов и конструкций языка.

Операторов и конструкций **нет ни в одном белом списке**, поэтому их инвентарь взят из
грамматики: раздел 4.3–4.8 `Typhon.md` плюс таблица токенов лексера. Ключ единицы здесь —
не имя функции, а имя конструкции («оператор.//», «конструкция.срез»).

Оператор проверяется НА КАЖДОМ применимом типе отдельно: `+` для чисел, строк, байтов,
списков и кортежей — это пять разных реализаций, а не одна.
"""

СЛУЧАИ = {
    # ── tre: модуль ──
    "tre.compile": ["tre.compile('a+').match('aaa').group()", "tre.compile('x').search('axb').start()"],
    "tre.escape": ["tre.escape('a.b')", "tre.escape('a+b')"],
    "tre.findall": ["tre.findall('a', 'abca')", "tre.findall('(a)(b)', 'ab')",
                    "tre.findall('z', 'abc')"],
    "tre.finditer": ["[m.group() for m in tre.finditer('a', 'aba')]",
                     "[m.start() for m in tre.finditer('a', 'aba')]"],
    "tre.fullmatch": ["tre.fullmatch('abc', 'abc').group()", "tre.fullmatch('ab', 'abc') is None"],
    "tre.match": ["tre.match('a', 'abc').group()", "tre.match('b', 'abc') is None"],
    "tre.search": ["tre.search('b', 'abc').group()", "tre.search('b', 'abc').start()",
                   "tre.search('z', 'abc') is None"],
    "tre.split": ["tre.split(',', 'a,b,c')", "tre.split(',', 'a,b,c', 1)", "tre.split('z', 'abc')"],
    "tre.sub": ["tre.sub('a', 'X', 'aba')", "tre.sub('a', 'X', 'aba', 1)",
                "tre.sub('z', 'X', 'abc')"],
    "tre.subn": ["tre.subn('a', 'X', 'aba')", "tre.subn('a', 'X', 'aba', 1)"],

    # ── tre: Pattern ──
    "Pattern.findall": ["tre.compile('a').findall('aba')"],
    "Pattern.finditer": ["[m.group() for m in tre.compile('a').finditer('aba')]"],
    "Pattern.fullmatch": ["tre.compile('abc').fullmatch('abc').group()"],
    "Pattern.match": ["tre.compile('a').match('abc').group()"],
    "Pattern.search": ["tre.compile('b').search('abc').group()"],
    "Pattern.split": ["tre.compile(',').split('a,b,c')", "tre.compile(',').split('a,b,c', 1)"],
    "Pattern.sub": ["tre.compile('a').sub('X', 'aba')", "tre.compile('a').sub('X', 'aba', 1)"],
    "Pattern.subn": ["tre.compile('a').subn('X', 'aba')"],

    # ── tre: Match ──
    "Match.group": ["tre.match('(a)(b)', 'ab').group()", "tre.match('(a)(b)', 'ab').group(1)",
                    "tre.match('(a)(b)', 'ab').group(1, 2)"],
    "Match.groups": ["tre.match('(a)(b)', 'ab').groups()", "tre.match('a', 'a').groups()"],
    "Match.groupdict": ["tre.match('(?P<x>a)', 'a').groupdict()"],
    "Match.start": ["tre.search('b', 'ab').start()", "tre.match('(a)(b)', 'ab').start(2)"],
    "Match.end": ["tre.search('b', 'ab').end()", "tre.match('(a)(b)', 'ab').end(1)"],
    "Match.span": ["tre.search('b', 'ab').span()", "tre.match('(a)(b)', 'ab').span(2)"],
    "Match.expand": ["tre.match('(a)', 'a').expand('[\\\\1]')"],
    "Match.string": ["tre.search('b', 'abc').string"],
    "Match.pos": ["tre.search('b', 'abc').pos"],
    "Match.endpos": ["tre.search('b', 'abc').endpos"],
    "Match.lastindex": ["tre.match('(a)(b)', 'ab').lastindex"],
    "Match.lastgroup": ["tre.match('(?P<x>a)', 'a').lastgroup"],

    # ── операторы: арифметика по типам ──
    "оператор.+ числа": ["2 + 3", "2.5 + 1", "2 + True", "-1 + 1"],
    "оператор.+ строки": ["'ab' + 'cd'", "'' + 'x'"],
    "оператор.+ байты": ["b'ab' + b'cd'", "b'' + b'x'"],
    "оператор.+ списки": ["[1] + [2, 3]", "[] + [1]"],
    "оператор.+ кортежи": ["(1,) + (2, 3)", "() + (1,)"],
    "оператор.+ Decimal": ["str(Decimal('1.5') + Decimal('2.5'))", "str(Decimal('1') + 2)"],
    "оператор.-": ["5 - 2", "2.5 - 1", "2 - 5", "str(Decimal('3') - Decimal('1'))"],
    "оператор.* числа": ["3 * 4", "2.5 * 2", "str(Decimal('2') * Decimal('3'))"],
    "оператор.* повторение": ["'ab' * 3", "[1] * 3", "(1,) * 3", "b'ab' * 2", "'ab' * 0"],
    "оператор./": ["7 / 2", "6 / 3", "str(Decimal('1') / Decimal('4'))"],
    "оператор.//": ["7 // 2", "-7 // 2", "7.5 // 2"],
    "оператор.%": ["7 % 3", "-7 % 3", "7.5 % 2", "'%s=%d' % ('a', 3)", "'%5.2f|' % 3.14159",
                  "'%-4s|%04d|%x|%r' % ('ab', 7, 255, 'q')"],
    "оператор.**": ["2 ** 10", "2 ** 0", "2.0 ** 3", "2 ** -1"],
    "оператор.унарный -": ["-5", "-(-5)", "-2.5"],
    "оператор.унарный +": ["+5", "+(-5)"],

    # ── операторы: побитовые ──
    "оператор.&": ["12 & 10", "0 & 5"],
    "оператор.|": ["12 | 10", "0 | 5"],
    "оператор.^": ["12 ^ 10", "5 ^ 5"],
    "оператор.~": ["~5", "~0"],
    "оператор.<<": ["1 << 4", "3 << 1"],
    "оператор.>>": ["16 >> 2", "3 >> 1"],
    "оператор.алгебра множеств": ["{1, 2} | {2, 3}", "{1, 2} & {2, 3}", "{1, 2} - {2}",
                                  "{1, 2} ^ {2, 3}"],

    # ── операторы: сравнение ──
    "оператор.==": ["1 == 1", "1 == 2", "'a' == 'a'", "[1] == [1]", "{1: 2} == {1: 2}",
                    "{1, 2} == {2, 1}", "(1,) == (1,)", "b'a' == b'a'", "None == None"],
    "оператор.!=": ["1 != 2", "1 != 1", "'a' != 'b'", "[1] != [2]"],
    "оператор.<": ["1 < 2", "2 < 1", "'a' < 'b'", "[1] < [2]", "(1,) < (2,)", "b'a' < b'b'"],
    "оператор.<=": ["1 <= 1", "2 <= 1", "'a' <= 'a'"],
    "оператор.>": ["2 > 1", "1 > 2", "'b' > 'a'"],
    "оператор.>=": ["1 >= 1", "1 >= 2", "'b' >= 'a'"],
    "оператор.цепочка": ["1 < 2 < 3", "1 < 3 < 2", "1 == 1 == 1", "3 > 2 > 1"],
    "оператор.подмножество": ["{1} < {1, 2}", "{1, 2} <= {1, 2}", "{1, 2} > {1}",
                              "{1} >= {1}"],

    # ── операторы: логические и членство ──
    "оператор.and": ["True and False", "1 and 2", "0 and 2", "'' and 'x'"],
    "оператор.or": ["True or False", "0 or 2", "1 or 2", "'' or 'x'"],
    "оператор.not": ["not True", "not 0", "not []", "not 'a'"],
    "оператор.in": ["1 in [1, 2]", "3 in [1, 2]", "'a' in 'abc'", "'k' in {'k': 1}",
                    "1 in {1, 2}", "1 in (1,)", "97 in b'ab'"],
    "оператор.not in": ["3 not in [1, 2]", "1 not in [1, 2]", "'z' not in 'abc'"],

    # ── конструкции: индексация и срезы ──
    "конструкция.индекс": ["[1, 2, 3][0]", "[1, 2, 3][-1]", "'abc'[1]", "(1, 2)[0]",
                           "{'k': 'v'}['k']", "b'abc'[0]"],
    "конструкция.срез": ["[1, 2, 3, 4][1:3]", "[1, 2, 3, 4][::2]", "[1, 2, 3, 4][::-1]",
                         "[1, 2, 3, 4][1:]", "[1, 2, 3, 4][:2]", "[1, 2, 3, 4][::-2]",
                         "'abcdef'[1:4]", "'abcdef'[::-1]", "(1, 2, 3)[1:]", "b'abcdef'[2:4]"],
    "конструкция.присваивание по индексу": ["x = [1, 2]\nx[0] = 9\nx",
                                            "d = {}\nd['k'] = 1\nd",
                                            "x = [1, 2]\nx[-1] = 9\nx"],

    # ── конструкции: присваивание и распаковка ──
    "конструкция.присваивание": ["x = 5\nx", "x = y = 3\n[x, y]"],
    "конструкция.составное": ["x = 1\nx += 2\nx", "x = 5\nx -= 2\nx", "x = 2\nx *= 3\nx",
                              "x = 7\nx //= 2\nx", "x = 7\nx %= 3\nx", "x = 2\nx **= 3\nx",
                              "x = 7\nx /= 2\nx", "s = 'a'\ns += 'b'\ns", "L = [1]\nL += [2]\nL"],
    "конструкция.распаковка": ["a, b = [1, 2]\n[a, b]", "a, b = (1, 2)\n[a, b]",
                               "(a, b), c = [1, 2], 3\n[a, b, c]"],

    # ── конструкции: управление ──
    "конструкция.if": ["x = 1\nif x:\n    r = 'да'\nelse:\n    r = 'нет'\nr",
                       "x = 0\nif x:\n    r = 'да'\nelif x == 0:\n    r = 'ноль'\nelse:\n    r = 'нет'\nr"],
    "конструкция.while": ["i = 0\nwhile i < 3:\n    i += 1\ni",
                          "i = 0\nwhile i < 5:\n    i += 1\n    if i == 2:\n        break\ni"],
    "конструкция.for": ["s = 0\nfor x in [1, 2, 3]:\n    s += x\ns",
                        "s = ''\nfor c in 'abc':\n    s += c\ns",
                        "s = 0\nfor k in {1: 'a', 2: 'b'}:\n    s += k\ns"],
    "конструкция.break": ["s = 0\nfor x in [1, 2, 3]:\n    if x == 2:\n        break\n    s += x\ns"],
    "конструкция.continue": ["s = 0\nfor x in [1, 2, 3]:\n    if x == 2:\n        continue\n    s += x\ns"],
    "конструкция.тернарник": ["1 if True else 2", "1 if False else 2",
                              "x = 5\n'много' if x > 3 else 'мало'"],
    "конструкция.pass": ["x = 1\nif x:\n    pass\nx"],

    # ── конструкции: литералы и включения ──
    "конструкция.литералы": ["[1, 2]", "(1, 2)", "{1: 2}", "{1, 2}", "[]", "{}",
                             "[[1], [2]]", "{'a': [1, {'b': 2}]}"],
    "конструкция.включение списка": ["[x * 2 for x in [1, 2, 3]]",
                                     "[x for x in [1, 2, 3, 4] if x % 2 == 0]",
                                     "[x + y for x in [1, 2] for y in [10, 20]]"],
    "конструкция.включение словаря": ["{x: x * 2 for x in [1, 2]}",
                                      "{x: x for x in [1, 2, 3] if x > 1}"],
    "конструкция.включение множества": ["{x % 3 for x in [1, 2, 3, 4]}",
                                        "{x for x in [1, 2, 3] if x > 1}"],

    # ── конструкции: форматирование ──
    "конструкция.f-строка": ["x = b'ab'\nf'{x}'", "x = 5\nf'{x}'", "x = 5\nf'{x + 1}'", "x = 'ab'\nf'{x:>5}'",
                             "x = 'ab'\nf'{x!r}'", "x = 1.5\nf'{x:.3f}'",
                             "w = 5\nx = 'ab'\nf'{x:>{w}}'"],
    "конструкция.format": ["'{}'.format(b'ab')", "'{}-{}'.format(1, 2)", "'{0}{0}'.format('x')",
                           "'{k}'.format(k=7)", "'{:>6}'.format('ab')", "'{:.2f}'.format(1.567)"],
}


ПАРЫ = [
    ("tre.split", "maxsplit", "tre.split(',', 'a,b,c')", "tre.split(',', 'a,b,c', 1)"),
    ("tre.sub", "count", "tre.sub('a', 'X', 'aba')", "tre.sub('a', 'X', 'aba', 1)"),
    ("tre.subn", "count", "tre.subn('a', 'X', 'aba')", "tre.subn('a', 'X', 'aba', 1)"),
    ("Pattern.split", "maxsplit", "tre.compile(',').split('a,b,c')",
     "tre.compile(',').split('a,b,c', 1)"),
    ("Pattern.sub", "count", "tre.compile('a').sub('X', 'aba')",
     "tre.compile('a').sub('X', 'aba', 1)"),
    ("Match.group", "номер группы", "tre.match('(a)(b)', 'ab').group()",
     "tre.match('(a)(b)', 'ab').group(2)"),
    ("Match.start", "номер группы", "tre.match('(a)(b)', 'ab').start()",
     "tre.match('(a)(b)', 'ab').start(2)"),
    ("Match.end", "номер группы", "tre.match('(a)(b)', 'ab').end()",
     "tre.match('(a)(b)', 'ab').end(1)"),
    ("Match.span", "номер группы", "tre.match('(a)(b)', 'ab').span()",
     "tre.match('(a)(b)', 'ab').span(2)"),
    ("конструкция.срез", "шаг", "[1, 2, 3, 4][0:4]", "[1, 2, 3, 4][0:4:2]"),
    ("конструкция.срез", "начало", "[1, 2, 3, 4][:3]", "[1, 2, 3, 4][1:3]"),
]


# См. пояснение к ОТЛИЧИЯ в `_cases_values.py`.
ОТЛИЧИЯ = [
    ("конструкция.присваивание срезу", "x = [1, 2, 3]\nx[1:3] = [8, 9]\nx",
     "присваивания срезу нет; читать срезом можно, писать нельзя"),
    ("оператор.% для bytes", "b'%d' % 5",
     "%-форматирование есть только у строк; bytes собирают из строки через encode"),
]
