# SPDX-License-Identifier: AGPL-3.0-only
"""Local spelling checks shared by the message and member rules."""
from collections import defaultdict
from dataclasses import dataclass
from itertools import groupby
import re
import unicodedata


# Alphabetic substitutions are deliberately review-only. An ordinary word in
# one language can resemble a completely different word in another.
LETTERS = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i",
    "ј": "j", "к": "k", "м": "m", "т": "t", "в": "b", "н": "h", "ѕ": "s", "ӏ": "l",
    "ԁ": "d", "ԛ": "q", "ԝ": "w", "п": "n", "г": "r", "з": "z",
    "α": "a", "β": "b", "ε": "e", "ι": "i", "κ": "k", "μ": "m", "ο": "o", "ρ": "p",
    "τ": "t", "χ": "x", "ν": "v", "δ": "d", "λ": "a", "η": "n", "ϲ": "c",
    "ɑ": "a", "ɡ": "g", "ɩ": "i", "ı": "i", "ł": "l", "ø": "o", "ſ": "s",
    "ᴀ": "a", "ʙ": "b", "ᴄ": "c", "ᴅ": "d", "ᴇ": "e", "ꜰ": "f", "ɢ": "g",
    "ʜ": "h", "ɪ": "i", "ᴊ": "j", "ᴋ": "k", "ʟ": "l", "ᴍ": "m", "ɴ": "n",
    "ᴏ": "o", "ᴘ": "p", "ꞯ": "q", "ʀ": "r", "ꜱ": "s", "ᴛ": "t", "ᴜ": "u",
    "ᴠ": "v", "ᴡ": "w", "ʏ": "y", "ᴢ": "z",
})
SIGNS = str.maketrans("0134578@$!|+", "oieastbasilt")
# A sign might replace a letter or separate two letters. Try whole readings
# instead of generating every combination of substitutions.
PART = re.compile(r"[^\W_]+|[@$!|+]")
WORD = re.compile(r"[^\W_]+")
RUN = re.compile(r"(.)\1+")
TITLE = re.compile(r"(?:official|support|admin|moderator|owner|staff|team|helpdesk|verified|\d+)$")
INVISIBLE = frozenset("\u034f\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0\u0640")


def fold(value):
    value = unicodedata.normalize("NFKC", value).casefold()
    return "".join(c for c in value if c not in INVISIBLE and unicodedata.category(c) != "Cf")


def letters(text):
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if c.isalnum()).translate(LETTERS)


def repeated(candidate, target):
    """Allow extra copies, never missing letters (Rok must not match Rook)."""
    return all(len(list(left)) >= len(list(right))
               for (_, left), (_, right) in zip(groupby(candidate), groupby(target)))


@dataclass(frozen=True)
class Spelling:
    target: str
    detail: str
    clear: bool = False


class Disguises:
    """Index whole spellings. Search complete token spans, never arbitrary substrings."""
    def __init__(self, terms):
        self.index = defaultdict(list)
        self.longest = {}
        for term in terms:
            key = letters(fold(term).translate(SIGNS))
            if not key:
                continue
            short = RUN.sub(r"\1", key)
            self.index[short].append((key, term))
            self.longest[short[0]] = max(self.longest.get(short[0], 0), len(short))

    def find(self, value, *, name=False):
        if not value or not self.index:
            return None
        text = fold(value)
        best = None
        for pattern in (PART, WORD):
            if pattern is WORD and not re.search(r"[@$!|+]", text):
                break
            for hit in self._matches(text, pattern, name):
                if hit.clear:
                    return hit
                if not best:
                    best = hit
        if not best and "1" in text:
            for hit in self._matches(text.replace("1", "l"), PART, name):
                return Spelling(hit.target, "A digit resembles a letter")
        if name and not best:
            # Appended numbers and titles can be legitimate. Never act on these.
            for _ in range(3):
                base = TITLE.sub("", text)
                if not base or base == text:
                    break
                if hit := self.find(base):
                    if len(hit.target) >= 3:
                        return Spelling(hit.target, "Added title or number")
                text = base
        return best

    def _matches(self, text, pattern, name):
        parts = [(m.start(), m.end(), letters(m[0].translate(SIGNS))) for m in pattern.finditer(text)]
        for i, (start, _, first) in enumerate(parts):
            limit = self.longest.get(first[:1])
            if not limit:
                continue
            key = short = ""
            for j in range(i, min(len(parts), i + 2 * limit + 8)):
                _, end, word = parts[j]
                if not word:
                    continue
                key += word
                piece = RUN.sub(r"\1", word)
                short += piece[1:] if short.endswith(piece[0]) else piece
                if len(short) > limit:
                    break
                choices = self.index.get(short)
                if not choices:
                    continue
                extra = name and (start > 0 or end < len(text))
                for expected, target in choices:
                    if len(expected) < 3 and (extra or not name):
                        continue
                    if key != expected and not repeated(key, expected):
                        continue
                    sample = text[start:end]
                    if extra:
                        yield Spelling(target, "Extra words or symbols")
                    elif key != expected:
                        yield Spelling(target, "Repeated letters")
                    elif any(not c.isascii() and not c.isalnum() for c in sample):
                        yield Spelling(target, "Inserted marks or symbols")
                    elif not sample.isascii() or not target.isascii():
                        yield Spelling(target, "Similar letters or accents")
                    else:
                        # Joining unrelated words, a short or ambiguous target, or
                        # dropping a possible letter is never sufficient for action.
                        chunks = WORD.findall(sample.translate(SIGNS))
                        split = len(chunks) > len(target.split()) and any(len(s) > 1 for s in chunks)
                        substitution = any(c.isdigit() or ord(c) in SIGNS for c in sample)
                        clear = (len(expected) >= 4 and len(choices) == 1 and pattern is PART
                                 and target.replace(" ", "").isalpha() and any(c.isalpha() for c in sample)
                                 and (not split or (substitution and not re.search(r"\s", sample))))
                        detail = ("Numbers or symbols in place of letters" if substitution else
                                  "Inserted separators" if len(chunks) > 1 else
                                  "Changed case, styling or invisible characters")
                        yield Spelling(target, detail, clear)
