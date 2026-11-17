# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Угловая форма именованных групп (?<имя>...) — стиль PCRE/Perl/.NET, синоним к Python-форме (?P<имя>...).
Эталон regex её поддерживает (выверено), поэтому добавлена для паритета. Стыкуется с уже имеющимися
(?P=имя)/(?&имя)/(?P>имя). Формы, которые сам regex НЕ принимает (.NET-кавычки (?'имя'...), .NET-балансинг
(?<-имя>...), бэкреф \\k<имя>), мы тоже отвергаем — это и есть соответствие эталону. Здесь проверяется
отказ на пустом и незакрытом угловом имени.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.errors import TyphonError, ErrorKind

from tests.correctness._rehelp import compile_ours as _c, span, groups


class TestNamedGroupParityRefusals(unittest.TestCase):
    """Формы, которых нет в самом regex — мы их тоже отвергаем (это и есть паритет с эталоном)."""

    def _syntax(self, pat):
        with self.assertRaises(TyphonError) as cm:
            _c(pat)
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)
        # и regex тоже не принимает (оракул подтверждает наш отказ)
        with self.assertRaises(Exception):
            pyre.compile(pat)

    def test_empty_angle_name_refused(self):
        with self.assertRaises(TyphonError):
            _c(r"(?<>x)")

    def test_unclosed_angle_name_refused(self):
        with self.assertRaises(TyphonError):
            _c(r"(?<n x)")


if __name__ == "__main__":
    unittest.main()
