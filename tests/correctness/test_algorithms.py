# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Реальные алгоритмы на Typhon (а не синтетика/атаки): проверяем, что язык годен для практики и
разнообразно гоняет встроенные функции/методы. Три группы:
  CLASSIC  — классические алгоритмы (циклы, списки, арифметика);
  TOOLARGS — практическое: валидация/нормализация аргументов, как при проверке входов тула в
             агентной системе (диапазоны, идентификаторы, email-подобное, даты, enum, пагинация...);
  STRINGS  — строковая обработка поразнообразнее.

Каждая программа возвращает НАТИВНО сравнимое значение (число/строка/список/кортеж/bool);
словари отдаются как sorted(d.items()), чтобы сравнение не зависело от вида словаря на выходе.
Ожидаемые значения записаны рядом с программой.
"""

import unittest

import typhon_light

B = 10 ** 7


# ───────────────────────── программы (имя, исходник, ожидаемое) ─────────────────────────

CLASSIC = [
    ("fibonacci(30)", """
a, b = 0, 1
i = 0
while i < 30:
    a, b = b, a + b
    i = i + 1
a
""", 832040),

    ("factorial(12)", """
f = 1
for i in range(1, 13):
    f = f * i
f
""", 479001600),

    ("gcd(1071,462)", """
a, b = 1071, 462
while b != 0:
    a, b = b, a % b
a
""", 21),

    ("lcm(12,18)", """
x, y = 12, 18
a, b = x, y
while b != 0:
    a, b = b, a % b
x * y // a
""", 36),

    ("sieve<50", """
n = 50
s = [True] * n
s[0] = False
s[1] = False
i = 2
while i * i < n:
    if s[i]:
        j = i * i
        while j < n:
            s[j] = False
            j = j + i
    i = i + 1
[k for k in range(n) if s[k]]
""", [2,3,5,7,11,13,17,19,23,29,31,37,41,43,47]),

    ("bubble_sort", """
lst = [5, 2, 9, 1, 5, 6, 3]
n = len(lst)
i = 0
while i < n:
    j = 0
    while j < n - 1 - i:
        if lst[j] > lst[j+1]:
            lst[j], lst[j+1] = lst[j+1], lst[j]
        j = j + 1
    i = i + 1
lst
""", [1,2,3,5,5,6,9]),

    ("insertion_sort", """
lst = [9, 3, 7, 1, 8, 2]
i = 1
while i < len(lst):
    key = lst[i]
    j = i - 1
    while j >= 0 and lst[j] > key:
        lst[j+1] = lst[j]
        j = j - 1
    lst[j+1] = key
    i = i + 1
lst
""", [1,2,3,7,8,9]),

    ("selection_sort", """
lst = [4, 1, 7, 3, 9, 2]
n = len(lst)
i = 0
while i < n:
    mn = i
    j = i + 1
    while j < n:
        if lst[j] < lst[mn]:
            mn = j
        j = j + 1
    lst[i], lst[mn] = lst[mn], lst[i]
    i = i + 1
lst
""", [1,2,3,4,7,9]),

    ("binary_search", """
arr = [1,3,5,7,9,11,13,15]
target = 11
lo, hi = 0, len(arr) - 1
found = -1
while lo <= hi:
    mid = (lo + hi) // 2
    if arr[mid] == target:
        found = mid
        lo = hi + 1
    elif arr[mid] < target:
        lo = mid + 1
    else:
        hi = mid - 1
found
""", 5),

    ("collatz_len(27)", """
n = 27
steps = 0
while n != 1:
    if n % 2 == 0:
        n = n // 2
    else:
        n = 3 * n + 1
    steps = steps + 1
steps
""", 111),

    ("count_primes<100", """
count = 0
for k in range(2, 100):
    is_p = True
    d = 2
    while d * d <= k:
        if k % d == 0:
            is_p = False
            d = k
        d = d + 1
    if is_p:
        count = count + 1
count
""", 25),

    ("sum_of_digits(987654)", """
n = 987654
total = 0
while n > 0:
    total = total + n % 10
    n = n // 10
total
""", 39),

    ("reverse_int(12345)", """
