# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""_positive.py — каркас тотального корпуса работоспособности (фаза 4).

Задача корпуса — не защита и не границы, а **прямая работа**: делает ли каждая единица
функциональности то, что должна. Поводом послужил `str.split`, который молча терял
`maxsplit` и прожил три фазы и 78 зелёных модулей: он возвращал правдоподобный результат,
и слабая проверка «вызов не упал» его пропускала.

Три решения, на которых держится этот корпус.

**1. Инвентарь читается ИЗ КОДА, а не из памяти.** Списки методов берутся из белых списков
(`_STR_METHODS` и соседи), встроенные — из `_REGISTRY`, модули — из `_DISPATCH`. Добавленная
в будущем единица либо подхватится сама, либо покажется как непокрытая. «Покрыл всё» без
поимённого списка не принимается — именно так и теряется один метод из ста сорока.

**2. Ожидаемый результат НЕ пишется руками — его даёт настоящий Python.** Тот же исходник
исполняется дважды: интерпретатором Typhon и питоновским `eval`. Это убирает целый класс
ошибок «в тесте опечатка, а не в коде» и делает корпус сплошной сверкой с Python.
Исключения из этого правила перечислены в `Typhon.md` (раздел «Язык», «Отличия
от Python») и учтены в `_равны` и в переводе исходника для оракула.

**3. У каждого необязательного параметра — ДВА случая: без него и с ним, причём
подобранных так, что результаты РАЗНЫЕ.** Проверка «вызов с параметром не упал»
недостаточна: игнорируемый параметр даёт правдоподобный результат. Именно эта пара ловит
пропажу `maxsplit`.
"""

import math as _pymath
import re as _pyre

import decimal as _pydecimal

import typhon_light
from typhon_light.values import DANGER_methods as _M
from typhon_light import builtins as _B
from typhon_light.values import DANGER_math as _MT
from typhon_light.values import DANGER_regex as _RX

ЗАПАС = 5_000_000


# ───────────────────────────── инвентарь из кода ─────────────────────────────

def инвентарь():
    """Все именованные единицы функциональности, прочитанные из самого кода.

    Ключ — «категория.имя», как оно пишется в отчёте. Именно этот словарь задаёт, что
    считать покрытым: единица без единого случая попадёт в список непокрытых поимённо."""
    единицы = {}

    def добавить(категория, имена):
        for имя in имена:
            единицы["%s.%s" % (категория, имя)] = категория

    добавить("str", _M._STR_METHODS)
    добавить("bytes", _M._BYTES_METHODS)
    добавить("list", _M._LIST_METHODS)
    добавить("tuple", _M._TUPLE_METHODS)
    добавить("dict", _M._DICT_METHODS)
    добавить("set", _M._SET_METHODS)
    добавить("int", _M._INT_METHODS)
    добавить("float", _M._FLOAT_METHODS)
    добавить("decimal", _M._DEC_METHODS)
    добавить("builtin", _B._REGISTRY)
    добавить("static", _B._STATICS)
    добавить("math", _MT._DISPATCH)
    добавить("math", _MT._CONSTS)
    добавить("tre", _RX._RE_DISPATCH)
    добавить("Pattern", _RX._PAT_DISPATCH)
    добавить("Match", _RX._MATCH_DISPATCH)
    добавить("Match", _RX._MATCH_READ)
    return единицы


# ───────────────────────────── исполнение и сверка ─────────────────────────────

ОШИБКА = object()


def в_typhon(код):
    r = typhon_light.run(код, ЗАПАС, DANGER_run_in_current_process=True)
    if not r.ok:
        return ОШИБКА, "%s: %s" % (r.error.kind, r.error.message)
    return r.value, None


def _для_оракула(код):
    """Перевести исходник Typhon в равносильный питоновский.

    Различий ровно три, и все — про имена, а не про смысл: у нас модуль регулярок зовётся
    `tre`, а `Decimal` и `math` доступны без импорта."""
    return (код.replace("tre.", "_pyre.")
                .replace("Decimal(", "_pydecimal.Decimal(")
                .replace("math.", "_pymath."))


def в_python(код):
    окружение = {"_pyre": _pyre, "_pydecimal": _pydecimal, "_pymath": _pymath}
    исходник = _для_оракула(код)
    try:
        if "\n" in исходник:
            строки = исходник.split("\n")
            exec("\n".join(строки[:-1]), окружение)               # noqa: S102
            return eval(строки[-1], окружение), None              # noqa: S307
        return eval(исходник, окружение), None                    # noqa: S307
    except Exception as exc:                                       # noqa: BLE001
        return ОШИБКА, type(exc).__name__


def _равны(a, b):
    """Сравнение результата Typhon с результатом Python С УЧЁТОМ оговорённых отличий.

    Учтённые отличия (все записаны в `Typhon.md`, раздел «Язык», «Отличия от Python»):
      * порядок обхода множества у нас свой → множества сверяются по содержимому;
      * `keys()`/`values()`/`items()` возвращают список, а не «вид» → вид приводится к списку;
      * `Decimal` у нас свой тип → сверяется по десятичной записи;
      * ленивые (`range`, `enumerate`, `zip`, `reversed`) материализуются для сверки;
      * дробная тригонометрия может расходиться в последнем разряде → числа с плавающей
        точкой сверяются с допуском.

    Всё остальное сверяется точно, включая тип результата."""
    if isinstance(b, (type({}.keys()), type({}.values()), type({}.items()))):
        b = list(b)
    if isinstance(b, (range, enumerate, zip, reversed, map, filter)):
        b = list(b)
    if isinstance(a, set) or isinstance(b, set):
        return set(a) == set(b) if (_перечислимо(a) and _перечислимо(b)) else False
    if isinstance(b, _pydecimal.Decimal) or _похоже_на_decimal(a):
        return str(a) == str(b)
    if isinstance(a, float) or isinstance(b, float):
        if isinstance(a, float) and isinstance(b, float):
            if _pymath.isnan(a) and _pymath.isnan(b):
                return True
            if _pymath.isinf(a) or _pymath.isinf(b):
                return a == b
            return _pymath.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)
        return type(a) is type(b) and a == b
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return (type(a) is type(b) and len(a) == len(b)
                and all(_равны(x, y) for x, y in zip(a, b)))
    if isinstance(a, dict) and isinstance(b, dict):
        return (set(a) == set(b)
                and all(_равны(a[k], b[k]) for k in a))
    return type(a) is type(b) and a == b


def _перечислимо(v):
    return isinstance(v, (set, frozenset, list, tuple))


def _похоже_на_decimal(v):
    return type(v).__name__ == "Decimal" and not isinstance(v, _pydecimal.Decimal)


def сверить(код):
    """Прогнать исходник в Typhon и в Python. Вернуть (совпало?, пояснение)."""
    зн_t, вид_t = в_typhon(код)
    зн_p, вид_p = в_python(код)
    if зн_p is ОШИБКА:
        return False, "оракул сам не смог выполнить (%s) — случай написан неверно" % вид_p
    if зн_t is ОШИБКА:
        return False, "Typhon отказал (%s), Python вернул %r" % (вид_t, зн_p)
    if _равны(зн_t, зн_p):
        return True, ""
    return False, "Typhon %r, Python %r" % (зн_t, зн_p)
