# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Вторая партия паттернов практического вида (форматы данных, журналы, идентификаторы) —
стенд матчинга движка регулярных выражений.

Каждый паттерн прогоняется на каверзных данных (около двадцати на паттерн, примерно поровну
валидных и невалидных), и для каждого входа accept/reject движка сверяется со стандартным `re`.
Дополнительно проверяется, что набор не вырожден (есть и да, и нет), а у позиционных матчеров
(#6, #7, #15) — позиция первого совпадения.

Именованные группы записаны в питоновской форме `(?P<name>)`, чтобы было с чем сверять.
#19 (ссылки Markdown с двойной рекурсией `(?1)`/`(?2)`) в `re` не выразим и исключён из сверки
(RECURSIVE_IDS); тестов над ним в этом файле нет.
"""

import re
import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.regex import compile as tcompile, search

B = 10 ** 8

NAMES = {
    1: "email", 2: "semver", 3: "iso8601", 4: "cron", 5: "csv_row",
    6: "csv_split_comma", 7: "thousands_sep", 8: "roman", 9: "port", 10: "card_number",
    11: "uuid", 12: "mac", 13: "string_literal", 14: "time_12_24", 15: "camel_split",
    16: "domain", 17: "access_log", 18: "css_color", 19: "markdown_link", 20: "uri",
}

PAT = {}
PAT[1]  = r'^(?:[A-Za-z0-9_%+-]+(?:\.[A-Za-z0-9_%+-]+)*|"(?:[^"\\\r\n]|\\.)+")@(?:(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}|\[(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\])$'
PAT[2]  = r'^(?!0\d)(\d+)\.(?!0\d)(\d+)\.(?!0\d)(\d+)(?:-((?!0\d+(?![0-9A-Za-z-]))[0-9A-Za-z-]+(?:\.(?!0\d+(?![0-9A-Za-z-]))[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$'
PAT[3]  = r'^(?:[1-9]\d{3}-(?:(?:0[1-9]|1[0-2])-(?:0[1-9]|1\d|2[0-8])|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31)|(?:[1-9]\d(?:0[48]|[2468][048]|[13579][26])|(?:[2468][048]|[13579][26])00)-02-29)T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,9})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$'
PAT[4]  = r'^(\*(?:\/\d+)?|[0-5]?\d(?:-[0-5]?\d)?(?:\/\d+)?(?:,[0-5]?\d(?:-[0-5]?\d)?(?:\/\d+)?)*)\s+(\*(?:\/\d+)?|(?:[01]?\d|2[0-3])(?:-(?:[01]?\d|2[0-3]))?(?:\/\d+)?(?:,(?:[01]?\d|2[0-3])(?:-(?:[01]?\d|2[0-3]))?(?:\/\d+)?)*)\s+(\*(?:\/\d+)?|(?:[1-9]|[12]\d|3[01])(?:-(?:[1-9]|[12]\d|3[01]))?(?:\/\d+)?(?:,(?:[1-9]|[12]\d|3[01])(?:-(?:[1-9]|[12]\d|3[01]))?(?:\/\d+)?)*)\s+(\*(?:\/\d+)?|(?:[1-9]|1[0-2]|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)(?:-(?:[1-9]|1[0-2]|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC))?(?:\/\d+)?(?:,(?:[1-9]|1[0-2]|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)(?:-(?:[1-9]|1[0-2]|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC))?(?:\/\d+)?)*)\s+(\*(?:\/\d+)?|(?:[0-7]|MON|TUE|WED|THU|FRI|SAT|SUN)(?:-(?:[0-7]|MON|TUE|WED|THU|FRI|SAT|SUN))?(?:\/\d+)?(?:,(?:[0-7]|MON|TUE|WED|THU|FRI|SAT|SUN)(?:-(?:[0-7]|MON|TUE|WED|THU|FRI|SAT|SUN))?(?:\/\d+)?)*)$'
PAT[5]  = r'^(?:"(?:[^"]|"")*"|[^",\r\n]*)(?:,(?:"(?:[^"]|"")*"|[^",\r\n]*))*$'
PAT[6]  = r',(?=(?:[^"]*"[^"]*")*[^"]*$)'
PAT[7]  = r'\B(?=(?:\d{3})+(?!\d))'
PAT[8]  = r'^(?!$)M{0,3}(?:D?C{0,3}|C[DM])(?:L?X{0,3}|X[LC])(?:V?I{0,3}|I[VX])$'
PAT[9]  = r'^(?:6553[0-5]|655[0-2]\d|65[0-4]\d{2}|6[0-4]\d{3}|[1-5]\d{4}|[1-9]\d{0,3}|0)$'
PAT[10] = r'^(?=\d{13,19}$)(?:4\d{12}(?:\d{3})?|5[1-5]\d{14}|3[47]\d{13}|6011\d{12}|35(?:2[89]|[3-8]\d)\d{12})$'
PAT[11] = r'^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
PAT[12] = r'^(?:[0-9A-Fa-f]{2}([:-])[0-9A-Fa-f]{2}(?:\1[0-9A-Fa-f]{2}){4}|[0-9A-Fa-f]{12}|[0-9A-Fa-f]{4}(\.)[0-9A-Fa-f]{4}\2[0-9A-Fa-f]{4})$'
PAT[13] = r'"[^"\\]*(?:\\.[^"\\]*)*"'
PAT[14] = r'^(?:(?:0?[1-9]|1[0-2]):[0-5]\d(?::[0-5]\d)?\s?[AaPp]\.?[Mm]\.?|(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?)$'
PAT[15] = r'(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])'
PAT[16] = r'^(?=.{1,253}$)(?:(?!-)[a-zA-Z0-9-]{1,63}(?<!-)\.)+[a-zA-Z]{2,63}$'
PAT[17] = r'^(?P<ip>\S+) \S+ (?P<user>\S+) \[(?P<time>[^\]]+)\] "(?P<method>[A-Z]+) (?P<path>[^" ]+) HTTP\/(?P<ver>[\d.]+)" (?P<status>\d{3}) (?P<size>\d+|-)(?: "(?P<referer>[^"]*)" "(?P<ua>[^"]*)")?$'
PAT[18] = r'^(?:#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})|rgba?\(\s*(?:25[0-5]|2[0-4]\d|1?\d?\d)\s*,\s*(?:25[0-5]|2[0-4]\d|1?\d?\d)\s*,\s*(?:25[0-5]|2[0-4]\d|1?\d?\d)\s*(?:,\s*(?:0|1|0?\.\d+)\s*)?\)|hsla?\(\s*(?:360|3[0-5]\d|[12]?\d?\d)\s*,\s*(?:100|\d?\d)%\s*,\s*(?:100|\d?\d)%\s*(?:,\s*(?:0|1|0?\.\d+)\s*)?\))$'
PAT[19] = r'\[((?:[^\[\]]++|\[(?1)\])*+)\]\(((?:[^()\s]++|\((?2)\))*+)(?:\s+"[^"]*")?\)'  # рекурсия (?1)/(?2): в re её нет
PAT[20] = r'^(?P<scheme>[a-z][a-z0-9+.-]*):(?:\/\/(?:(?P<user>[^:@\/?#]+)(?::(?P<pass>[^@\/?#]*))?@)?(?P<host>\[[0-9a-fA-F:.]+\]|(?:[^:\/?#\[\]@]+))(?::(?P<port>\d{1,5}))?)?(?P<path>[^?#]*)(?:\?(?P<query>[^#]*))?(?:#(?P<fragment>.*))?$'

RECURSIVE_IDS = [19]   # markdown_link: рекурсия (?1)/(?2). Стандартный re её НЕ поддерживает, поэтому
                       # из re-дифференциала исключён.
PHASE_A_IDS = [i for i in range(1, 21) if i not in RECURSIVE_IDS]

# Данные. В каждом списке сперва идут ВАЛИДНЫЕ примеры, затем НЕвалидные (каверзные).
DATA = {}
DATA[1] = [
    "anna@example.org", "a.b.c@mail.example.net", "x+tag@example.com", "user_name@sub.example.org",
    '"anna k"@example.org', "1234@example.com", "a@b.cd", "user@[10.20.30.40]",
    "Anna.K@Example.io", "x@a-b.example",
    "@example.org", "anna@", "anna@@example.org", "anna.@example.org", "anna@example",
    "anna @example.org", ".anna@example.org", "anna@.org", "anna@example..org", "anna@-bad.org",
    "user@[300.1.1.1]",
]
DATA[2] = [
    "1.0.0", "0.0.0", "10.20.30", "3.1.4-beta", "3.1.4-beta.2", "3.1.4-0x1f", "3.1.4+linux",
    "3.1.4-rc.2+b.77", "4.0.0-a.0.b.10", "7.2.9+git.3fa9c1e",
    "1.0", "01.0.0", "1.00.0", "1.0.0-007", "1.0.0-", "1.0.0+", "v1.0.0", "1.0.0.0", "1.2.3- ",
    "1.0.0-a..b",
]
DATA[3] = [
    "2024-02-29T12:00:00Z", "2024-02-29T12:00:00+05:30", "2023-01-01T00:00:00Z", "2023-12-31T23:59:59Z",
    "2023-06-15T12:30:45.123Z", "2023-06-15T12:30:45.123456789Z", "2000-02-29T00:00:00Z", "2023-04-30T23:59:59-08:00",
    "2023-02-29T12:00:00Z", "2023-13-01T00:00:00Z", "2023-00-01T00:00:00Z", "2023-01-32T00:00:00Z",
    "2023-04-31T00:00:00Z", "2023-06-15T24:00:00Z", "2023-06-15T12:60:00Z", "2023-06-15 12:00:00Z",
    "2023-06-15T12:00:00", "1900-02-29T00:00:00Z", "2023-06-15T12:00:00.Z", "2023-06-15T12:00:00+5:30",
]
DATA[4] = [
    "* * * * *", "*/15 * * * *", "0 0 * * *", "1-5 * * * *", "1,3,5-9/2 * * * *", "0 9-17 * * MON-FRI",
    "0 0 1 JAN *", "30 4 1,15 * 5", "0 0 * * 0", "*/5 */2 * * *",
    "* * * *", "60 * * * *", "* 24 * * *", "* * 32 * *", "* * 0 * *", "* * * 13 *", "* * * * 8",
    "* * * FOO *", "", "* * * * * *",
]
DATA[5] = [
    'a,b,c', '"hello",world', '"he said ""hi""",ok', '1,2,3,4,5', '', 'a', '"a,b",c', ',,', '""', '"x"",y',
    '"unclosed,b', 'a"b,c', 'a\nb', 'a,"b', '"a"b",c', '"",,"",', 'field1,"f2","f3""x"', 'x,,,y', '"\n"',
    'tail"',
]
DATA[6] = [
    'a,b', 'a,"b,c"', '"a,b",c', 'one,two,three', '"x","y"', 'a,b,"c,d",e', 'start,"mid,dle",end',
    '","', '"a","b","c"', '"a,b","c,d"', '"a,b,c","d,e"', 'a,',
    '"a,b"', 'no commas here', '"a,b,c"', '""', 'plain', '"only,inside"', 'abc', 'a',
]
DATA[7] = [
    "1234567", "1234", "12345", "1000", "1000000", "999999", "123456789", "999999999", "7654321",
    "999", "12", "1", "100", "12.50", "0", "99", "10", "invalidtext", "42", "123",
]
DATA[8] = [
    "I", "IV", "IX", "XL", "MMMCMXCIX", "MMXXVI", "XIV", "MDCCLXXVI", "III", "VIII",
    "", "IIII", "VV", "IC", "IL", "XM", "MMMM", "VX", "abc", "iv",
]
DATA[9] = [
    "0", "1", "80", "443", "8080", "65535", "65000", "1024", "9999", "59999",
    "65536", "70000", "99999", "100000", "-1", "", "abc", "080", "65540", "6553a",
]
DATA[10] = [
    "4000123412341234", "4000123412340", "5100555566667777", "5500111122223333", "340012341234123",
    "370099998888777", "6011000011112222", "3528123412341234", "3589000011112222", "4111222233334444555",
    "1234567890123456", "400012341234123", "5600555566667777", "3412341234123", "",
    "4000-1234-1234-1234", "abcd", "6012000011112222", "9000123412341234", "3527123412341234",
]
DATA[11] = [
    "550e8400-e29b-41d4-a716-446655440000", "6ba7b810-9dad-11d1-80b4-00c04fd430c8",
    "00000000-0000-1000-8000-000000000000", "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    "550e8400-e29b-31d4-9716-446655440000",
    "550e8400-e29b-41d4-a716-44665544000", "550e8400-e29b-61d4-a716-446655440000",
    "550e8400-e29b-41d4-c716-446655440000", "550e8400e29b41d4a716446655440000",
    "550e8400-e29b-41d4-a716-446655440000-x", "zzze8400-e29b-41d4-a716-446655440000", "",
    "550e8400-e29b-01d4-a716-446655440000", "550E8400-E29B-41D4-A716-446655440000",
]
DATA[12] = [
    "AA:BB:CC:DD:EE:FF", "aa:bb:cc:dd:ee:ff", "AA-BB-CC-DD-EE-FF", "AABBCCDDEEFF", "AABB.CCDD.EEFF",
    "01:23:45:67:89:ab", "0123456789ab", "aa-bb-cc-dd-ee-ff", "ABCDEF012345",
    "AA:BB-CC:DD-EE:FF", "AA:BB:CC:DD:EE", "GG:BB:CC:DD:EE:FF", "AABBCCDDEEF", "AA:BB:CC:DD:EE:FF:00",
    "", "AA.BB.CC.DD.EE.FF", "AABB.CCDD.EE", "AA::BB:CC:DD:EE:FF",
]
DATA[13] = [
    '"hello"', 'x"hi"y', '""', '"with \\"esc\\" q"', '"tab\\there"', 'say "hi" now', '"a""b"',
    'prefix"X"', '"\\n"', '""""', '"a\\\\"', '"end"', 'start "mid" "end2"', '"line1"and"line2"',
    '"unclosed', 'no quotes', '', '"\\"', 'just text', '"',
]
DATA[14] = [
    "11:30 PM", "12:00 AM", "9:05 am", "23:59", "00:00", "1:30 PM", "12:30:45 PM", "23:59:59", "08:15", "11:59 p.m.",
    "13:00 PM", "25:00", "12:60", "99:99", "abc", "", "12:5 PM", "11:30 XM", "24:00", "0:60",
]
DATA[15] = [
    "camelCase", "PascalCase", "XMLHttpRequest", "getHTTPResponse", "data2value", "value123",
    "parseInt", "HTML5", "iOS", "myVar",
    "lowercase", "UPPER", "snake_case", "ABC", "123", "a", "x", "ALLCAPS", "plainword", "kebab-case",
]
DATA[16] = [
    "example.com", "sub.domain.co.uk", "a.bc", "test-site.org", "a.b.c.d.e.f.com", "123.example.com", "x.io",
    "xn--d1acufc.xn--p1ai",
    "-example.com", "example-.com", "example..com", "example.c", "com", "exa mple.com", "example.123",
    ("a" * 64) + ".com", ".com", "example.com-", "UPPER.COM",
]
DATA[17] = [
    '192.0.2.10 - - [03/Mar/2026:08:15:02 +0100] "GET /static/logo.png HTTP/1.1" 200 4096',
    '192.0.2.10 - anna [03/Mar/2026:08:15:03 +0100] "GET /index.html HTTP/1.1" 200 1534 "http://example.org/" "TestAgent/2.1"',
    '::1 - - [01/Jan/2026:00:00:00 +0000] "POST /api HTTP/2.0" 404 -',
    '198.51.100.7 - admin [12/Dec/2025:10:00:00 +0000] "DELETE /x HTTP/1.1" 204 0',
    '203.0.113.5 - - [01/Jan/2026:00:00:00 +0000] "GET / HTTP/1.0" 301 512 "-" "fetch/1.0"',
    '192.0.2.44 - - [t] "PUT /a/b HTTP/1.1" 500 999',
    '192.0.2.10 - - 03/Mar/2026 "GET / HTTP/1.0" 200 100',
    '192.0.2.10 - - [t] "get / HTTP/1.0" 200 100',
    '192.0.2.10 - - [t] "GET / HTTP/1.0" 20 100',
    '192.0.2.10 - - [t] "GET /" 200 100',
    '', 'garbage line', '192.0.2.10 - - [t] "GET / HTTP/1.0" 200',
]
DATA[18] = [
    "#fff", "#ffff", "#ffffff", "#ffffffff", "rgb(255,0,0)", "rgba(0,0,0,0.5)", "hsl(360,100%,50%)",
    "hsla(120,50%,50%,1)", "rgb(0, 128, 255)", "#000",
    "#ff", "#fffff", "rgb(256,0,0)", "rgb(255,0)", "hsl(361,100%,100%)", "hsl(100,101%,50%)",
    "rgb(255 0 0)", "fff", "rgba(0,0,0,2)", "#gggggg",
]
DATA[20] = [
    "http://example.com", "https://user:pass@host.com:8080/path?query=1#frag", "ftp://files.example.com/file.txt",
    "mailto:john@example.com", "http://[2001:db8::1]:80/", "scheme://host", "a:b", "https://example.com/path/to/page",
    "HTTP://X", "custom+scheme://h",
    "://example.com", "1http://x", "httpexample.com", "", " http://x", "ht tp://x", "://", "http:", "//only", "FOO",
]