n = 12345
rev = 0
while n > 0:
    rev = rev * 10 + n % 10
    n = n // 10
rev
""", 54321),

    ("fast_power(3,13)", """
base, exp, result = 3, 13, 1
while exp > 0:
    if exp % 2 == 1:
        result = result * base
    base = base * base
    exp = exp // 2
result
""", 1594323),

    ("is_perfect(28)", """
n = 28
total = 0
for d in range(1, n):
    if n % d == 0:
        total = total + d
total == n
""", True),
]


TOOLARGS = [
    ("clamp(150,0,100)", """
v, lo, hi = 150, 0, 100
if v < lo:
    r = lo
elif v > hi:
    r = hi
else:
    r = v
r
""", 100),

    ("in_range(5,1,10)", """
v, lo, hi = 5, 1, 10
lo <= v and v <= hi
""", True),

    ("valid_identifier", """
s = "my_var1"
ok = len(s) > 0
first = s[0]
if not (first.isalpha() or first == "_"):
    ok = False
i = 1
while i < len(s):
    c = s[i]
    if not (c.isalpha() or c.isdigit() or c == "_"):
        ok = False
    i = i + 1
ok
""", True),

    ("invalid_identifier", """
s = "1bad-name"
ok = len(s) > 0
first = s[0]
if not (first.isalpha() or first == "_"):
    ok = False
i = 1
while i < len(s):
    c = s[i]
    if not (c.isalpha() or c.isdigit() or c == "_"):
        ok = False
    i = i + 1
ok
""", False),

    ("email_ish_ok", """
s = "user@example.com"
parts = s.split("@")
ok = len(parts) == 2
if ok:
    local = parts[0]
    domain = parts[1]
    ok = len(local) > 0 and len(domain) > 0 and domain.find(".") > 0
ok
""", True),

    ("email_ish_bad", """
s = "no-at-sign.com"
parts = s.split("@")
len(parts) == 2
""", False),

    ("hex_color_ok", """
s = "#1a2B3c"
ok = len(s) == 7 and s[0] == "#"
i = 1
while i < len(s):
    c = s[i]
    is_hex = c.isdigit() or (c >= "a" and c <= "f") or (c >= "A" and c <= "F")
    if not is_hex:
        ok = False
    i = i + 1
ok
""", True),

    ("date_ish_ok", """
s = "2026-06-12"
ok = len(s) == 10 and s[4] == "-" and s[7] == "-"
if ok:
    y = s[0:4]
    m = s[5:7]
    d = s[8:10]
    ok = y.isdigit() and m.isdigit() and d.isdigit()
    if ok:
        mm = int(m)
        dd = int(d)
        ok = 1 <= mm and mm <= 12 and 1 <= dd and dd <= 31
ok
""", True),

    ("all_positive_ok", """
vals = [3, 7, 1, 42, 5]
ok = True
for v in vals:
    if v <= 0:
        ok = False
ok
""", True),

    ("all_positive_bad", """
vals = [3, 7, -1, 42]
all([v > 0 for v in vals])
""", False),

    ("parse_kv", """
s = "host=local,port=8080,retries=3"
d = {}
for pair in s.split(","):
    kv = pair.split("=")
    d[kv[0]] = kv[1]
sorted(d.items())
""", [("host","local"),("port","8080"),("retries","3")]),

    ("fill_defaults", """
given = {"limit": 50}
defaults = {"limit": 10, "offset": 0, "order": "asc"}
out = {}
for k in defaults:
    out[k] = defaults[k]
for k in given:
    out[k] = given[k]
sorted(out.items())
""", [("limit",50),("offset",0),("order","asc")]),

    ("enum_member", """
allowed = ["asc", "desc"]
val = "desc"
val in allowed
""", True),

    ("pagination_ok", """
page, size = 2, 50
1 <= page and 1 <= size and size <= 100
""", True),

    ("required_keys", """
cfg = {"name": "x", "url": "y", "token": "z"}
required = ["name", "url", "token"]
ok = True
for k in required:
    if k not in cfg:
        ok = False
ok
""", True),

    ("missing_key", """
