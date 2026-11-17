# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""_cases_text.py — случаи прямой работы для методов str и bytes.

Формат. `СЛУЧАИ[единица]` — список исходников на Typhon; каждый исполняется и в Typhon, и в
настоящем Python, результаты обязаны совпасть. Ожидаемые значения руками НЕ пишутся: их
даёт оракул.

`ПАРЫ` — проверка, что необязательный параметр ДЕЙСТВУЕТ: два исходника, без параметра и с
ним, подобранные так, что результаты обязаны РАЗЛИЧАТЬСЯ. Ровно эта пара ловит пропажу
`maxsplit`, из-за которой и затеяна фаза.
"""

СЛУЧАИ = {
    # ── str: регистр и вид ──
    "str.capitalize": ["'hello world'.capitalize()", "''.capitalize()", "'ПРИВЕТ'.capitalize()"],
    "str.casefold": ["'Straße'.casefold()", "'ABC'.casefold()", "'ПрИвЕт'.casefold()"],
    "str.lower": ["'ABC'.lower()", "'АБВ'.lower()", "'aBc123'.lower()"],
    "str.upper": ["'abc'.upper()", "'абв'.upper()", "'aBc123'.upper()"],
    "str.swapcase": ["'aBc'.swapcase()", "'АбВ'.swapcase()", "'123'.swapcase()"],
    "str.title": ["'hello world'.title()", "'aBC dEF'.title()", "'привет мир'.title()"],

    # ── str: выравнивание и заполнение ──
    "str.center": ["'ab'.center(6)", "'ab'.center(6, '-')", "'ab'.center(1)"],
    "str.ljust": ["'ab'.ljust(5)", "'ab'.ljust(5, '.')", "'abcdef'.ljust(3)"],
    "str.rjust": ["'ab'.rjust(5)", "'ab'.rjust(5, '0')", "'abcdef'.rjust(3)"],
    "str.zfill": ["'42'.zfill(5)", "'-42'.zfill(5)", "'abc'.zfill(2)"],
    "str.expandtabs": ["'a\\tb'.expandtabs()", "'a\\tb'.expandtabs(4)", "'a\\tb'.expandtabs(1)"],

    # ── str: поиск ──
    "str.find": ["'abcabc'.find('b')", "'abcabc'.find('z')", "'abc'.find('')",
                 "'abcabc'.find('b', 2)", "'abcabc'.find('b', 2, 4)"],
    "str.rfind": ["'abcabc'.rfind('b')", "'abcabc'.rfind('z')", "'abc'.rfind('c')"],
    "str.index": ["'abcabc'.index('b')", "'abcabc'.index('b', 2)", "'abc'.index('c')"],
    "str.rindex": ["'abcabc'.rindex('b')", "'abcabc'.rindex('a')", "'abc'.rindex('a')"],
    "str.count": ["'abcabc'.count('b')", "'aaa'.count('aa')", "'abc'.count('z')",
                  "'abcabc'.count('b', 2)", "'abcabc'.count('b', 0, 3)"],
    "str.startswith": ["'abc'.startswith('ab')", "'abc'.startswith('b')",
                       "'abc'.startswith(('x', 'ab'))", "'abc'.startswith(('x', 'zz'))"],
    "str.endswith": ["'abc'.endswith('bc')", "'abc'.endswith('b')",
                     "'abc'.endswith(('x', 'bc'))"],

    # ── str: разбиение и склейка ──
    "str.split": ["'a,b,c'.split(',')", "'a b  c'.split()", "'a,b,c'.split(',', 1)",
                  "'a,b,c'.split(',', 0)", "'abc'.split(',')"],
    "str.rsplit": ["'a,b,c'.rsplit(',')", "'a b  c'.rsplit()", "'a,b,c'.rsplit(',', 1)",
                   "'a,b,c'.rsplit(',', 0)"],
    "str.splitlines": ["'a\\nb\\nc'.splitlines()", "'a\\nb'.splitlines(True)",
                       "'a\\r\\nb'.splitlines()", "''.splitlines()"],
    "str.partition": ["'a=b=c'.partition('=')", "'abc'.partition('=')", "'=abc'.partition('=')"],
    "str.rpartition": ["'a=b=c'.rpartition('=')", "'abc'.rpartition('=')",
                       "'abc='.rpartition('=')"],
    "str.join": ["','.join(['a', 'b', 'c'])", "''.join(['a', 'b'])", "'-'.join([])",
                 "', '.join(('x', 'y'))", "','.join('abc')"],

    # ── str: замена и обрезка ──
    "str.replace": ["'aaa'.replace('a', 'b')", "'aaa'.replace('a', 'b', 2)",
                    "'abc'.replace('z', 'y')", "'aaa'.replace('a', 'b', 0)"],
    "str.strip": ["'  ab  '.strip()", "'xxabxx'.strip('x')", "'ab'.strip('z')",
                  "'  ab  '.strip(None)"],
    "str.lstrip": ["'  ab  '.lstrip()", "'xxabxx'.lstrip('x')", "'ab'.lstrip('z')"],
    "str.rstrip": ["'  ab  '.rstrip()", "'xxabxx'.rstrip('x')", "'ab'.rstrip('z')"],
    "str.removeprefix": ["'abcdef'.removeprefix('abc')", "'abcdef'.removeprefix('zz')"],
    "str.removesuffix": ["'abcdef'.removesuffix('def')", "'abcdef'.removesuffix('zz')"],

    # ── str: предикаты ──
    "str.isalnum": ["'abc123'.isalnum()", "'ab c'.isalnum()", "''.isalnum()"],
    "str.isalpha": ["'abc'.isalpha()", "'abc1'.isalpha()", "'абв'.isalpha()"],
    "str.isascii": ["'abc'.isascii()", "'абв'.isascii()", "''.isascii()"],
    "str.isdecimal": ["'123'.isdecimal()", "'1.5'.isdecimal()", "'½'.isdecimal()"],
    "str.isdigit": ["'123'.isdigit()", "'12a'.isdigit()", "'²'.isdigit()"],
    "str.isnumeric": ["'123'.isnumeric()", "'½'.isnumeric()", "'abc'.isnumeric()"],
    "str.isidentifier": ["'abc'.isidentifier()", "'1abc'.isidentifier()", "'a b'.isidentifier()"],
    "str.islower": ["'abc'.islower()", "'Abc'.islower()", "'123'.islower()"],
    "str.isupper": ["'ABC'.isupper()", "'Abc'.isupper()", "'123'.isupper()"],
    "str.isprintable": ["'abc'.isprintable()", "'a\\nb'.isprintable()", "''.isprintable()"],
    "str.isspace": ["'   '.isspace()", "'a '.isspace()", "''.isspace()"],
    "str.istitle": ["'Hello World'.istitle()", "'hello'.istitle()", "'HELLO'.istitle()"],

    # ── str: прочее ──
    "str.encode": ["'abc'.encode()", "'абв'.encode('utf-8')", "'abc'.encode('ascii')"],
    "str.format": ["'{}-{}'.format(1, 2)", "'{0}{0}'.format('x')",
                   "'{a}'.format(a=5)", "'{:>5}'.format('ab')"],
    "str.format_map": ["'{a}-{b}'.format_map({'a': 1, 'b': 2})", "'{x}'.format_map({'x': 'y'})"],
    "str.translate": ["'abc'.translate(str.maketrans('a', 'z'))",
                      "'abc'.translate(str.maketrans('ab', 'zy'))"],

    # ── bytes: те же семейства ──
    "bytes.capitalize": ["b'hello world'.capitalize()", "b''.capitalize()"],
    "bytes.lower": ["b'ABC'.lower()", "b'aBc123'.lower()"],
    "bytes.upper": ["b'abc'.upper()", "b'aBc123'.upper()"],
    "bytes.swapcase": ["b'aBc'.swapcase()", "b'123'.swapcase()"],
    "bytes.title": ["b'hello world'.title()", "b'aBC dEF'.title()"],
    "bytes.center": ["b'ab'.center(6)", "b'ab'.center(6, b'-')", "b'ab'.center(1)"],
    "bytes.ljust": ["b'ab'.ljust(5)", "b'ab'.ljust(5, b'.')", "b'abcdef'.ljust(3)"],
    "bytes.rjust": ["b'ab'.rjust(5)", "b'ab'.rjust(5, b'0')", "b'abcdef'.rjust(3)"],
    "bytes.zfill": ["b'42'.zfill(5)", "b'-42'.zfill(5)", "b'abc'.zfill(2)"],
    "bytes.expandtabs": ["b'a\\tb'.expandtabs()", "b'a\\tb'.expandtabs(4)"],
    "bytes.find": ["b'abcabc'.find(b'b')", "b'abcabc'.find(b'z')",
                   "b'abcabc'.find(b'b', 2)", "b'abcabc'.find(b'b', 2, 4)"],
    "bytes.rfind": ["b'abcabc'.rfind(b'b')", "b'abcabc'.rfind(b'z')"],
    "bytes.index": ["b'abcabc'.index(b'b')", "b'abc'.index(b'c')"],
    "bytes.rindex": ["b'abcabc'.rindex(b'b')", "b'abc'.rindex(b'a')"],
    "bytes.count": ["b'abcabc'.count(b'b')", "b'aaa'.count(b'aa')", "b'abc'.count(b'z')",
                    "b'abcabc'.count(b'b', 2)"],
    "bytes.startswith": ["b'abc'.startswith(b'ab')", "b'abc'.startswith(b'b')",
                         "b'abc'.startswith((b'x', b'ab'))"],
    "bytes.endswith": ["b'abc'.endswith(b'bc')", "b'abc'.endswith(b'b')",
                       "b'abc'.endswith((b'x', b'bc'))"],
    "bytes.split": ["b'a,b,c'.split(b',')", "b'a b  c'.split()", "b'a,b,c'.split(b',', 1)"],
    "bytes.rsplit": ["b'a,b,c'.rsplit(b',')", "b'a,b,c'.rsplit(b',', 1)"],
    "bytes.splitlines": ["b'a\\nb\\nc'.splitlines()", "b'a\\nb'.splitlines(True)"],
    "bytes.partition": ["b'a=b=c'.partition(b'=')", "b'abc'.partition(b'=')"],
    "bytes.rpartition": ["b'a=b=c'.rpartition(b'=')", "b'abc'.rpartition(b'=')"],
    "bytes.join": ["b','.join([b'a', b'b'])", "b''.join([b'a', b'b'])", "b'-'.join([])",
                   "b','.join((b'a', b'b'))"],
    "bytes.replace": ["b'aaa'.replace(b'a', b'b')", "b'aaa'.replace(b'a', b'b', 2)"],
    "bytes.strip": ["b'  ab  '.strip()", "b'xxabxx'.strip(b'x')", "b'  ab  '.strip(None)"],
    "bytes.lstrip": ["b'  ab  '.lstrip()", "b'xxabxx'.lstrip(b'x')"],
    "bytes.rstrip": ["b'  ab  '.rstrip()", "b'xxabxx'.rstrip(b'x')"],
    "bytes.removeprefix": ["b'abcdef'.removeprefix(b'abc')", "b'abcdef'.removeprefix(b'zz')"],
    "bytes.removesuffix": ["b'abcdef'.removesuffix(b'def')", "b'abcdef'.removesuffix(b'zz')"],
    "bytes.isalnum": ["b'abc123'.isalnum()", "b'ab c'.isalnum()"],
    "bytes.isalpha": ["b'abc'.isalpha()", "b'abc1'.isalpha()"],
    "bytes.isascii": ["b'abc'.isascii()", "b''.isascii()"],
    "bytes.isdigit": ["b'123'.isdigit()", "b'12a'.isdigit()"],
    "bytes.islower": ["b'abc'.islower()", "b'Abc'.islower()"],
    "bytes.isupper": ["b'ABC'.isupper()", "b'Abc'.isupper()"],
    "bytes.isspace": ["b'   '.isspace()", "b'a '.isspace()"],
    "bytes.istitle": ["b'Hello World'.istitle()", "b'hello'.istitle()"],
    "bytes.decode": ["b'abc'.decode()", "b'abc'.decode('utf-8')", "b'abc'.decode('ascii')"],
    "bytes.hex": ["b'abc'.hex()", "b'abc'.hex('-')", "b''.hex()", "b'abcd'.hex('_')"],
    "bytes.translate": ["b'abc'.translate(bytes.maketrans(b'a', b'z'))",
                        "b'abc'.translate(bytes.maketrans(b'ab', b'zy'))"],
}


# Каждая тройка: (единица, параметр, исходник БЕЗ параметра, исходник С параметром).
# Оба обязаны отработать, и результаты обязаны РАЗЛИЧАТЬСЯ — иначе параметр не действует.
ПАРЫ = [
    ("str.split", "maxsplit", "'a,b,c'.split(',')", "'a,b,c'.split(',', 1)"),
    ("str.rsplit", "maxsplit", "'a,b,c'.rsplit(',')", "'a,b,c'.rsplit(',', 1)"),
    ("str.replace", "count", "'aaa'.replace('a', 'b')", "'aaa'.replace('a', 'b', 2)"),
    ("str.splitlines", "keepends", "'a\\nb'.splitlines()", "'a\\nb'.splitlines(True)"),
    ("str.center", "fillchar", "'ab'.center(6)", "'ab'.center(6, '-')"),
    ("str.ljust", "fillchar", "'ab'.ljust(5)", "'ab'.ljust(5, '.')"),
    ("str.rjust", "fillchar", "'ab'.rjust(5)", "'ab'.rjust(5, '0')"),
    ("str.expandtabs", "tabsize", "'a\\tb'.expandtabs()", "'a\\tb'.expandtabs(4)"),
    ("str.strip", "chars", "'xxabxx'.strip()", "'xxabxx'.strip('x')"),
    ("str.lstrip", "chars", "'xxabxx'.lstrip()", "'xxabxx'.lstrip('x')"),
    ("str.rstrip", "chars", "'xxabxx'.rstrip()", "'xxabxx'.rstrip('x')"),
    ("str.index", "start", "'abcabc'.index('b')", "'abcabc'.index('b', 2)"),
    ("str.encode", "encoding", "'abc'.encode()", "'abc'.encode('utf-16')"),

    ("bytes.split", "maxsplit", "b'a,b,c'.split(b',')", "b'a,b,c'.split(b',', 1)"),
    ("bytes.rsplit", "maxsplit", "b'a,b,c'.rsplit(b',')", "b'a,b,c'.rsplit(b',', 1)"),
    ("bytes.replace", "count", "b'aaa'.replace(b'a', b'b')", "b'aaa'.replace(b'a', b'b', 2)"),
    ("bytes.splitlines", "keepends", "b'a\\nb'.splitlines()", "b'a\\nb'.splitlines(True)"),
    ("bytes.center", "fillchar", "b'ab'.center(6)", "b'ab'.center(6, b'-')"),
    ("bytes.ljust", "fillchar", "b'ab'.ljust(5)", "b'ab'.ljust(5, b'.')"),
    ("bytes.rjust", "fillchar", "b'ab'.rjust(5)", "b'ab'.rjust(5, b'0')"),
    ("bytes.expandtabs", "tabsize", "b'a\\tb'.expandtabs()", "b'a\\tb'.expandtabs(4)"),
    ("bytes.strip", "chars", "b'xxabxx'.strip()", "b'xxabxx'.strip(b'x')"),
    ("bytes.lstrip", "chars", "b'xxabxx'.lstrip()", "b'xxabxx'.lstrip(b'x')"),
    ("bytes.rstrip", "chars", "b'xxabxx'.rstrip()", "b'xxabxx'.rstrip(b'x')"),
    ("bytes.hex", "sep", "b'abc'.hex()", "b'abc'.hex('-')"),
    ("str.startswith", "кортеж вариантов", "'abc'.startswith('zz')",
     "'abc'.startswith(('zz', 'ab'))"),
    ("str.find", "start", "'abcabc'.find('b')", "'abcabc'.find('b', 2)"),
    ("str.find", "end", "'abcabc'.find('b', 2)", "'abcabc'.find('b', 2, 3)"),
    ("str.count", "start", "'abcabc'.count('b')", "'abcabc'.count('b', 2)"),
    ("str.startswith", "start", "'abc'.startswith('b')", "'abc'.startswith('b', 1)"),
    ("str.endswith", "end", "'abc'.endswith('b')", "'abc'.endswith('b', 0, 2)"),
    ("str.strip", "None вместо отсутствия", "'xxabxx'.strip('x')", "'xxabxx'.strip(None)"),
    ("str.join", "строка как источник", "','.join(['abc'])", "','.join('abc')"),
    ("bytes.find", "start", "b'abcabc'.find(b'b')", "b'abcabc'.find(b'b', 2)"),
    ("bytes.count", "start", "b'abcabc'.count(b'b')", "b'abcabc'.count(b'b', 2)"),
    ("bytes.startswith", "start", "b'abc'.startswith(b'b')", "b'abc'.startswith(b'b', 1)"),
    ("str.endswith", "кортеж вариантов", "'abc'.endswith('zz')",
     "'abc'.endswith(('zz', 'bc'))"),
    # Пара подобрана так, чтобы ОБА вызова были законны: `b'abc'.decode('utf-16')` падает и
    # в самом Python (нечётное число байт), то есть годился бы в фазу 3, а не сюда.
    ("bytes.decode", "encoding", "b'a\\x00'.decode()", "b'a\\x00'.decode('utf-16-le')"),
]