DATA[19] = [
    "[a](u)", "[text](http://x)", "[a[b]c](u)", "[](url)", "[link](http://example.com)",
    "[a [nested] b](url)", "[x](y(z))", "[deep[a[b]c]d](u)",
    "[x](y", "plain", "[text]", "(url)", "", "[a] (u)", "text](url)", "[unclosed](url",
]

_POS = {6, 7, 15}      # позиционные матчеры — сверяем ещё и позицию первого совпадения


class TestRealWorld2Compiles(unittest.TestCase):
    def test_phase_a_compiles(self):
        for i in PHASE_A_IDS:
            with self.subTest(pattern=NAMES[i]):
                self.assertGreater(len(tcompile(Serotonin(B), PAT[i]).code), 0)
                re.compile(PAT[i])                       # и re должен принимать (оракул валиден)

class TestRealWorld2Matching(unittest.TestCase):
    """Сверка accept/reject со стандартным re по каждому паттерну."""

    def _bool(self, pat, s):
        return search(Serotonin(B), tcompile(Serotonin(B), pat), s) is not None

    def _pos(self, pat, s):
        c = search(Serotonin(B), tcompile(Serotonin(B), pat), s)
        return None if c is None else c[0][0]   # c=(захваты, lastindex); нужна позиция start=caps[0]

    def _run_pattern(self, i):
        pat = PAT[i]
        accepts = 0
        for s in DATA[i]:
            with self.subTest(pattern=NAMES[i], text=s):
                want = re.search(pat, s) is not None
                self.assertEqual(self._bool(pat, s), want)       # дифференциал с re
                if want and i in _POS:                           # позиционные — ещё и позиция
                    self.assertEqual(self._pos(pat, s), re.search(pat, s).start())
                accepts += want
        self.assertTrue(0 < accepts < len(DATA[i]),              # набор не вырожден: есть и да, и нет
                        "%s: вырожденный набор (да=%d из %d)" % (NAMES[i], accepts, len(DATA[i])))

    # отдельный тест на каждый паттерн — чтобы в отчёте было видно поимённо
    def test_email(self):          self._run_pattern(1)
    def test_semver(self):         self._run_pattern(2)
    def test_iso8601(self):        self._run_pattern(3)
    def test_cron(self):           self._run_pattern(4)
    def test_csv_row(self):        self._run_pattern(5)
    def test_csv_split(self):      self._run_pattern(6)
    def test_thousands(self):      self._run_pattern(7)
    def test_roman(self):          self._run_pattern(8)
    def test_port(self):           self._run_pattern(9)
    def test_card_number(self):    self._run_pattern(10)
    def test_uuid(self):           self._run_pattern(11)
    def test_mac(self):            self._run_pattern(12)
    def test_string_literal(self): self._run_pattern(13)
    def test_time(self):           self._run_pattern(14)
    def test_camel_split(self):    self._run_pattern(15)
    def test_domain(self):         self._run_pattern(16)
    def test_access_log(self):     self._run_pattern(17)
    def test_css_color(self):      self._run_pattern(18)
    def test_uri(self):            self._run_pattern(20)


if __name__ == "__main__":
    unittest.main()
