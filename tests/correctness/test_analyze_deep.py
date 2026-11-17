# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Углублённый прогон статического анализа имён (typhon_light.analyze).

Каждый кейс собран в миксин _AnalyzeCases и гоняется ДВАЖДЫ:
  - TestAnalyzeDeepInProcess   — анализ в текущем процессе (ядро _analyze_internal);
  - TestAnalyzeDeepProcess     — анализ через НАСТОЯЩИЙ процесс (пул + сериализация статы).
Так проверяется и логика, и паритет двух путей, и что стата переживает границу процесса.

Покрытие: сложные алгоритмы (сортировка текста, разбивка на пары, подсчёт, регулярки), включения
всех видов, eval/exec литеральные и динамические, вложенные eval в 1/2/3 уровня, распространение
uses_dynamic снизу вверх, вычет встроенных/модулей и локальных переменных.
"""

import unittest

import typhon_light
from typhon_light.analyze import _analyze_internal
from typhon_light.api import _shutdown

BIG = 50_000_000


def _nest(code, levels):
    """Обернуть code в eval(...) нужное число раз, выбирая корректные кавычки через repr."""
    s = code
    for _ in range(levels):
        s = "eval(" + repr(s) + ")"
    return s


class _AnalyzeCases:
    """Кейсы. Конкретный режим даёт метод an(src) -> AnalyzeResult."""

    # ───────── помощники ─────────

    def _f(self, src, free, dyn=False):
        r = self.an(src)
        self.assertTrue(r.ok, "анализ упал (%r) для %r" % (r.error and r.error.kind, src))
        self.assertEqual(r.free, frozenset(free), "free для %r" % src)
        self.assertEqual(r.uses_dynamic, dyn, "uses_dynamic для %r" % src)
        return r

    # ───────── A. сложные алгоритмы (без eval) ─────────

    def test_text_sort_by_words(self):
        self._f("words = text.split()\nsorted_words = sorted(words)\nsorted_words", {"text"})

    def test_split_into_pairs(self):
        src = ("result = []\ni = 0\nwhile i < len(items) - 1:\n"
               "    result.append((items[i], items[i + 1]))\n    i = i + 2\nresult")
        self._f(src, {"items"})

    def test_regex_findall(self):
        self._f("tre.findall(pattern, haystack)", {"pattern", "haystack"})

    def test_regex_sub(self):
        self._f("cleaned = tre.sub(pat, repl, source_text)\ncleaned", {"pat", "repl", "source_text"})

    def test_regex_compile_then_use(self):
        self._f("rx = tre.compile(pattern)\nmatches = rx.findall(corpus)\nmatches", {"pattern", "corpus"})

    def test_word_count_dict(self):
        src = ("counts = {}\nfor w in words:\n    counts[w] = counts.get(w, 0) + 1\ncounts")
        self._f(src, {"words"})

    def test_list_comprehension_with_filter(self):
        self._f("[x * 2 for x in numbers if x > threshold]", {"numbers", "threshold"})

    def test_nested_comprehension(self):
        self._f("[row[col] for row in matrix for col in indices]", {"matrix", "indices"})

    def test_dict_comprehension_unpack(self):
        self._f("{k: v * factor for k, v in pairs}", {"factor", "pairs"})

    def test_set_comprehension(self):
        self._f("{w.lower() for w in words}", {"words"})

    def test_bubble_sort(self):
        src = ("arr = list(data)\nn = len(arr)\ni = 0\n"
               "while i < n:\n    j = 0\n    while j < n - i - 1:\n"
               "        if arr[j] > arr[j + 1]:\n            tmp = arr[j]\n"
               "            arr[j] = arr[j + 1]\n            arr[j + 1] = tmp\n        j = j + 1\n"
               "    i = i + 1\narr")
        self._f(src, {"data"})

    def test_fstring_fields(self):
        self._f('f"{name}: {score} ({rank})"', {"name", "score", "rank"})

    def test_fstring_nested_format_spec(self):
        self._f('f"{value:{width}.{prec}f}"', {"value", "width", "prec"})

    def test_ternary(self):
        self._f("big if x > limit else small", {"big", "x", "limit", "small"})

    def test_slice(self):
        self._f("text[start:end:step]", {"text", "start", "end", "step"})

    def test_chained_assignment(self):
        self._f("a = b = source\na + b", {"source"})

    def test_tuple_unpack_from_divmod(self):
        self._f("q, r = divmod(total, size)\nq + r", {"total", "size"})

    def test_augmented_on_subscript_no_assign(self):
        # a[i] += d : контейнер и индекс ЧИТАЮТСЯ, имя не попадает в assigns
        r = self._f("acc[idx] += delta", {"acc", "idx", "delta"})
        self.assertNotIn("acc", r.assigns)

    def test_augmented_on_attribute(self):
        self._f("obj.field -= amount", {"obj", "amount"})

    def test_membership_and_boolean(self):
        self._f("found = target in collection and target != sentinel\nfound",
                {"target", "collection", "sentinel"})

    def test_selection_sort_min_index(self):
        src = ("a = list(src)\nn = len(a)\ni = 0\n"
               "while i < n:\n    m = i\n    j = i + 1\n"
               "    while j < n:\n        if a[j] < a[m]:\n            m = j\n        j = j + 1\n"
               "    t = a[i]\n    a[i] = a[m]\n    a[m] = t\n    i = i + 1\na")
        self._f(src, {"src"})

    def test_combined_regex_sort_pairs(self):
        src = ("lines = tre.split(sep, blob)\n"
               "clean = [ln.strip() for ln in lines if ln]\n"
               "ordered = sorted(clean)\n"
               "pairs = []\ni = 0\n"
               "while i < len(ordered) - 1:\n"
               "    pairs.append((ordered[i], ordered[i + 1]))\n    i = i + 2\npairs")
        self._f(src, {"sep", "blob"})

    def test_comprehension_target_in_assigns_not_free(self):
        r = self._f("[i for i in seq]", {"seq"})
        self.assertIn("i", r.assigns)
        self.assertNotIn("i", r.free)

    def test_builtins_and_modules_all_excluded(self):
        self._f("len(s) + int(t) + tre.escape(u) + math.sqrt(w) + max(p, q)",
                {"s", "t", "u", "w", "p", "q"})

    # ───────── B. eval / exec ─────────

    def test_eval_literal(self):
        self._f('eval("a + b")', {"a", "b"})

    def test_exec_literal_assigns(self):
        self._f('exec("result = base * 2")\nresult', {"base"})

    def test_eval_nested_one_level(self):
        self._f(_nest("deep + 1", 1), {"deep"})

    def test_eval_nested_two_levels(self):
        self._f(_nest("alpha + beta", 2), {"alpha", "beta"})

    def test_eval_nested_three_levels(self):
        self._f(_nest("core + x", 3), {"core", "x"})

    def test_eval_literal_wrapping_dynamic_propagates(self):
        # снаружи литерал, но внутри динамический eval -> флаг всплывает наверх
        self._f('eval("eval(name)")', {"name"}, dyn=True)

    def test_eval_dynamic_var(self):
        self._f("eval(code_string)", {"code_string"}, dyn=True)

    def test_eval_dynamic_concatenation(self):
        self._f('eval("prefix_" + suffix)', {"suffix"}, dyn=True)

    def test_eval_dynamic_fstring(self):
        self._f('eval(f"{expr}")', {"expr"}, dyn=True)

    def test_exec_dynamic(self):
        self._f("exec(program)", {"program"}, dyn=True)

    def test_mixed_literal_eval_and_exec(self):
        self._f('exec("x = src_a")\neval("x + src_b")', {"src_a", "src_b"})

    def test_eval_literal_with_builtin_inside(self):
        self._f('eval("len(data)")', {"data"})

    def test_eval_literal_with_module_inside(self):
        self._f('eval("tre.escape(s)")', {"s"})

    def test_eval_inside_comprehension(self):
        self._f('[eval("base + i") for i in seq]', {"base", "seq"})

    def test_eval_literal_var_assigned_outside(self):
        self._f('total = start\neval("total + bonus")', {"start", "bonus"})

    def test_multiple_evals(self):
        self._f('eval("p + q")\neval("r + s")', {"p", "q", "r", "s"})

    def test_eval_literal_only_numbers(self):
        self._f('eval("1 + 2")', set())

    def test_eval_malformed_inner_is_dynamic(self):
        # кривой код внутри eval разобрать нельзя -> считаем непрозрачным
        self._f('eval("x +")', set(), dyn=True)

    def test_exec_literal_multistatement(self):
        self._f('exec("a = 1\\nb = a + ext")\nb', {"ext"})

    def test_combined_eval_with_algorithm(self):
        src = ('config = eval("base_threshold * scale")\n'
               "results = [item for item in dataset if item > config]\nresults")
        self._f(src, {"base_threshold", "scale", "dataset"})

    def test_eval_nested_two_with_builtin_inside(self):
        self._f(_nest("sorted(vals)", 2), {"vals"})

    def test_eval_dynamic_among_static(self):
        # один динамический eval делает весь анализ непрозрачным, но статические имена всё равно видны
        self._f('eval("p + q")\neval(dyn)', {"p", "q", "dyn"}, dyn=True)

    def test_exec_then_eval_uses_defined(self):
        # exec определяет state, eval его читает; оба литералы -> state не внешний
        self._f('exec("state = seed")\neval("state + step")', {"seed", "step"})


class TestAnalyzeDeepInProcess(_AnalyzeCases, unittest.TestCase):
    """Все кейсы — анализ в текущем процессе."""

    def an(self, src):
        return _analyze_internal(src, BIG)


class TestAnalyzeDeepProcess(_AnalyzeCases, unittest.TestCase):
    """Все кейсы — анализ через настоящий процесс (пул + сериализация статы)."""

    @classmethod
    def tearDownClass(cls):
        _shutdown()

    def an(self, src):
        return typhon_light.analyze(src, BIG)


if __name__ == "__main__":
    unittest.main()
