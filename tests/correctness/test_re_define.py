# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Фича 3: блок определений (?(DEFINE)...). Объявляет подшаблоны (для вызова (?&имя)/(?N)), но САМ не
матчит — zero-width. Группы внутри нумеруются как обычно, но на месте блока не захватывают (в результате
None). Надстройка над готовой рекурсией: компилятор кладёт тело в реестр БЕЗ инлайн-эмита, подпрограммы
строит лениво. Здесь используется поддержанная форма имён (?P<имя>...).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


from tests.correctness._rehelp import compile_ours as _c, span, groups


# джейсон-валидатор на поддержанной форме имён (?P<...>)
JSON = (r"(?(DEFINE)"
        r"(?P<json>\s*(?:(?&object)|(?&array)|(?&string)|(?&number)|true|false|null)\s*)"
        r"(?P<object>\{\s*(?:(?&pair)(?:\s*,\s*(?&pair))*)?\s*\})"
        r"(?P<pair>(?&string)\s*:\s*(?&json))"
        r"(?P<array>\[\s*(?:(?&json)(?:\s*,\s*(?&json))*)?\s*\])"
        r'(?P<string>"[^"]*")'
        r"(?P<number>-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?)"
        r")\A(?&json)\Z")


class TestDefineZeroWidth(unittest.TestCase):
    def test_matches_empty_at_location(self):
        self.assertEqual(span(r"(?(DEFINE)(?P<a>x))yz", "yz"), (0, 2))

    def test_define_only_matches_empty(self):
        self.assertEqual(span(r"(?(DEFINE)(?P<a>x))", ""), (0, 0))
        self.assertEqual(span(r"(?(DEFINE)(?P<a>xyz))", "abc"), (0, 0))

    def test_define_consumes_nothing(self):
        # блок не ест: 'q' сразу после блока должно матчиться с позиции 0
        self.assertEqual(span(r"(?(DEFINE)(?P<a>zzz))q", "q"), (0, 1))


class TestDefineNumberingAndCaptures(unittest.TestCase):
    def test_define_group_count(self):
        # три группы внутри + одна снаружи = 4 группы всего
        self.assertEqual(len(groups(r"(?(DEFINE)(?P<a>x)(?P<b>y)(?P<c>z))(\w)", "q")), 4)


if __name__ == "__main__":
    unittest.main()
