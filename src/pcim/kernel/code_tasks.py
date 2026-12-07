"""Coding problems with hidden tests, for measuring code that is run before it is trusted.

Written for this kernel; not taken from a public benchmark. Each request is precise about the cases a quick
first draft tends to get wrong (touching intervals, rounding halves, a leading "//", quotes inside brackets,
February 29th, unhashable values...), as a careful person's request would be. The hidden tests are never shown
to any model: they score the code a run returns. Each problem carries a reference solution, used only to check
that the hidden tests themselves are right (tests/test_kernel_code.py runs every reference against them).
"""
from __future__ import annotations

T = list[dict]


def _c(*args, expect=None, raises=None) -> dict:
    return {"args": list(args), "raises": raises} if raises else {"args": list(args), "expect": expect}


TASKS: list[dict] = [
    {"id": "merge_intervals", "func": "merge_intervals",
     "request": "Write a Python function merge_intervals(intervals) that takes a list of [start, end] pairs of integers (start <= end, "
                "in any order) and returns the merged list of [start, end] pairs sorted by start. Intervals that overlap, or touch "
                "(one ends exactly where another starts), merge into one. An empty list gives [].",
     "hidden": [_c([[1, 3], [2, 6], [8, 10], [15, 18]], expect=[[1, 6], [8, 10], [15, 18]]), _c([[1, 4], [4, 5]], expect=[[1, 5]]),
                _c([[5, 6], [1, 2]], expect=[[1, 2], [5, 6]]), _c([], expect=[]), _c([[1, 10], [2, 3], [4, 5]], expect=[[1, 10]]),
                _c([[3, 3], [3, 4]], expect=[[3, 4]]), _c([[1, 2], [3, 4]], expect=[[1, 2], [3, 4]]),
                _c([[-5, -1], [-1, 0], [2, 2]], expect=[[-5, 0], [2, 2]])],
     "reference": '''
def merge_intervals(intervals):
    out = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out
'''},
    {"id": "round_money", "func": "round_money",
     "request": "Write a Python function round_money(amount) that takes a decimal number as a string (like \"2.675\" or \"-0.125\") and "
                "returns it rounded to exactly two decimal places, as a string, rounding halves away from zero (\"2.675\" -> \"2.68\", "
                "\"-2.675\" -> \"-2.68\"). Do not use binary floating point for the rounding. The result always has two digits after "
                "the point, and zero is \"0.00\", never \"-0.00\".",
     "hidden": [_c("2.675", expect="2.68"), _c("-2.675", expect="-2.68"), _c("1.005", expect="1.01"), _c("0.125", expect="0.13"),
                _c("10", expect="10.00"), _c("-0.001", expect="0.00"), _c("123.4", expect="123.40"), _c("0.994999", expect="0.99"),
                _c("-0.005", expect="-0.01"), _c("999.995", expect="1000.00")],
     "reference": '''
from decimal import Decimal, ROUND_HALF_UP
def round_money(amount):
    q = Decimal(amount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if q == 0:
        q = abs(q)
    return f"{q:.2f}"
'''},
    {"id": "parse_duration", "func": "parse_duration",
     "request": "Write a Python function parse_duration(text) that converts a duration such as \"1h30m\", \"45s\", \"2h 5m 10s\" or \"90m\" "
                "into a whole number of seconds. The units are h, m and s; each may appear at most once, and they must come in that "
                "order (h before m before s). Spaces between the parts are allowed. Amounts are non-negative whole numbers. Raise "
                "ValueError for anything else: an empty string, an unknown unit, a repeated unit, units out of order, a number with "
                "no unit, or a fractional amount.",
     "hidden": [_c("1h30m", expect=5400), _c("45s", expect=45), _c("2h 5m 10s", expect=7510), _c("90m", expect=5400), _c("0s", expect=0),
                _c("1h 0m", expect=3600), _c("", raises="ValueError"), _c("10", raises="ValueError"), _c("5m1h", raises="ValueError"),
                _c("1h1h", raises="ValueError"), _c("3d", raises="ValueError"), _c("1.5h", raises="ValueError")],
     "reference": '''
import re
def parse_duration(text):
    m = re.fullmatch(r"(?:(\\d+)h)? *(?:(\\d+)m)? *(?:(\\d+)s)?", text)
    if not text.strip() or not m or not any(m.groups()) or text != text.strip():
        raise ValueError(text)
    h, mi, s = (int(g) if g else 0 for g in m.groups())
    return h * 3600 + mi * 60 + s
'''},
    {"id": "roman_to_int", "func": "roman_to_int",
     "request": "Write a Python function roman_to_int(s) that converts a Roman numeral in standard form (I, V, X, L, C, D, M, with the "
                "subtractive pairs IV, IX, XL, XC, CD and CM; values 1 to 3999) to an integer. Raise ValueError if the string is not a "
                "valid numeral in standard form: for example \"IIII\", \"VX\", \"IC\", \"MMMM\", the empty string, or lowercase letters.",
     "hidden": [_c("III", expect=3), _c("MCMXCIV", expect=1994), _c("XLII", expect=42), _c("MMMCMXCIX", expect=3999), _c("IV", expect=4),
                _c("IIII", raises="ValueError"), _c("VX", raises="ValueError"), _c("IC", raises="ValueError"), _c("MMMM", raises="ValueError"),
                _c("", raises="ValueError"), _c("xiv", raises="ValueError"), _c("IIV", raises="ValueError"), _c("VV", raises="ValueError"),
                _c("XM", raises="ValueError")],
     "reference": '''
def _to_roman(n):
    out = []
    for v, s in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
                 (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= v:
            out.append(s)
            n -= v
    return "".join(out)
def roman_to_int(s):
    vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    if not s or any(ch not in vals for ch in s):
        raise ValueError(s)
    total = 0
    for i, ch in enumerate(s):
        v = vals[ch]
        total += -v if i + 1 < len(s) and vals[s[i + 1]] > v else v
    if not 1 <= total <= 3999 or _to_roman(total) != s:
        raise ValueError(s)
    return total
'''},
    {"id": "wrap", "func": "wrap",
     "request": "Write a Python function wrap(text, width) that breaks text into lines of at most width characters and returns them as a "
                "list. Words are separated by any whitespace; a run of whitespace is one break, and no line starts or ends with a space. "
                "Fill each line greedily with as many words as fit, separated by single spaces. A word longer than width is cut into "
                "pieces of width characters (the last piece may be shorter), and each piece is a line of its own. Text with no words "
                "gives []. Raise ValueError if width is less than 1.",
     "hidden": [_c("the quick brown fox", 10, expect=["the quick", "brown fox"]), _c("  hello   world  ", 20, expect=["hello world"]),
                _c("", 5, expect=[]), _c("   ", 5, expect=[]), _c("abcdefghij", 4, expect=["abcd", "efgh", "ij"]),
                _c("a abcdefgh b", 3, expect=["a", "abc", "def", "gh", "b"]), _c("one two", 3, expect=["one", "two"]),
                _c("one two", 7, expect=["one two"]), _c("x", 0, raises="ValueError"), _c("a\nb\tc", 3, expect=["a b", "c"])],
     "reference": '''
def wrap(text, width):
    if width < 1:
        raise ValueError(width)
    lines, cur = [], ""
    for w in text.split():
        if len(w) > width:
            if cur:
                lines.append(cur)
                cur = ""
            lines.extend(w[i:i + width] for i in range(0, len(w), width))
            continue
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= width:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines
'''},
    {"id": "business_days", "func": "business_days",
     "request": "Write a Python function business_days(start, end) that counts the weekdays (Monday to Friday) from start up to, but not "
                "including, end. Both are ISO dates such as \"2024-03-01\". If end is before start, return the negative of the count "
                "from end to start. Ignore public holidays.",
     "hidden": [_c("2024-03-04", "2024-03-11", expect=5), _c("2024-03-01", "2024-03-04", expect=1), _c("2024-03-02", "2024-03-04", expect=0),
                _c("2024-03-04", "2024-03-04", expect=0), _c("2024-03-11", "2024-03-04", expect=-5), _c("2024-02-26", "2024-03-04", expect=5),
                _c("2023-12-29", "2024-01-02", expect=2), _c("2024-01-01", "2025-01-01", expect=262), _c("2024-03-09", "2024-03-02", expect=-5)],
     "reference": '''
from datetime import date, timedelta
def business_days(start, end):
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    if b < a:
        return -business_days(end, start)
    n, d = 0, a
    while d < b:
        n += d.weekday() < 5
        d += timedelta(days=1)
    return n
'''},
    {"id": "normalize_path", "func": "normalize_path",
     "request": "Write a Python function normalize_path(path) that normalizes a POSIX path string: collapse repeated slashes, drop \".\" "
                "segments, and resolve \"..\" against the segment before it. In an absolute path, \"..\" at the root stays at the root "
                "(\"/../a\" -> \"/a\"). In a relative path, leading \"..\" segments that cannot be resolved are kept (\"../a/../..\" -> "
                "\"../..\"). Remove any trailing slash, except for the root itself. An empty result is \".\" for a relative path and \"/\" "
                "for an absolute one. A leading \"//\" is not special: \"//a\" -> \"/a\".",
     "hidden": [_c("/a/./b/../c/", expect="/a/c"), _c("//a//b", expect="/a/b"), _c("/../a", expect="/a"), _c("../a/../..", expect="../.."),
                _c("a/b/../../..", expect=".."), _c("", expect="."), _c("./", expect="."), _c("/", expect="/"), _c("/..", expect="/"),
                _c("a/./b/.", expect="a/b")],
     "reference": '''
def normalize_path(path):
    absolute = path.startswith("/")
    out = []
    for seg in path.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if out and out[-1] != "..":
                out.pop()
            elif not absolute:
                out.append("..")
            continue
        out.append(seg)
    s = "/".join(out)
    return ("/" + s) if absolute else (s or ".")
'''},
    {"id": "luhn_valid", "func": "luhn_valid",
     "request": "Write a Python function luhn_valid(number) that checks a card or account number, given as a string, with the Luhn "
                "checksum and returns True or False. Spaces anywhere are ignored. Return False (do not raise) if, after removing the "
                "spaces, the string is shorter than 2 characters or contains anything other than the ASCII digits 0-9.",
     "hidden": [_c("4539 3195 0343 6467", expect=True), _c("8273 1232 7352 0569", expect=False), _c("0", expect=False), _c(" 0 0 ", expect=True),
                _c("059a", expect=False), _c("059", expect=True), _c("79927398713", expect=True), _c("79927398710", expect=False),
                _c("", expect=False), _c("١٢٣", expect=False), _c("0000 0000 0000 0000", expect=True)],
     "reference": '''
def luhn_valid(number):
    s = number.replace(" ", "")
    if len(s) < 2 or any(ch not in "0123456789" for ch in s):
        return False
    total = 0
    for i, ch in enumerate(reversed(s)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
    return total % 10 == 0
'''},
    {"id": "top_words", "func": "top_words",
     "request": "Write a Python function top_words(text, k) that returns the k most frequent words in text, as a list of [word, count] "
                "pairs. A word is a run of the letters a-z, read case-insensitively and returned in lowercase; an apostrophe between "
                "two letters is part of the word (\"don't\" is one word), but leading or trailing apostrophes are not. Order by count, "
                "highest first, then alphabetically. With fewer than k distinct words, return them all.",
     "hidden": [_c("The cat and the hat. THE END", 2, expect=[["the", 3], ["and", 1]]), _c("don't stop, don't", 1, expect=[["don't", 2]]),
                _c("'quoted' words 'quoted'", 2, expect=[["quoted", 2], ["words", 1]]), _c("", 3, expect=[]),
                _c("a b c", 5, expect=[["a", 1], ["b", 1], ["c", 1]]), _c("it's its it's", 2, expect=[["it's", 2], ["its", 1]]),
                _c("hello-world hello", 1, expect=[["hello", 2]]), _c("x x y y z", 2, expect=[["x", 2], ["y", 2]]),
                _c("rock'n'roll rock", 2, expect=[["rock", 1], ["rock'n'roll", 1]])],
     "reference": '''
import re
from collections import Counter
def top_words(text, k):
    c = Counter(re.findall(r"[a-z]+(?:'[a-z]+)*", text.lower()))
    return [[w, n] for w, n in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:k]]
'''},
    {"id": "spiral", "func": "spiral",
     "request": "Write a Python function spiral(matrix) that returns the elements of a rectangular matrix (a list of rows of equal "
                "length) in clockwise spiral order, starting at the top-left corner. An empty matrix, [] or [[]], gives [].",
     "hidden": [_c([[1, 2, 3], [4, 5, 6], [7, 8, 9]], expect=[1, 2, 3, 6, 9, 8, 7, 4, 5]), _c([[1, 2, 3, 4]], expect=[1, 2, 3, 4]),
                _c([[1], [2], [3]], expect=[1, 2, 3]), _c([], expect=[]), _c([[]], expect=[]), _c([[1, 2], [3, 4], [5, 6]], expect=[1, 2, 4, 6, 5, 3]),
                _c([[1, 2, 3], [4, 5, 6]], expect=[1, 2, 3, 6, 5, 4]),
                _c([[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12]], expect=[1, 2, 3, 4, 8, 12, 11, 10, 9, 5, 6, 7])],
     "reference": '''
def spiral(matrix):
    out = []
    m = [list(r) for r in matrix if r]
    while m:
        out += m.pop(0)
        m = [list(r) for r in zip(*m)][::-1] if m else []
        m = [r for r in m if r]
    return out
'''},
    {"id": "compare_versions", "func": "compare_versions",
     "request": "Write a Python function compare_versions(a, b) for dotted version strings such as \"1.10\" or \"2.0.1\". Compare the "
                "parts as integers from left to right; a missing part counts as 0, so \"1.0\" equals \"1\", and leading zeros do not "
                "matter (\"1.01\" equals \"1.1\"). Return -1 if a is lower, 0 if they are equal, and 1 if a is higher.",
     "hidden": [_c("1.10", "1.9", expect=1), _c("1.0", "1", expect=0), _c("1.0.1", "1", expect=1), _c("0.9", "1.0", expect=-1),
                _c("1.01", "1.1", expect=0), _c("2", "10", expect=-1), _c("1.2.3", "1.2.3.0.0", expect=0), _c("3.0.0", "2.99.99", expect=1)],
     "reference": '''
def compare_versions(a, b):
    x, y = [int(p) for p in a.split(".")], [int(p) for p in b.split(".")]
    n = max(len(x), len(y))
    x, y = x + [0] * (n - len(x)), y + [0] * (n - len(y))
    return (x > y) - (x < y)
'''},
    {"id": "balanced", "func": "balanced",
     "request": "Write a Python function balanced(s) that returns True if the brackets (), [] and {} in s are balanced and properly "
                "nested, ignoring any brackets inside single- or double-quoted strings. Inside a quoted string a backslash escapes the "
                "next character, so \\\" does not end a double-quoted string. A quote that is never closed makes the result False.",
     "hidden": [_c("(a[b]{c})", expect=True), _c("(]", expect=False), _c('print(")")', expect=True), _c("'(' + x", expect=True),
                _c('"\\")"', expect=True), _c('("abc)', expect=False), _c("{[()()]}", expect=True), _c("", expect=True),
                _c("'it''s'", expect=True), _c("([)]", expect=False), _c('"don\'t" (x', expect=False), _c("'a\\'(' )", expect=False)],
     "reference": '''
def balanced(s):
    pairs, stack, quote, i = {")": "(", "]": "[", "}": "{"}, [], None, 0
    while i < len(s):
        ch = s[i]
        if quote:
            if ch == "\\\\":
                i += 1
            elif ch == quote:
                quote = None
        elif ch in "'\\"":
            quote = ch
        elif ch in "([{":
            stack.append(ch)
        elif ch in ")]}":
            if not stack or stack.pop() != pairs[ch]:
                return False
        i += 1
    return not stack and quote is None
'''},
    {"id": "running_medians", "func": "running_medians",
     "request": "Write a Python function running_medians(nums) that returns a list whose i-th element is the median of nums[0], ..., "
                "nums[i]. For an even count the median is the mean of the two middle values. Return floats: [1, 3] gives [1.0, 2.0].",
     "hidden": [_c([1, 3], expect=[1.0, 2.0]), _c([5, 15, 1, 3], expect=[5.0, 10.0, 5.0, 4.0]), _c([], expect=[]), _c([2, 2, 2], expect=[2.0, 2.0, 2.0]),
                _c([-1, -2, -3, -4], expect=[-1.0, -1.5, -2.0, -2.5]), _c([1, 2, 3, 4, 5, 6], expect=[1.0, 1.5, 2.0, 2.5, 3.0, 3.5])],
     "reference": '''
import bisect
def running_medians(nums):
    s, out = [], []
    for x in nums:
        bisect.insort(s, x)
        n = len(s)
        out.append(float(s[n // 2]) if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2)
    return out
'''},
    {"id": "nth_weekday", "func": "nth_weekday",
     "request": "Write a Python function nth_weekday(year, month, weekday, n) that returns the date of the n-th given weekday of a month "
                "as an ISO string such as \"2024-11-28\". weekday is 0 for Monday through 6 for Sunday. n counts from 1; n = -1 means "
                "the last such weekday of the month. Return None if the month has no n-th such weekday.",
     "hidden": [_c(2024, 11, 3, 4, expect="2024-11-28"), _c(2024, 5, 0, -1, expect="2024-05-27"), _c(2024, 2, 3, 5, expect="2024-02-29"),
                _c(2023, 2, 3, 5, expect=None), _c(2024, 9, 0, 1, expect="2024-09-02"), _c(2024, 12, 1, -1, expect="2024-12-31"),
                _c(2024, 6, 6, 1, expect="2024-06-02"), _c(2025, 3, 4, 5, expect=None)],
     "reference": '''
import calendar
from datetime import date
def nth_weekday(year, month, weekday, n):
    days = [d for d in range(1, calendar.monthrange(year, month)[1] + 1) if date(year, month, d).weekday() == weekday]
    if n == -1:
        return date(year, month, days[-1]).isoformat()
    return date(year, month, days[n - 1]).isoformat() if 1 <= n <= len(days) else None
'''},
    {"id": "dedupe_keep_last", "func": "dedupe_keep_last",
     "request": "Write a Python function dedupe_keep_last(items) that removes duplicates from a list, keeping the last occurrence of each "
                "value, and returns the remaining values in the order of those last occurrences: [1, 2, 1, 3, 2] gives [1, 3, 2]. Values "
                "may be unhashable, such as lists.",
     "hidden": [_c([1, 2, 1, 3, 2], expect=[1, 3, 2]), _c([], expect=[]), _c(["a", "b", "a"], expect=["b", "a"]), _c([1, 1, 1], expect=[1]),
                _c([3, 2, 1], expect=[3, 2, 1]), _c([1, 2, 3, 1, 2, 3], expect=[1, 2, 3]), _c([5, 4, 5, 4, 5], expect=[4, 5]),
                _c([[1], [2], [1]], expect=[[2], [1]])],
     "reference": '''
def dedupe_keep_last(items):
    out = []
    for i, x in enumerate(items):
        if not any(x == y for y in items[i + 1:]):
            out.append(x)
    return out
'''},
    {"id": "number_to_words", "func": "number_to_words",
     "request": "Write a Python function number_to_words(n) that spells out an integer from -999999 to 999999 in English, in lowercase: "
                "0 is \"zero\"; numbers from 21 to 99 that are not multiples of ten take a hyphen (\"forty-two\"); use \"hundred\" and "
                "\"thousand\" with no \"and\"; negative numbers start with \"minus\". For example 115 is \"one hundred fifteen\", 1005 is "
                "\"one thousand five\" and -42 is \"minus forty-two\". Raise ValueError outside that range.",
     "hidden": [_c(0, expect="zero"), _c(7, expect="seven"), _c(13, expect="thirteen"), _c(42, expect="forty-two"), _c(100, expect="one hundred"),
                _c(115, expect="one hundred fifteen"), _c(1005, expect="one thousand five"),
                _c(12345, expect="twelve thousand three hundred forty-five"),
                _c(999999, expect="nine hundred ninety-nine thousand nine hundred ninety-nine"), _c(-42, expect="minus forty-two"),
                _c(1000000, raises="ValueError"), _c(90, expect="ninety"), _c(100000, expect="one hundred thousand"), _c(20, expect="twenty")],
     "reference": '''
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
def _below_thousand(n):
    parts = []
    if n >= 100:
        parts.append(ONES[n // 100] + " hundred")
        n %= 100
    if n >= 20:
        parts.append(TENS[n // 10] + ("-" + ONES[n % 10] if n % 10 else ""))
    elif n:
        parts.append(ONES[n])
    return " ".join(parts)
def number_to_words(n):
    if not -999999 <= n <= 999999:
        raise ValueError(n)
    if n == 0:
        return "zero"
    if n < 0:
        return "minus " + number_to_words(-n)
    hi, lo = divmod(n, 1000)
    parts = ([_below_thousand(hi) + " thousand"] if hi else []) + ([_below_thousand(lo)] if lo else [])
    return " ".join(parts)
'''},
    {"id": "rle_decode", "func": "rle_decode",
     "request": "Write a Python function rle_decode(s) that expands a run-length encoded string. A run is an optional decimal count "
                "followed by one letter: \"3a2b\" gives \"aaabb\", \"a3b\" gives \"abbb\", and \"12z\" gives twelve z's. A count of 0 is "
                "allowed and produces nothing. Raise ValueError if the string ends with a count, or contains anything other than ASCII "
                "letters and digits.",
     "hidden": [_c("3a2b", expect="aaabb"), _c("a3b", expect="abbb"), _c("12z", expect="z" * 12), _c("", expect=""), _c("0a1b", expect="b"),
                _c("ab", expect="ab"), _c("3", raises="ValueError"), _c("2a-", raises="ValueError"), _c("a 3b", raises="ValueError"),
                _c("10A", expect="A" * 10)],
     "reference": '''
import re
def rle_decode(s):
    if not re.fullmatch(r"(?:[0-9]*[A-Za-z])*", s):
        raise ValueError(s)
    return "".join(ch * (int(n) if n else 1) for n, ch in re.findall(r"([0-9]*)([A-Za-z])", s))
'''},
    {"id": "in_network", "func": "in_network",
     "request": "Write a Python function in_network(ip, cidr) that returns whether an IPv4 address (a dotted quad such as \"10.1.2.3\") "
                "lies in a CIDR block such as \"10.0.0.0/8\". The block's address may have host bits set: \"10.9.9.9/8\" means "
                "10.0.0.0/8. Prefix lengths 0 to 32 are valid. Raise ValueError for a malformed address or block.",
     "hidden": [_c("10.1.2.3", "10.0.0.0/8", expect=True), _c("11.0.0.1", "10.0.0.0/8", expect=False), _c("1.2.3.4", "0.0.0.0/0", expect=True),
                _c("192.168.1.1", "192.168.1.1/32", expect=True), _c("192.168.1.2", "192.168.1.1/32", expect=False),
                _c("10.1.2.3", "10.9.9.9/8", expect=True), _c("256.1.1.1", "10.0.0.0/8", raises="ValueError"),
                _c("10.0.0.1", "10.0.0.0/33", raises="ValueError"), _c("172.16.5.4", "172.16.0.0/12", expect=True),
                _c("172.32.0.1", "172.16.0.0/12", expect=False)],
     "reference": '''
import ipaddress
def in_network(ip, cidr):
    if "/" not in cidr:
        raise ValueError(cidr)
    return ipaddress.IPv4Address(ip) in ipaddress.IPv4Network(cidr, strict=False)
'''},
    {"id": "percentile", "func": "percentile",
     "request": "Write a Python function percentile(values, p) that returns the p-th percentile (0 <= p <= 100) of a non-empty list of "
                "numbers by linear interpolation: sort the values, take the rank r = p / 100 * (n - 1), and interpolate between the values "
                "at floor(r) and ceil(r). Return a float. Raise ValueError for an empty list or a p outside 0 to 100.",
     "hidden": [_c([1, 2, 3, 4], 50, expect=2.5), _c([10], 90, expect=10.0), _c([3, 1, 2], 0, expect=1.0), _c([3, 1, 2], 100, expect=3.0),
                _c([1, 2, 3, 4, 5], 90, expect=4.6), _c([], 50, raises="ValueError"), _c([1, 2], 101, raises="ValueError"),
                _c([-5, 5], 25, expect=-2.5), _c([1, 1, 2, 3], 75, expect=2.25)],
     "reference": '''
import math
def percentile(values, p):
    if not values or not 0 <= p <= 100:
        raise ValueError((values, p))
    s = sorted(values)
    r = p / 100 * (len(s) - 1)
    lo, hi = math.floor(r), math.ceil(r)
    return float(s[lo] + (s[hi] - s[lo]) * (r - lo))
'''},
    {"id": "split_csv_line", "func": "split_csv_line",
     "request": "Write a Python function split_csv_line(line) that splits one line of CSV into a list of field strings. Fields are "
                "separated by commas. A field may be enclosed in double quotes; then it may contain commas, and a doubled quote (\"\") "
                "inside it stands for one quote character. Unquoted fields are kept exactly as written, spaces included. An empty line "
                "is one empty field: [\"\"].",
     "hidden": [_c("a,b,c", expect=["a", "b", "c"]), _c('"a,b",c', expect=["a,b", "c"]), _c('"say ""hi""",x', expect=['say "hi"', "x"]),
                _c("", expect=[""]), _c(",,", expect=["", "", ""]), _c(" a , b ", expect=[" a ", " b "]), _c('""', expect=[""]),
                _c('a,"",b', expect=["a", "", "b"]), _c('x,"y"', expect=["x", "y"])],
     "reference": '''
def split_csv_line(line):
    fields, cur, i, quoted = [], [], 0, False
    while i < len(line):
        ch = line[i]
        if quoted:
            if ch == '"' and i + 1 < len(line) and line[i + 1] == '"':
                cur.append('"')
                i += 1
            elif ch == '"':
                quoted = False
            else:
                cur.append(ch)
        elif ch == '"' and not cur:
            quoted = True
        elif ch == ",":
            fields.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    fields.append("".join(cur))
    return fields
'''},
    {"id": "next_palindrome", "func": "next_palindrome",
     "request": "Write a Python function next_palindrome(n) that returns the smallest palindromic integer strictly greater than the "
                "non-negative integer n, in base 10. n can be as large as 10**18, so the function must not simply count upwards.",
     "hidden": [_c(0, expect=1), _c(9, expect=11), _c(10, expect=11), _c(99, expect=101), _c(808, expect=818), _c(1991, expect=2002),
                _c(12921, expect=13031), _c(999, expect=1001), _c(123456, expect=124421),
                _c(10 ** 17 + 2, expect=100000001100000001), _c(999999999999999999, expect=1000000000000000001)],
     "reference": '''
def next_palindrome(n):
    s = str(n + 1)
    k = len(s)
    half = s[: (k + 1) // 2]
    cand = int(half + half[: k // 2][::-1])
    if cand >= n + 1:
        return cand
    half = str(int(half) + 1)
    if len(half) > (k + 1) // 2:
        return 10 ** k + 1
    return int(half + half[: k // 2][::-1])
'''},
    {"id": "age_on", "func": "age_on",
     "request": "Write a Python function age_on(birth, on) that returns a person's age in whole years on the date on, given ISO dates "
                "such as \"1990-06-15\". Someone born on February 29 has their birthday on March 1 in years that are not leap years. "
                "Raise ValueError if on is before birth.",
     "hidden": [_c("2000-02-29", "2001-02-28", expect=0), _c("2000-02-29", "2001-03-01", expect=1), _c("2000-02-29", "2004-02-29", expect=4),
                _c("1990-06-15", "2024-06-14", expect=33), _c("1990-06-15", "2024-06-15", expect=34), _c("2024-01-01", "2024-01-01", expect=0),
                _c("2024-01-02", "2024-01-01", raises="ValueError"), _c("1999-12-31", "2000-01-01", expect=0),
                _c("2000-02-29", "2003-02-28", expect=2)],
     "reference": '''
import calendar
from datetime import date
def age_on(birth, on):
    b, d = date.fromisoformat(birth), date.fromisoformat(on)
    if d < b:
        raise ValueError((birth, on))
    years = d.year - b.year
    bm, bd = (b.month, b.day) if not (b.month == 2 and b.day == 29 and not calendar.isleap(d.year)) else (3, 1)
    return years - ((d.month, d.day) < (bm, bd))
'''},
    {"id": "title_case", "func": "title_case",
     "request": "Write a Python function title_case(text) that capitalises each word (first letter upper case, the rest lower case). "
                "Words are separated by single spaces. These small words stay entirely lower case unless they are the first or the last "
                "word: a, an, the, and, but, or, for, of, in, on, at, to, by. An apostrophe is part of its word, so \"don't\" becomes "
                "\"Don't\".",
     "hidden": [_c("the lord of the rings", expect="The Lord of the Rings"), _c("a tale of two cities", expect="A Tale of Two Cities"),
                _c("what are you looking at", expect="What Are You Looking At"), _c("don't STOP me now", expect="Don't Stop Me Now"),
                _c("", expect=""), _c("of", expect="Of"), _c("it's a dog's life", expect="It's a Dog's Life"), _c("THE END", expect="The End"),
                _c("harry potter and the order of the phoenix", expect="Harry Potter and the Order of the Phoenix")],
     "reference": '''
SMALL = {"a", "an", "the", "and", "but", "or", "for", "of", "in", "on", "at", "to", "by"}
def title_case(text):
    words = text.split(" ")
    out = []
    for i, w in enumerate(words):
        lw = w.lower()
        out.append(lw if lw in SMALL and 0 < i < len(words) - 1 else lw[:1].upper() + lw[1:])
    return " ".join(out)
'''},
    {"id": "flatten", "func": "flatten",
     "request": "Write a Python function flatten(data) that flattens nested dictionaries and lists into one dictionary whose keys are "
                "paths joined with dots: dictionary keys as they are, list positions as numbers. For example {\"a\": {\"b\": 1}, \"c\": "
                "[5, {\"d\": 2}]} gives {\"a.b\": 1, \"c.0\": 5, \"c.1.d\": 2}. An empty dictionary or list inside the data is kept as the "
                "value at its path; an empty dictionary at the top gives {}.",
     "hidden": [_c({"a": {"b": 1}, "c": [5, {"d": 2}]}, expect={"a.b": 1, "c.0": 5, "c.1.d": 2}), _c({}, expect={}), _c({"a": {}}, expect={"a": {}}),
                _c({"a": []}, expect={"a": []}), _c({"x": [[1, 2], [3]]}, expect={"x.0.0": 1, "x.0.1": 2, "x.1.0": 3}),
                _c({"k": None}, expect={"k": None}), _c({"a": {"b": {"c": {"d": "deep"}}}}, expect={"a.b.c.d": "deep"}),
                _c({"a": 1, "b": [None, True]}, expect={"a": 1, "b.0": None, "b.1": True})],
     "reference": '''
def flatten(data):
    out = {}
    def walk(x, path):
        items = list(x.items()) if isinstance(x, dict) else list(enumerate(x)) if isinstance(x, list) else None
        if items is None or (not items and path):
            out[path] = x
            return
        for k, v in items:
            walk(v, f"{path}.{k}" if path else str(k))
    walk(data, "")
    return out
'''},
]


