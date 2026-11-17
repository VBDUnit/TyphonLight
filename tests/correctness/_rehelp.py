# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Общие хелперы тестов TyphonRegex.

  compile_ours(pat)        — скомпилировать движком TyphonRegex (через слой значений), вернуть объект паттерна.
  run_lang(src)            — выполнить исходник Typhon (для тестов API re на уровне языка).
  span(pat, s, how)        — результат поиска: (start, end) или None. how ∈ search/full/match.
  groups(pat, s)           — кортеж строк подгрупп при поиске или None.
  syntax(tc, pat)          — утверждать, что движок отвергает паттерн с ErrorKind.SYNTAX.
  serotonin_search_burnout / serotonin_compile_burnout — при малом серотонине поиск или
                             компиляция обязаны кончиться BURNOUT, а не зависанием.
"""


from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values import DANGER_regex as R
from typhon_light.values.DANGER_regex import RE_MODULE as RE
from typhon_light.evaluator import run_source

BIG = 5 * 10 ** 6


def compile_ours(pat, b=BIG):
    return R._re_compile(Serotonin(b), RE, pat)


def run_lang(src, b=BIG):
    """Выполнить исходник Typhon (для тестов API re на уровне ЯЗЫКА)."""
    return run_source(Serotonin(b), src)




def serotonin_search_burnout(tc, pat, s, serotonin, how="search"):
    """Стресс: поиск катастрофического/рекурсивного паттерна при малом серотонине → BURNOUT
    (а не зависание/крах). Компиляция — на большом серотонине, упор — в поиске."""
    tp = compile_ours(pat)
    f = {"search": R._do_search, "full": R._do_fullmatch, "match": R._do_match}[how]
    with tc.assertRaises(TyphonError) as cm:
        f(Serotonin(serotonin), tp.program, tp.source, s)
    tc.assertEqual(cm.exception.kind, ErrorKind.BURNOUT, "ожидался BURNOUT: %r / %r" % (pat, s))


def serotonin_compile_burnout(tc, pat, serotonin):
    """Стресс: компиляция глубоко вложенного паттерна при малом серотонине → BURNOUT."""
    with tc.assertRaises(TyphonError) as cm:
        R._re_compile(Serotonin(serotonin), RE, pat)
    tc.assertEqual(cm.exception.kind, ErrorKind.BURNOUT, "ожидался BURNOUT при компиляции %r" % (pat,))


def span(pat, s, how="search"):
    tp = compile_ours(pat)
    f = {"search": R._do_search, "full": R._do_fullmatch, "match": R._do_match}[how]
    m = f(Serotonin(BIG), tp.program, tp.source, s)
    return None if m is None else (m.caps[0], m.caps[1])




def groups(pat, s):
    """Кортеж строк подгрупп (1..n) при поиске, или None если совпадения нет."""
    tp = compile_ours(pat)
    m = R._do_search(Serotonin(BIG), tp.program, tp.source, s)
    if m is None:
        return None
    ng = len(m.caps) // 2
    return tuple(s[m.caps[2 * i]:m.caps[2 * i + 1]] if m.caps[2 * i] is not None else None
                 for i in range(1, ng))




def syntax(tc, pat):
    with tc.assertRaises(TyphonError) as cm:
        compile_ours(pat)
    tc.assertEqual(cm.exception.kind, ErrorKind.SYNTAX, "ожидался SYNTAX на %r" % (pat,))