cfg = {"name": "x", "url": "y"}
required = ["name", "url", "token"]
all([k in cfg for k in required])
""", False),

    ("sanitize_whitelist", """
s = "a1!b2@c3#"
allowed = ""
for c in s:
    if c.isalpha() or c.isdigit():
        allowed = allowed + c
allowed
""", "a1b2c3"),

    ("count_valid_args", """
args = ["", "ok", "  ", "yes", "no", ""]
count = 0
for a in args:
    if len(a.strip()) > 0:
        count = count + 1
count
""", 3),
]


STRINGS = [
    ("word_count", """
s = "the cat sat on the mat today"
len(s.split())
""", 7),

    ("reverse_words", """
s = "hello world foo bar"
words = s.split()
out = []
i = len(words) - 1
while i >= 0:
    out = out + [words[i]]
    i = i - 1
" ".join(out)
""", "bar foo world hello"),

    ("count_vowels", """
s = "the quick brown fox"
vowels = "aeiou"
count = 0
for c in s:
    if c in vowels:
        count = count + 1
count
""", 5),

    ("caesar_cipher", """
s = "abcxyz"
shift = 3
out = ""
for c in s:
    p = (ord(c) - ord("a") + shift) % 26 + ord("a")
    out = out + chr(p)
out
""", "defabc"),

    ("is_palindrome_ok", """
s = "racecar"
rev = s[::-1]
s == rev
""", True),

    ("is_palindrome_bad", """
s = "hello"
s == s[::-1]
""", False),

    ("run_length_encode", """
s = "aaabbbcccd"
out = ""
i = 0
while i < len(s):
    c = s[i]
    cnt = 1
    while i + cnt < len(s) and s[i+cnt] == c:
        cnt = cnt + 1
    out = out + c + str(cnt)
    i = i + cnt
out
""", "a3b3c3d1"),

    ("longest_word", """
s = "the quick brown jumped over"
best = ""
for w in s.split():
    if len(w) > len(best):
        best = w
best
""", "jumped"),

    ("char_frequency", """
s = "banana"
freq = {}
for c in s:
    if c in freq:
        freq[c] = freq[c] + 1
    else:
        freq[c] = 1
sorted(freq.items())
""", [("a",3),("b",1),("n",2)]),

    ("title_case", """
s = "hello brave new world"
parts = []
for w in s.split():
    parts = parts + [w[0].upper() + w[1:]]
" ".join(parts)
""", "Hello Brave New World"),

    ("csv_sum", """
s = "10,20,30,40,5"
total = 0
for piece in s.split(","):
    total = total + int(piece)
total
""", 105),

    ("template_sub", """
tpl = "Hello {name}, you have {n} messages"
out = tpl.replace("{name}", "Bob").replace("{n}", "5")
out
""", "Hello Bob, you have 5 messages"),

    ("normalize_ws", """
s = "   foo    bar   baz  "
" ".join(s.split())
""", "foo bar baz"),

    ("acronym", """
s = "portable network graphics"
out = ""
for w in s.split():
    out = out + w[0].upper()
out
""", "PNG"),

    ("count_word_freq", """
text = "red blue red green blue red"
freq = {}
for w in text.split():
    freq[w] = freq.get(w, 0) + 1
sorted(freq.items())
""", [("blue",2),("green",1),("red",3)]),
]


# ───────────────────────────────── каркас тестов ─────────────────────────────────

class _Base(unittest.TestCase):
    def _check_all(self, programs):
        for name, src, expected in programs:
            with self.subTest(algo=name):
                r = typhon_light.run(src, B)
                self.assertTrue(r.ok, "%s не выполнилась: %s" % (
                    name, "" if r.ok else (r.error.kind + ": " + r.error.message)))
                self.assertEqual(r.value, expected, "%s дал неверный результат" % name)


class TestAlgorithmsClassic(_Base):
    def test_classics(self):
        self._check_all(CLASSIC)


class TestToolArgValidation(_Base):
    def test_toolargs(self):
        self._check_all(TOOLARGS)


class TestStrings(_Base):
    def test_strings(self):
        self._check_all(STRINGS)


if __name__ == "__main__":
    unittest.main()
