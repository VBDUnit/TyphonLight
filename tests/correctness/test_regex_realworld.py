# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Паттерны практического вида — стенд для движка регулярных выражений.

Проверяется весь конвейер (парсер → компилятор → матчер-ВМ): и разбор паттернов, и само
сопоставление на придуманных образцах данных. Оракул матчинга — стандартный `re`: сверяется
accept/reject; для проверки простоты — ещё и с настоящей простотой числа.

Структура:
  PHASE_A — паттерны, которые движок разбирает, компилирует и матчит (совпадает с `re`);
  PENDING — паттерны с неподдержанными возможностями; ожидается чистый SYNTAX.
"""

import re
import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.regex import parse, compile, search

B = 10 ** 7


def _ipv6():
    """IPv6 в полной и сжатой форме и с IPv4 в хвосте — большая альтернатива, собранная из
    правила «групп всего восемь, `::` заменяет одну или больше»."""
    h = "[0-9A-Fa-f]{1,4}"
    v4_октет = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
    v4 = r"(?:%s\.){3}%s" % (v4_октет, v4_октет)

    def групп(n):
        return "" if n == 0 else "(?:%s:){%d}%s" % (h, n - 1, h)

    ветви = ["(?:%s:){7}%s" % (h, h), "(?:%s:){6}%s" % (h, v4), "::(?:ffff:)?" + v4]
    for слева in range(8):
        for справа in range(8 - слева):
            if слева + справа <= 7:
                ветви.append(групп(слева) + "::" + групп(справа))
    return "^(?:" + "|".join(ветви) + ")$"


# Разбираются, компилируются и матчатся (принятие совпадает с настоящим re):
PHASE_A = [
    # Проверка простоты в унарной записи: negative lookahead + обратная ссылка. Бэктрекинг
    # перебирает делители (полиномиально, не катастрофа).
    ("primality", r"^(?!(..+)\1+$)..+$"),
    # Дата ДД.ММ.ГГГГ с високосными годами: опережающая проверка одинаковости разделителей
    # (обратные ссылки \1, \2), альтернативы по длине месяца, классы, {n}.
    ("date_leap",
     r"^(?=\d{1,2}([./-])\d{1,2}\1\d{4}$)"
     r"(?:(?:0?[1-9]|1\d|2[0-8])[./-](?:0?[1-9]|1[0-2])"
     r"|(?:29|30)[./-](?:0?[13-9]|1[0-2])"
     r"|31[./-](?:0?[13578]|1[02]))[./-]\d{4}$"
     r"|^(?=\d{1,2}([./-])\d{1,2}\2\d{4}$)29[./-]0?2[./-]"
     r"(?:\d\d(?:0[48]|[2468][048]|[13579][26])|(?:[02468][048]|[13579][26])00)$"),
    # IPv6: объём альтернатив, классы, {m,n}, IPv4 в хвосте.
    ("ipv6", _ipv6()),
    # Условная группа (?(1)да|нет): группа 1 — открывающая кавычка, условие её проверяет.
    ("conditional", r'^(?:(")|)(?:[^"\\]|\\.)*(?(1)"|)$'),
    # Сбалансированные скобки: рекурсия (?1) + сверхжадные ++/*+.
    ("balanced_pcre", r"^(\((?:[^()]++|(?1))*+\))$"),
    # Палиндромы: рекурсия (?1) + обратная ссылка \2 (нужна отматываемая рекурсия).
    ("palindrome", r"^((.)(?1)\2|.?)$"),
    # Вложенные теги: рекурсия (?P>name) + сверхжадные + обратная ссылка по имени (?P=tag).
    ("html_pcre",
     r"(?P<elem><(?P<tag>[a-z][a-z0-9]*+)(?:\s[^>]*+)?>(?:[^<]++|(?P>elem))*+</(?P=tag)\s*>)"),
    # Арифметическое выражение: (?(DEFINE)) + угловые имена (?<name>) + взаимная рекурсия
    # (?&name). В re этого нет; здесь проверяется разбор и компиляция, рабочие грамматики —
    # в test_re_define.
    ("arith_define",
     r"(?(DEFINE)"
     r"(?<expr>(?&term)(?:\s*[-+]\s*(?&term))*)"
     r"(?<term>(?&atom)(?:\s*[*/]\s*(?&atom))*)"
     r"(?<atom>\d++(?:\.\d++)?|\(\s*(?&expr)\s*\)))"
     r"\A\s*(?&expr)\s*\z"),
]


# НЕ поддержано — ожидается SYNTAX. Каждая запись помечена недостающей возможностью.
PENDING = [
    # Балансирующие группы .NET: (?<open>)/(?<-open>)/(?(open)). Не поддержаны, как и в re.
    ("balanced_net", r"^(?:[^<>]|(?<o><)|(?<-o>>))*(?(o)(?!))$",
     "балансирующие группы .NET — не поддержаны"),
]


class TestRealWorldPhaseA(unittest.TestCase):
    """Эти паттерны парсер разбирает в AST без ошибок."""

    def test_parse_succeeds(self):
        for name, pat in PHASE_A:
            with self.subTest(pattern=name):
                node = parse(Serotonin(B), pat)
                self.assertIsNotNone(node)

    def test_primality_shape(self):
        # точечная проверка структуры проверки простоты: начинается с якоря, затем negative lookahead
        node = parse(Serotonin(B), PHASE_A[0][1])
        t = node.to_tuple()
        self.assertEqual(t[0], "concat")
        self.assertEqual(t[1][0], ("anchor", "line_start"))
        self.assertEqual(t[1][1][0], "look")          # (?!...) — Lookaround
        self.assertEqual(t[1][1][1:3], (False, True))  # lookahead, negative


class TestRealWorldPending(unittest.TestCase):
    """Эти паттерны требуют неподдержанных возможностей — ожидается чистый SYNTAX (а не падение)."""

    def test_currently_raises_syntax(self):
        for name, pat, reason in PENDING:
            with self.subTest(pattern=name, reason=reason):
                with self.assertRaises(TyphonError) as cm:
                    parse(Serotonin(B), pat)
                self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)


_PATS = dict(PHASE_A)


def _is_prime(n):
    if n < 2:
        return False
    d = 2
    while d * d <= n:
        if n % d == 0:
            return False
        d += 1
    return True


# Придуманные образцы данных (вход, ожидаемое accept). Истина выверена против re.
_PRIME_LENS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 15, 16, 17, 19, 20, 23, 25]

_DATES = [
    ("29.02.2024", True),    # високосный (÷4) — 29 февраля есть
    ("31.01.2020", True),    # январь, 31 день
    ("28.02.2021", True),    # обычный февраль
    ("15-06-1999", True),    # разделитель «-»
    ("01/01/2000", True),    # разделитель «/»
    ("30.04.2020", True),    # апрель, 30 дней
    ("29.02.2000", True),    # 2000 високосный (÷400)
    ("31.12.2023", True),    # декабрь, 31 день
    ("29.02.2016", True),    # високосный
    ("1.1.2020", True),      # однозначные день и месяц
    ("31.02.2020", False),   # 31 февраля не бывает
    ("29.02.2021", False),   # 2021 не високосный
    ("31.04.2020", False),   # в апреле 30 дней
    ("32.01.2020", False),   # день 32
    ("12.13.2020", False),   # месяц 13
    ("00.01.2020", False),   # день 00
    ("15/06-1999", False),   # смешанные разделители (их связывает обратная ссылка)
    ("29.02.1900", False),   # 1900 НЕ високосный (÷100, но не ÷400)
    ("31.11.2023", False),   # в ноябре 30 дней
    ("01.13.2020", False),   # месяц 13 (с однозначным днём)
]

_IPV6 = [
    ("2001:0db8:85a3:0000:0000:8a2e:0370:7334", True),  # полная форма
    ("::1", True),                                       # loopback
    ("fe80::1", True),                                   # сжатие нулей
    ("::ffff:192.168.1.1", True),                        # IPv4-mapped
    ("2001:db8::1", True),                               # сжатие в середине
    ("::", True),                                        # все нули
    ("2001:db8:0:0:0:0:2:1", True),                      # 8 групп без сжатия
    ("2a00:1450:4001::200e", True),                      # сжатие перед последней группой
    ("1::", True),                                        # сжатие в конце
    ("::ffff:0:0", True),                                # сжатие в начале
    ("gggg::1", False),                                  # «g» — не hex
    ("1.2.3.4", False),                                  # это IPv4, не IPv6
    ("12345::1", False),                                 # группа из 5 цифр
    ("2001:db8:::1", False),                             # тройное двоеточие
    ("", False),                                         # пусто
    ("hello", False),                                    # мусор
    ("2001:db8::1::2", False),                           # два сжатия «::»
    ("02001:db8::1", False),                             # группа из 5 знаков
    ("1:2:3:4:5:6:7", False),                            # только 7 групп без сжатия
    ("2001:db8:85a3:0:0:8a2e:0370:7334:99", False),      # 9 групп
]

_QUOTED = [
    ('"hello"', True),               # в кавычках, закрыто
    ("hello", True),                 # без кавычек
    ('""', True),                    # пустые кавычки
    ("", True),                      # пустая строка без кавычек
    ('"with spaces"', True),         # пробелы внутри кавычек
    ('"esc \\" quote"', True),       # экранированная кавычка внутри
    ("plain text", True),            # без кавычек, с пробелом
    ('"tab\\tchar"', True),          # экранированный символ
    ('"\\\\"', True),                # экранированный обратный слэш
    ("noquote\\escape", True),       # без кавычек, с экранированием
    ('"hello', False),               # открыто, не закрыто
    ('hello"', False),               # лишняя закрывающая
    ('"a"b"', False),                # кавычка внутри тела
    ('"unterminated', False),        # не закрыто
    ('unquoted"trailing', False),    # кавычка в неквотированном
    ('"a\\"', False),                # открыто, внутри экранированная кавычка, не закрыто
    ('"a""b"', False),               # «удвоение» — это не эскейп в данном паттерне
    ('a"b', False),                  # кавычка в середине без открытия
    ('"x"y"z"', False),              # три кавычки вне баланса
    ('"\\"', False),                 # открыто, эскейп съел закрывающую
]


class TestRealWorldMatching(unittest.TestCase):
    """Матчинг на придуманных образцах: accept/reject сверяется со стандартным re, а где у
    паттерна есть предметный смысл — ещё и с проставленной истиной."""

    def _accepts(self, pattern, s):
        prog = compile(Serotonin(10 ** 8), pattern)
        return search(Serotonin(10 ** 8), prog, s) is not None

    def _check(self, name, s, want):
        with self.subTest(pattern=name, text=s):
            got = self._accepts(_PATS[name], s)
            self.assertEqual(got, re.search(_PATS[name], s) is not None)   # дифференциал с re
            self.assertEqual(got, want)                                    # и с проставленной истиной

    def test_primality(self):
        # Паттерн совпадает ⟺ длина строки — простое число. Сверяем с re И с настоящей простотой.
        pat = _PATS["primality"]
        for n in _PRIME_LENS:
            s = "1" * n
            with self.subTest(length=n):
                got = self._accepts(pat, s)
                self.assertEqual(got, re.search(pat, s) is not None)
                self.assertEqual(got, _is_prime(n))

    def test_date_leap(self):
        for s, want in _DATES:
            self._check("date_leap", s, want)

    def test_ipv6(self):
        for s, want in _IPV6:
            self._check("ipv6", s, want)

    def test_conditional(self):
        for s, want in _QUOTED:
            self._check("conditional", s, want)


if __name__ == "__main__":
    unittest.main()
