"""The dashboard's search language in Python, so purchase-category rules match exactly what the search box matches.

Words side by side must all appear; AND, OR, NOT (any case), brackets, "exact phrase" and -word combine them; AND
binds tighter than OR. The same rules are in assets/explorer.js (parseQuery); tests/test_purchase_review.py runs both
on the same searches, so change them together.
"""
from __future__ import annotations

import re


def _tokens(text: str) -> list:
    """("term", word) or (operator, None), where operator is and, or, not, ( or )."""
    s, out, i, depth = str(text or ""), [], 0, 0
    while i < len(s):
        ch = s[i]
        if ch.isspace():
            i += 1
        elif ch == "-" and s[i + 1:i + 2] in ('"', "("):
            out.append(("not", None))
            i += 1
        elif ch == '"':
            end = s.find('"', i + 1)
            end = len(s) if end < 0 else end
            term = s[i + 1:end].strip().lower()
            if term:
                out.append(("term", term))
            i = end + 1
        elif ch == "(":
            out.append(("(", None))
            depth += 1
            i += 1
        elif ch == ")" and depth:
            out.append((")", None))
            depth -= 1
            i += 1
        else:
            word = re.match(r"\S+", s[i:]).group(0)
            i += len(word)
            closes = 0
            while depth and word.endswith(")") and word.count(")") > word.count("("):
                word, closes, depth = word[:-1], closes + 1, depth - 1
            word = word.lower()
            if word in ("and", "or", "not"):
                out.append((word, None))
            elif word.startswith("-") and len(word) > 1:
                out += [("not", None), ("term", word[1:])]
            elif word and word != "-":
                out.append(("term", word))
            out += [(")", None)] * closes
    return out


def parse(text: str):
    """The search as a tree: ("term", word), ("not", tree), ("and", [trees]), ("or", [trees]); None when empty."""
    toks, k = _tokens(text), 0

    def is_op(op):
        return k < len(toks) and toks[k][0] == op

    def join(kind, parts):
        parts = [p for p in parts if p]
        return (kind, parts) if len(parts) > 1 else (parts[0] if parts else None)

    def either():
        nonlocal k
        parts = [both()]
        while is_op("or"):
            k += 1
            parts.append(both())
        return join("or", parts)

    def both():
        nonlocal k
        parts = []
        while k < len(toks) and not is_op("or") and not is_op(")"):
            if is_op("and"):
                k += 1
            else:
                parts.append(one())
        return join("and", parts)

    def one():
        nonlocal k
        if is_op("not"):
            k += 1
            while is_op("and"):
                k += 1
            if k >= len(toks) or is_op("or") or is_op(")"):
                return None
            n = one()
            return ("not", n) if n else None
        if is_op("("):
            k += 1
            n = either()
            if is_op(")"):
                k += 1
            return n
        k += 1
        return toks[k - 1]

    return either()


def matches(tree, haystack: str) -> bool:
    """haystack must already be lower case. An empty search matches everything."""
    if tree is None:
        return True
    kind, v = tree
    if kind == "term":
        return v in haystack
    if kind == "not":
        return not matches(v, haystack)
    return (all if kind == "and" else any)(matches(n, haystack) for n in v)