# A harder set: many interacting rules per problem, where a first draft has more places to slip.
HARD: list[dict] = [
    {"id": "evaluate", "func": "evaluate",
     "request": "Write a Python function evaluate(expr) that evaluates an arithmetic expression string without using eval, exec or "
                "compile, following Python's own rules: whole numbers, + - * / // % and **, parentheses, unary minus and plus, and "
                "spaces anywhere. ** binds tighter than a unary minus on its left (-2**2 is -4) and groups from the right (2**3**2 is "
                "512); / always gives a float; // and % round towards negative infinity, as in Python. Raise ValueError for a "
                "malformed expression and ZeroDivisionError for division by zero.",
     "hidden": [_c("1 + 2 * 3", expect=7), _c("-2**2", expect=-4), _c("(-2)**2", expect=4), _c("2**3**2", expect=512), _c("2**-1", expect=0.5),
                _c("-7 // 2", expect=-4), _c("7 % -3", expect=-2), _c("10 / 4", expect=2.5), _c("--3", expect=3), _c("2 * -3", expect=-6),
                _c("2 ** 2 ** -1", expect=2 ** 0.5), _c("(1 + 2", raises="ValueError"), _c("3 +", raises="ValueError"),
                _c("1 / 0", raises="ZeroDivisionError"), _c("4 // (2 - 2)", raises="ZeroDivisionError")],
     "reference": r'''
import re
def evaluate(expr):
    toks = re.findall(r"\s*(\d+|\*\*|//|[-+*/%()]|\S)", expr)
    if "".join(toks).replace(" ", "") != expr.replace(" ", "") or not toks:
        raise ValueError(expr)
    pos = [0]
    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else None
    def take():
        t = peek()
        if t is None:
            raise ValueError("unexpected end")
        pos[0] += 1
        return t
    def expr_():
        v = term()
        while peek() in ("+", "-"):
            op = take()
            r = term()
            v = v + r if op == "+" else v - r
        return v
    def term():
        v = factor()
        while peek() in ("*", "/", "//", "%"):
            op = take()
            r = factor()
            v = v * r if op == "*" else v / r if op == "/" else v // r if op == "//" else v % r
        return v
    def factor():
        if peek() in ("+", "-"):
            op = take()
            v = factor()
            return v if op == "+" else -v
        return power()
    def power():
        v = atom()
        if peek() == "**":
            take()
            return v ** factor()
        return v
    def atom():
        t = take()
        if t.isdigit():
            return int(t)
        if t == "(":
            v = expr_()
            if take() != ")":
                raise ValueError("expected )")
            return v
        raise ValueError(t)
    v = expr_()
    if peek() is not None:
        raise ValueError(peek())
    return v
'''},
    {"id": "split_money", "func": "split_money",
     "request": "Write a Python function split_money(total, weights) that splits a non-negative whole number of cents into len(weights) "
                "whole-cent parts in proportion to weights (non-negative numbers, not all zero), so that the parts add up to total "
                "exactly. Give each part the floor of its exact share; then hand out the cents still left over one at a time to the "
                "parts with the largest fractional remainders, breaking ties by the earlier position. Return the list of parts. Raise "
                "ValueError for a negative total, a negative weight, an empty list, or weights that are all zero.",
     "hidden": [_c(100, [1, 1, 1], expect=[34, 33, 33]), _c(100, [1, 2], expect=[33, 67]), _c(5, [1, 1, 1, 1], expect=[2, 1, 1, 1]),
                _c(0, [1, 2], expect=[0, 0]), _c(10, [0, 1], expect=[0, 10]), _c(7, [2, 2, 3], expect=[2, 2, 3]), _c(1, [1, 1], expect=[1, 0]),
                _c(101, [3, 3, 3], expect=[34, 34, 33]), _c(100, [0.5, 0.25, 0.25], expect=[50, 25, 25]), _c(10, [1, 1, 1], expect=[4, 3, 3]),
                _c(10, [0, 0], raises="ValueError"), _c(-1, [1], raises="ValueError"), _c(10, [1, -1], raises="ValueError"),
                _c(10, [], raises="ValueError")],
     "reference": r'''
from fractions import Fraction
import math
def split_money(total, weights):
    if total < 0 or not weights or any(w < 0 for w in weights) or sum(weights) == 0:
        raise ValueError((total, weights))
    ws = [Fraction(w) for w in weights]
    shares = [Fraction(total) * w / sum(ws) for w in ws]
    parts = [math.floor(s) for s in shares]
    left = total - sum(parts)
    order = sorted(range(len(ws)), key=lambda i: (-(shares[i] - parts[i]), i))
    for i in order[:left]:
        parts[i] += 1
    return parts
'''},
    {"id": "parse_query", "func": "parse_query",
     "request": "Write a Python function parse_query(qs) that parses a URL query string such as \"a=1&b=two&a=3\" into a dictionary "
                "mapping each key to the list of its values, in order. Pairs are separated by &; empty pairs are skipped; a pair "
                "without = has the value \"\". Decode + as a space and %XX escapes as UTF-8, in keys and values. A leading ? is ignored.",
     "hidden": [_c("a=1&b=two&a=3", expect={"a": ["1", "3"], "b": ["two"]}), _c("?x=1", expect={"x": ["1"]}),
                _c("flag&k=", expect={"flag": [""], "k": [""]}), _c("a=1&&b=2&", expect={"a": ["1"], "b": ["2"]}), _c("", expect={}),
                _c("q=hello+world", expect={"q": ["hello world"]}), _c("name=Jos%C3%A9", expect={"name": ["José"]}),
                _c("a%20b=c%26d", expect={"a b": ["c&d"]}), _c("k=a=b", expect={"k": ["a=b"]}), _c("=v", expect={"": ["v"]})],
     "reference": r'''
from urllib.parse import unquote_plus
def parse_query(qs):
    if qs.startswith("?"):
        qs = qs[1:]
    out = {}
    for pair in qs.split("&"):
        if not pair:
            continue
        k, _, v = pair.partition("=")
        out.setdefault(unquote_plus(k), []).append(unquote_plus(v))
    return out
'''},
    {"id": "expand_ranges", "func": "expand_ranges",
     "request": "Write a Python function expand_ranges(spec) that expands integers and inclusive ranges separated by commas, such as "
                "\"1-3,5,7-9\", into a sorted list without duplicates. Numbers may be negative, so \"-3--1\" is the range from -3 to -1 "
                "and \"-2-2\" the range from -2 to 2. Spaces around an item are allowed. Raise ValueError for an empty item, a "
                "malformed item, or a range whose start is greater than its end.",
     "hidden": [_c("1-3,5,7-9", expect=[1, 2, 3, 5, 7, 8, 9]), _c("-3--1", expect=[-3, -2, -1]), _c("-2-2", expect=[-2, -1, 0, 1, 2]),
                _c(" 4 , 1-2 ", expect=[1, 2, 4]), _c("5,1-3,2", expect=[1, 2, 3, 5]), _c("7", expect=[7]), _c("-5", expect=[-5]),
                _c("3-1", raises="ValueError"), _c("1,,2", raises="ValueError"), _c("a-b", raises="ValueError"), _c("", raises="ValueError"),
                _c("1-2-3", raises="ValueError")],
     "reference": r'''
import re
def expand_ranges(spec):
    out = set()
    for item in spec.split(","):
        m = re.fullmatch(r"\s*(-?\d+)\s*(?:-\s*(-?\d+))?\s*", item)
        if not m:
            raise ValueError(item)
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) is not None else a
        if a > b:
            raise ValueError(item)
        out.update(range(a, b + 1))
    return sorted(out)
'''},
    {"id": "to_snake", "func": "to_snake",
     "request": "Write a Python function to_snake(name) that converts a camelCase or PascalCase identifier to snake_case. A run of "
                "capitals is an acronym and stays one word: \"HTTPServerError\" becomes \"http_server_error\" and \"getHTTPResponse\" "
                "becomes \"get_http_response\". Digits stay with the word before them: \"version2Update\" becomes \"version2_update\". "
                "Existing underscores are kept but never doubled, and the result is all lower case.",
     "hidden": [_c("HTTPServerError", expect="http_server_error"), _c("getHTTPResponse", expect="get_http_response"),
                _c("version2Update", expect="version2_update"), _c("camelCase", expect="camel_case"), _c("ABC", expect="abc"),
                _c("already_snake", expect="already_snake"), _c("Simple", expect="simple"), _c("XMLHttpRequest", expect="xml_http_request"),
                _c("get_HTTPResponse", expect="get_http_response"), _c("a", expect="a"), _c("IOError", expect="io_error"), _c("getX", expect="get_x")],
     "reference": r'''
import re
def to_snake(name):
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    s = re.sub(r"([a-z\d])([A-Z])", r"\1_\2", s)
    return re.sub(r"_+", "_", s).lower()
'''},
    {"id": "business_minutes", "func": "business_minutes",
     "request": "Write a Python function business_minutes(start, end) that returns how many minutes between two ISO datetimes without "
                "time zones (such as \"2024-03-01T16:30\") fall within business hours: Monday to Friday, 09:00 to 17:00. Time outside "
                "those hours does not count. If end is not after start, return 0.",
     "hidden": [_c("2024-03-01T16:00", "2024-03-04T10:00", expect=120), _c("2024-03-04T08:00", "2024-03-04T18:00", expect=480),
                _c("2024-03-02T10:00", "2024-03-03T15:00", expect=0), _c("2024-03-04T12:00", "2024-03-04T12:00", expect=0),
                _c("2024-03-05T10:00", "2024-03-04T10:00", expect=0), _c("2024-03-04T09:30", "2024-03-04T09:45", expect=15),
                _c("2024-03-04T17:00", "2024-03-05T09:00", expect=0), _c("2024-03-01T12:00", "2024-03-08T12:00", expect=2400),
                _c("2024-03-04T16:59", "2024-03-04T17:01", expect=1), _c("2024-02-28T16:00", "2024-03-01T10:00", expect=600)],
     "reference": r'''
from datetime import datetime, timedelta, time
def business_minutes(start, end):
    a, b = datetime.fromisoformat(start), datetime.fromisoformat(end)
    total, day = 0, a.date()
    while day <= b.date():
        if day.weekday() < 5:
            lo = max(a, datetime.combine(day, time(9)))
            hi = min(b, datetime.combine(day, time(17)))
            if hi > lo:
                total += (hi - lo) // timedelta(minutes=1)
        day += timedelta(days=1)
    return total
'''},
    {"id": "iso_duration", "func": "iso_duration",
     "request": "Write a Python function iso_duration(text) that converts an ISO 8601 duration made of weeks, days, hours, minutes and "
                "seconds into whole seconds: \"P2W\", \"P1DT2H\", \"PT1H30M\", \"PT45S\". Before the T only W and D may appear, in that "
                "order; after it H, M and S, in that order; each at most once, with whole-number amounts. M after the T means minutes. "
                "Months and years are not supported, so an M or a Y before the T raises ValueError. Raise ValueError too for anything "
                "else malformed: no leading P, nothing after the P, a T with nothing after it, or units out of order.",
     "hidden": [_c("PT1H30M", expect=5400), _c("P1DT1S", expect=86401), _c("P2W", expect=1209600), _c("PT0S", expect=0), _c("PT1M", expect=60),
                _c("P1W2D", expect=777600), _c("P3D", expect=259200), _c("P1M", raises="ValueError"), _c("P1Y", raises="ValueError"),
                _c("P", raises="ValueError"), _c("PT", raises="ValueError"), _c("P1DT", raises="ValueError"), _c("PT30M1H", raises="ValueError"),
                _c("1D", raises="ValueError")],
     "reference": r'''
import re
def iso_duration(text):
    m = re.fullmatch(r"P(?:(\d+)W)?(?:(\d+)D)?(T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", text)
    if not m or text == "P" or (m.group(3) is not None and m.group(3) == "T"):
        raise ValueError(text)
    w, d, _, h, mi, s = m.groups()
    n = lambda g: int(g) if g else 0
    return n(w) * 604800 + n(d) * 86400 + n(h) * 3600 + n(mi) * 60 + n(s)
'''},
    {"id": "natural_sort", "func": "natural_sort",
     "request": "Write a Python function natural_sort(items) that returns a new list of the strings in natural order: runs of digits "
                "compare by their numeric value, so \"file2\" comes before \"file10\"; everything else compares case-insensitively; "
                "at the same position a run of digits comes before other characters. Strings that compare equal this way (\"x01\" and "
                "\"x1\", or \"a\" and \"A\") keep their original order.",
     "hidden": [_c(["file10.txt", "file2.txt", "File1.txt"], expect=["File1.txt", "file2.txt", "file10.txt"]),
                _c(["x01", "x1", "x001"], expect=["x01", "x1", "x001"]), _c(["b", "A", "a", "B"], expect=["A", "a", "b", "B"]),
                _c(["a10b2", "a10b10", "a9b99"], expect=["a9b99", "a10b2", "a10b10"]), _c([], expect=[]), _c(["10", "9", "1"], expect=["1", "9", "10"]),
                _c(["img12", "img10", "IMG2", "img1"], expect=["img1", "IMG2", "img10", "img12"]), _c(["a", "a0", "a1"], expect=["a", "a0", "a1"]),
                _c(["b1", "1b", "a"], expect=["1b", "a", "b1"])],
     "reference": r'''
import re
def natural_sort(items):
    key = lambda s: [(0, int(t), "") if t.isdigit() else (1, 0, t.casefold()) for t in re.findall(r"\d+|\D+", s)]
    return sorted(items, key=key)
'''},
    {"id": "semver_compare", "func": "semver_compare",
     "request": "Write a Python function semver_compare(a, b) that compares two Semantic Versioning 2.0.0 strings and returns -1, 0 or 1. "
                "Compare major, minor and patch numerically. A version with a pre-release (\"1.0.0-alpha\") is lower than the same "
                "version without one. Pre-releases compare identifier by identifier, split on dots: identifiers of digits only compare "
                "numerically, others compare as ASCII text, a numeric identifier is lower than a non-numeric one, and when all the "
                "shared identifiers are equal the one with fewer identifiers is lower. Build metadata after a + is ignored.",
     "hidden": [_c("1.0.0-alpha", "1.0.0-alpha.1", expect=-1), _c("1.0.0-alpha.1", "1.0.0-alpha.beta", expect=-1),
                _c("1.0.0-alpha.beta", "1.0.0-beta", expect=-1), _c("1.0.0-beta.2", "1.0.0-beta.11", expect=-1), _c("1.0.0-rc.1", "1.0.0", expect=-1),
                _c("1.0.0+build.5", "1.0.0+build.7", expect=0), _c("2.0.0", "1.99.99", expect=1), _c("1.10.0", "1.9.0", expect=1),
                _c("1.0.0-Alpha", "1.0.0-alpha", expect=-1), _c("1.0.0", "1.0.0", expect=0), _c("1.0.0-1", "1.0.0-a", expect=-1),
                _c("1.0.0-beta.11", "1.0.0-beta.2", expect=1)],
     "reference": r'''
def semver_compare(a, b):
    def parse(v):
        v = v.split("+", 1)[0]
        core, _, pre = v.partition("-")
        return [int(x) for x in core.split(".")], (pre.split(".") if pre else [])
    (ca, pa), (cb, pb) = parse(a), parse(b)
    if ca != cb:
        return -1 if ca < cb else 1
    if not pa or not pb:
        return 0 if pa == pb else (1 if not pa else -1)
    for x, y in zip(pa, pb):
        if x == y:
            continue
        if x.isdigit() and y.isdigit():
            return -1 if int(x) < int(y) else 1
        if x.isdigit() != y.isdigit():
            return -1 if x.isdigit() else 1
        return -1 if x < y else 1
    return (len(pa) > len(pb)) - (len(pa) < len(pb))
'''},
    {"id": "add_months", "func": "add_months",
     "request": "Write a Python function add_months(date, n) that adds n months (n may be negative) to an ISO date string and returns an "
                "ISO date string. If the day does not exist in the target month, use that month's last day: \"2024-01-31\" plus one "
                "month is \"2024-02-29\".",
     "hidden": [_c("2024-01-31", 1, expect="2024-02-29"), _c("2023-01-31", 1, expect="2023-02-28"), _c("2024-03-31", -1, expect="2024-02-29"),
                _c("2024-05-15", -5, expect="2023-12-15"), _c("2024-01-15", -13, expect="2022-12-15"), _c("2024-12-31", 2, expect="2025-02-28"),
                _c("2024-02-29", 12, expect="2025-02-28"), _c("2024-02-29", 48, expect="2028-02-29"), _c("2024-06-30", 0, expect="2024-06-30"),
                _c("2024-10-31", -25, expect="2022-09-30")],
     "reference": r'''
import calendar
from datetime import date
def add_months(d, n):
    x = date.fromisoformat(d)
    y, m = divmod(x.year * 12 + (x.month - 1) + n, 12)
    return date(y, m + 1, min(x.day, calendar.monthrange(y, m + 1)[1])).isoformat()
'''},
    {"id": "unique_prefixes", "func": "unique_prefixes",
     "request": "Write a Python function unique_prefixes(words) that returns, for each word in a list of distinct, non-empty lowercase "
                "words, the shortest prefix of it that is not a prefix of any other word in the list, in the input's order. A word "
                "that is itself a prefix of another word has no such prefix: return the whole word.",
     "hidden": [_c(["dog", "cat", "apple", "apricot", "fish"], expect=["d", "c", "app", "apr", "f"]), _c(["ab", "abc"], expect=["ab", "abc"]),
                _c(["a"], expect=["a"]), _c([], expect=[]), _c(["zebra", "dog", "duck", "dove"], expect=["z", "dog", "du", "dov"]),
                _c(["car", "cart", "carbon"], expect=["car", "cart", "carb"]),
                _c(["interview", "internet", "internal", "interval"], expect=["intervi", "interne", "interna", "interva"])],
     "reference": r'''
def unique_prefixes(words):
    out = []
    for w in words:
        for i in range(1, len(w) + 1):
            p = w[:i]
            if not any(o != w and o.startswith(p) for o in words):
                out.append(p)
                break
        else:
            out.append(w)
    return out
'''},
    {"id": "b64url_decode", "func": "b64url_decode",
     "request": "Write a Python function b64url_decode(s) that decodes base64url text (the URL-safe alphabet, with - and _ in place of "
                "+ and /) whose = padding may have been removed, and returns the decoded bytes as UTF-8 text. Raise ValueError for "
                "characters outside the base64url alphabet (+ and / included), for a length that no padding could make valid, or for "
                "bytes that are not valid UTF-8.",
     "hidden": [_c("aGVsbG8", expect="hello"), _c("aGVsbG8=", expect="hello"), _c("aGk_", expect="hi?"), _c("", expect=""),
                _c("Zm9vYmFy", expect="foobar"), _c("4pyT", expect="✓"), _c("aGk/", raises="ValueError"), _c("a", raises="ValueError"),
                _c("aGVs bG8", raises="ValueError"), _c("_w", raises="ValueError")],
     "reference": r'''
import base64, binascii, re
def b64url_decode(s):
    body = s.rstrip("=")
    if not re.fullmatch(r"[A-Za-z0-9_-]*", body) or len(body) % 4 == 1 or len(s) - len(body) > 2:
        raise ValueError(s)
    try:
        return base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as e:
        raise ValueError(s) from e
'''},
    {"id": "bowling_score", "func": "bowling_score",
     "request": "Write a Python function bowling_score(rolls) that scores a complete game of ten-pin bowling from the list of pins "
                "knocked down by each roll. A strike (10 on a frame's first roll) scores 10 plus the next two rolls; a spare (two rolls "
                "totalling 10) scores 10 plus the next roll. The tenth frame gets one bonus roll after a spare and two after a strike; "
                "pins are reset after each strike or spare, also during the tenth frame's bonus rolls. Raise ValueError if the rolls do "
                "not make exactly one complete, valid game: too few or too many rolls, a roll below 0 or above 10, or more than 10 pins "
                "knocked down from one rack.",
     "hidden": [_c([0] * 20, expect=0), _c([10] * 12, expect=300), _c([5, 5] * 10 + [5], expect=150),
                _c([10, 7, 3, 9, 0, 10, 0, 8, 8, 2, 0, 6, 10, 10, 10, 8, 1], expect=167), _c([1] * 20, expect=20),
                _c([0] * 18 + [10, 10, 10], expect=30), _c([0] * 18 + [7, 3, 10], expect=20), _c([0] * 18 + [10, 10, 5], expect=25),
                _c([10] * 11, raises="ValueError"), _c([0] * 19, raises="ValueError"), _c([0] * 21, raises="ValueError"),
                _c([5, 6] + [0] * 18, raises="ValueError"), _c([0] * 18 + [10, 5, 6], raises="ValueError"), _c([0] * 18 + [3, 7], raises="ValueError")],
     "reference": r'''
def bowling_score(rolls):
    if any(not 0 <= r <= 10 for r in rolls):
        raise ValueError(rolls)
    total, i = 0, 0
    for frame in range(10):
        if i >= len(rolls):
            raise ValueError("too few rolls")
        if rolls[i] == 10:
            if i + 2 >= len(rolls):
                raise ValueError("missing bonus")
            b1, b2 = rolls[i + 1], rolls[i + 2]
            if b1 != 10 and b1 + b2 > 10:
                raise ValueError("bonus rack")
            total += 10 + b1 + b2
            i += 1
            if frame == 9:
                i += 2
        else:
            if i + 1 >= len(rolls) or rolls[i] + rolls[i + 1] > 10:
                raise ValueError("frame")
            if rolls[i] + rolls[i + 1] == 10:
                if i + 2 >= len(rolls):
                    raise ValueError("missing bonus")
                total += 10 + rolls[i + 2]
                if frame == 9:
                    i += 1
            else:
                total += rolls[i] + rolls[i + 1]
            i += 2
    if i != len(rolls):
        raise ValueError("too many rolls")
    return total
'''},
    {"id": "format_duration", "func": "format_duration",
     "request": "Write a Python function format_duration(seconds) that describes a non-negative whole number of seconds in words, using "
                "years (of 365 days), days, hours, minutes and seconds, largest first, leaving out units that are zero: 3662 is \"1 "
                "hour, 1 minute and 2 seconds\". Use the singular for 1 and the plural otherwise. Join two parts with \" and \"; join "
                "more than two with commas, except for \" and \" before the last. Zero is \"now\".",
     "hidden": [_c(0, expect="now"), _c(1, expect="1 second"), _c(62, expect="1 minute and 2 seconds"), _c(120, expect="2 minutes"),
                _c(3600, expect="1 hour"), _c(3662, expect="1 hour, 1 minute and 2 seconds"), _c(86400, expect="1 day"),
                _c(31536000, expect="1 year"), _c(31536000 + 86400 + 1, expect="1 year, 1 day and 1 second"),
                _c(132030240, expect="4 years, 68 days, 3 hours and 4 minutes"), _c(90061, expect="1 day, 1 hour, 1 minute and 1 second")],
     "reference": r'''
def format_duration(seconds):
    if seconds == 0:
        return "now"
    parts = []
    for name, size in (("year", 31536000), ("day", 86400), ("hour", 3600), ("minute", 60), ("second", 1)):
        n, seconds = divmod(seconds, size)
        if n:
            parts.append(f"{n} {name}" + ("s" if n != 1 else ""))
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
'''},
]
