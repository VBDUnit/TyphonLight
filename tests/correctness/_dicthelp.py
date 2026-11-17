# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Хелперы для тестов корректности: построить и осмотреть Typhon-словарь (TyphonDict).
Серотонин живёт в самом словаре (даётся при создании через new), методы берут его из объекта;
здесь строим словари с щедрым тестовым серотонином."""
from typhon_light.serotonin import Serotonin
from typhon_light.values import DANGER_dictionary as ddict
from typhon_light.values import DANGER_set as sv


def _f():
    return Serotonin(10 ** 9)


def td(pairs=()):
    """Построить Typhon-словарь из последовательности пар (ключ, значение)."""
    return ddict.new(_f(), list(pairs))


def dnat(d):
    """Typhon-словарь -> нативный dict для сравнения. Ключи должны быть хэшируемы нативно
    (скаляры или кортежи скаляров); для Decimal-ключей это не годится — сверяйте через dpairs."""
    return dict(ddict.iter_pairs(d))


def dpairs(d):
    """Список пар (ключ, значение) в порядке вставки."""
    return ddict.iter_pairs(d)


def dget(d, key):
    """Значение по ключу (безопасно, с серотонином)."""
    return ddict.__safe__get__(d, key)


def dlen(d):
    """Число пар."""
    return ddict.length(d)


def dnat_deep(v):
    """Рекурсивно перевести значение в нативное (вложенные Typhon-словари -> dict, списки и
    кортежи обходятся), чтобы сравнивать с нативным эталоном. Ключи должны быть нативно хэшируемы.
    Прочие значения (числа, строки, Decimal, None) возвращаются как есть."""
    if isinstance(v, ddict.TyphonDict):
        return {k: dnat_deep(val) for k, val in ddict.iter_pairs(v)}
    if isinstance(v, sv.TyphonSet):
        return {dnat_deep(x) for x in sv.iter_items(v)}     # → нативный set (сверка по содержимому)
    if isinstance(v, list):
        return [dnat_deep(x) for x in v]
    if isinstance(v, tuple):
        return tuple(dnat_deep(x) for x in v)
    return v
