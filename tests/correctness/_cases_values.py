# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""_cases_values.py — случаи прямой работы для list, tuple, dict, set, int, float, Decimal.

Формат — как в `_cases_text.py`: ожидаемые значения даёт настоящий Python, руками не пишутся.

Изменяющие методы (`append`, `sort`, `update` и прочие) возвращают `None`, поэтому случай
записан в две строки: сначала действие, потом сам контейнер — иначе сверялся бы `None`
с `None` и проверка была бы пустой.
"""

СЛУЧАИ = {
    # ── list ──
    "list.append": ["x = [1, 2]\nx.append(3)\nx", "x = []\nx.append('a')\nx"],
    "list.clear": ["x = [1, 2]\nx.clear()\nx"],
    "list.copy": ["x = [1, [2]]\ny = x.copy()\ny", "x = [1]\ny = x.copy()\ny.append(2)\nx"],
    "list.count": ["[1, 2, 1].count(1)", "[1, 2].count(9)", "[].count(1)"],
    "list.extend": ["x = [1]\nx.extend([2, 3])\nx", "x = [1]\nx.extend(())\nx",
                    "x = [1]\nx.extend('ab')\nx", "x = [1]\nx.extend(range(3))\nx"],
    "list.index": ["[1, 2, 3].index(2)", "[1, 2, 1].index(1)", "[1, 2, 1].index(1, 1)",
                   "[1, 2, 3, 1].index(1, 1, 4)", "[1, 2, 1].index(1, -2)"],
    "list.insert": ["x = [1, 3]\nx.insert(1, 2)\nx", "x = [1]\nx.insert(0, 0)\nx",
                    "x = [1]\nx.insert(99, 9)\nx"],
    "list.pop": ["x = [1, 2, 3]\ny = x.pop()\n[y, x]", "x = [1, 2, 3]\ny = x.pop(0)\n[y, x]"],
    "list.remove": ["x = [1, 2, 1]\nx.remove(1)\nx"],
    "list.reverse": ["x = [1, 2, 3]\nx.reverse()\nx", "x = []\nx.reverse()\nx"],
    "list.sort": ["x = [3, 1, 2]\nx.sort()\nx", "x = ['bb', 'a']\nx.sort()\nx",
                  "x = [2.5, 1.5]\nx.sort()\nx"],

    # ── tuple ──
    "tuple.count": ["(1, 2, 1).count(1)", "(1, 2).count(9)"],
    "tuple.index": ["(1, 2, 3).index(2)", "(1, 2, 1).index(1)", "(1, 2, 1).index(1, 1)",
                    "(1, 2, 3, 1).index(1, 1, 4)"],

    # ── dict ──
    "dict.clear": ["d = {1: 2}\nd.clear()\nd"],
    "dict.copy": ["d = {1: 2}\ne = d.copy()\ne", "d = {1: 2}\ne = d.copy()\ne[3] = 4\nd"],
    "dict.get": ["{1: 'a'}.get(1)", "{1: 'a'}.get(9)", "{1: 'a'}.get(9, 'по умолчанию')"],
    "dict.items": ["list({1: 'a', 2: 'b'}.items())", "list({}.items())"],
    "dict.keys": ["list({1: 'a', 2: 'b'}.keys())", "list({}.keys())"],
    "dict.values": ["list({1: 'a', 2: 'b'}.values())", "list({}.values())"],
    "dict.pop": ["d = {1: 'a'}\nv = d.pop(1)\n[v, d]", "{1: 'a'}.pop(9, 'нет')"],
    "dict.popitem": ["d = {1: 'a', 2: 'b'}\nv = d.popitem()\n[v, d]"],
    "dict.setdefault": ["d = {1: 'a'}\nv = d.setdefault(1, 'z')\n[v, d]",
                        "d = {}\nv = d.setdefault(1, 'z')\n[v, d]",
                        "d = {}\nv = d.setdefault(1)\n[v, d]"],
    "dict.update": ["d = {1: 'a'}\nd.update({2: 'b'})\nd",
                    "d = {1: 'a'}\nd.update({1: 'z'})\nd", "d = {1: 'a'}\nd.update()\nd"],

    # ── set (сверяется по содержимому: порядок обхода у нас свой — Typhon.md, раздел «Язык», «Отличия от Python») ──
    "set.add": ["s = {1}\ns.add(2)\ns", "s = {1}\ns.add(1)\ns"],
    "set.clear": ["s = {1, 2}\ns.clear()\ns"],
    "set.copy": ["s = {1, 2}\nt = s.copy()\nt", "s = {1}\nt = s.copy()\nt.add(9)\ns"],
    "set.difference": ["{1, 2, 3}.difference({2})", "{1, 2}.difference({9})",
                       "{1, 2, 3}.difference({1}, {2})"],
    "set.difference_update": ["s = {1, 2, 3}\ns.difference_update({2})\ns"],
    "set.discard": ["s = {1, 2}\ns.discard(1)\ns", "s = {1}\ns.discard(9)\ns"],
    "set.intersection": ["{1, 2, 3}.intersection({2, 3, 4})", "{1}.intersection({9})",
                         "{1, 2, 3}.intersection({1, 2}, {2, 3})"],
    "set.intersection_update": ["s = {1, 2, 3}\ns.intersection_update({2, 3})\ns"],
    "set.isdisjoint": ["{1, 2}.isdisjoint({3})", "{1, 2}.isdisjoint({2})"],
    "set.issubset": ["{1}.issubset({1, 2})", "{1, 9}.issubset({1, 2})"],
    "set.issuperset": ["{1, 2}.issuperset({1})", "{1, 2}.issuperset({9})"],
    "set.pop": ["s = {1}\nv = s.pop()\n[v, s]"],
    "set.remove": ["s = {1, 2}\ns.remove(1)\ns"],
    "set.symmetric_difference": ["{1, 2}.symmetric_difference({2, 3})",
                                 "{1}.symmetric_difference({1})"],
    "set.symmetric_difference_update": ["s = {1, 2}\ns.symmetric_difference_update({2, 3})\ns"],
    "set.union": ["{1}.union({2})", "{1}.union({1})", "{1}.union({2}, {3})"],
    "set.update": ["s = {1}\ns.update({2})\ns", "s = {1}\ns.update([2, 3])\ns"],

    # ── int / float / Decimal ──
    "int.as_integer_ratio": ["(5).as_integer_ratio()", "(0).as_integer_ratio()",
                             "(-3).as_integer_ratio()"],
    "int.bit_length": ["(5).bit_length()", "(0).bit_length()", "(255).bit_length()"],
    "float.as_integer_ratio": ["(0.5).as_integer_ratio()", "(2.0).as_integer_ratio()"],
    "float.hex": ["(0.5).hex()", "(1.0).hex()", "(-0.25).hex()"],
    "float.is_integer": ["(2.0).is_integer()", "(2.5).is_integer()"],
    "decimal.is_finite": ["Decimal('1').is_finite()", "Decimal('Infinity').is_finite()"],
    "decimal.is_infinite": ["Decimal('Infinity').is_infinite()", "Decimal('1').is_infinite()"],
    "decimal.is_nan": ["Decimal('NaN').is_nan()", "Decimal('1').is_nan()"],
    "decimal.is_qnan": ["Decimal('NaN').is_qnan()", "Decimal('1').is_qnan()"],
    "decimal.is_snan": ["Decimal('sNaN').is_snan()", "Decimal('1').is_snan()"],
    "decimal.is_signed": ["Decimal('-1').is_signed()", "Decimal('1').is_signed()"],
    "decimal.is_zero": ["Decimal('0').is_zero()", "Decimal('1').is_zero()"],
}


ПАРЫ = [
    ("list.index", "start", "[1, 2, 1].index(1)", "[1, 2, 1].index(1, 1)"),
    ("list.pop", "index", "x = [1, 2, 3]\nx.pop()", "x = [1, 2, 3]\nx.pop(0)"),
    ("tuple.index", "start", "(1, 2, 1).index(1)", "(1, 2, 1).index(1, 1)"),
    ("list.extend", "строка как источник", "x = [1]\nx.extend(['ab'])\nx",
     "x = [1]\nx.extend('ab')\nx"),
    ("dict.get", "default", "{1: 'a'}.get(9)", "{1: 'a'}.get(9, 'по умолчанию')"),
    ("dict.pop", "default", "d = {1: 'a'}\nd.pop(1)", "{1: 'a'}.pop(9, 'нет')"),
    ("dict.setdefault", "default", "d = {}\nd.setdefault(1)", "d = {}\nd.setdefault(1, 'z')"),
    ("set.difference", "второй аргумент", "{1, 2, 3}.difference({1})",
     "{1, 2, 3}.difference({1}, {2})"),
    ("set.intersection", "второй аргумент", "{1, 2, 3}.intersection({1, 2})",
     "{1, 2, 3}.intersection({1, 2}, {2, 3})"),
    ("set.union", "второй аргумент", "{1}.union({2})", "{1}.union({2}, {3})"),
]


# Случаи, где Typhon ОСОЗНАННО расходится с Python. Каждый записан в `Typhon.md` (раздел
# «Язык», «Отличия от Python»), и каждый обязан ОТКАЗАТЬ — а не тихо сделать
# что-то другое.
#
# Удалить их из корпуса было бы проще, но неправильно: тогда никто не заметит, если
# ограничение однажды снимут (или, наоборот, если отказ превратится в тихий неверный ответ).
# Тест сторожит именно записанное поведение и ломается при ЛЮБОМ изменении — в том числе
# при появлении поддержки, — напоминая обновить `Typhon.md`.
ОТЛИЧИЯ = [
    ("list.sort", "x = [3, 1, 2]\nx.sort(reverse=True)\nx",
     "list.sort() без key и reverse; для обратного порядка есть sorted(x, reverse=True)"),
]
