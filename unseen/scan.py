"""Find invisible and lookalike characters, and remove the ones that can be removed safely."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import List, Tuple

ZERO_WIDTH = {
    0x200B: "ZERO WIDTH SPACE",
    0x200C: "ZERO WIDTH NON-JOINER",
    0x200D: "ZERO WIDTH JOINER",
    0x2060: "WORD JOINER",
    0xFEFF: "ZERO WIDTH NO-BREAK SPACE",
    0x180E: "MONGOLIAN VOWEL SEPARATOR",
}

BIDI = {
    0x200E: "LEFT-TO-RIGHT MARK",
    0x200F: "RIGHT-TO-LEFT MARK",
    0x202A: "LEFT-TO-RIGHT EMBEDDING",
    0x202B: "RIGHT-TO-LEFT EMBEDDING",
    0x202C: "POP DIRECTIONAL FORMATTING",
    0x202D: "LEFT-TO-RIGHT OVERRIDE",
    0x202E: "RIGHT-TO-LEFT OVERRIDE",
    0x2066: "LEFT-TO-RIGHT ISOLATE",
    0x2067: "RIGHT-TO-LEFT ISOLATE",
    0x2068: "FIRST STRONG ISOLATE",
    0x2069: "POP DIRECTIONAL ISOLATE",
}

TAG = {0xE0001: "LANGUAGE TAG"}

ODD_SPACE = {
    0x00A0: ("NO-BREAK SPACE", " "),
    0x2007: ("FIGURE SPACE", " "),
    0x202F: ("NARROW NO-BREAK SPACE", " "),
}

# A heuristic lookalike table, not a homoglyph database. Only characters that a
# reader would take for a Latin letter, from scripts that mix with Latin code.
CONFUSABLE = {
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c",
    "\u0443": "y", "\u0445": "x", "\u0456": "i", "\u0458": "j", "\u0455": "s",
    "\u0501": "d", "\u04bb": "h", "\u043a": "k", "\u043c": "m", "\u0442": "t",
    "\u0432": "b", "\u043d": "h", "\u03b1": "a", "\u03bf": "o", "\u03c1": "p",
    "\u03bd": "v", "\u03b9": "i", "\u03ba": "k", "\u03c5": "u", "\u03c7": "x",
}

CLASS_LABEL = {
    "zero-width": "zero width",
    "tag": "tag character",
    "bidi": "bidi control",
    "space": "non-standard space",
    "confusable": "confusable",
}


@dataclass
class Finding:
    path: str
    line: int
    column: int
    char: str
    cls: str
    name: str
    note: str = ""

    @property
    def codepoint(self) -> str:
        return "U+%04X" % ord(self.char)

    def describe(self) -> str:
        return f"{self.codepoint} {self.name} ({CLASS_LABEL[self.cls]})" + (
            f": {self.note}" if self.note else "")


def _tag_letter(code: int) -> str:
    """U+E0020..U+E007F encode ASCII 0x20..0x7F as invisible characters."""
    value = code - 0xE0000
    return repr(chr(value)) if 0x20 <= value <= 0x7E else ""


def classify(char: str) -> Tuple[str, str, str]:
    """Return (class, name, note) or ('', '', '') when the character is unremarkable."""
    code = ord(char)
    if code in ZERO_WIDTH:
        return ("zero-width", ZERO_WIDTH[code], "")
    if code in BIDI:
        return ("bidi", BIDI[code], "can reorder how the line is displayed")
    if 0xE0020 <= code <= 0xE007F:
        return ("tag", "TAG CHARACTER %s" % _tag_letter(code), "invisible, can carry a hidden message")
    if code in TAG:
        return ("tag", TAG[code], "invisible, can carry a hidden message")
    if code in ODD_SPACE:
        name, _replacement = ODD_SPACE[code]
        return ("space", name, "looks like a space but is not one")
    if char in CONFUSABLE:
        lookalike = CONFUSABLE[char]
        try:
            script = unicodedata.name(char).split()[0].title()
        except ValueError:
            script = "unknown script"
        return ("confusable", unicodedata.name(char, "unnamed"),
                f"{script} lookalike of '{lookalike}'")
    return ("", "", "")


def context(line: str, column: int, width: int = 28) -> str:
    """The line with the offending character marked, trimmed around it.

    Every other invisible character on the line is shown as an escape, so the
    line cannot reorder itself in the terminal while you are reading it.
    """
    pieces = []
    for index, char in enumerate(line, start=1):
        if index == column:
            pieces.append("[U+%04X]" % ord(char))
        elif ord(char) in ZERO_WIDTH or ord(char) in BIDI or 0xE0000 <= ord(char) <= 0xE007F:
            pieces.append("\\U%08x" % ord(char) if ord(char) > 0xFFFF
                          else "\\u%04x" % ord(char))
        else:
            pieces.append(char)
    marked = "".join(pieces)
    start = max(0, column - 1 - width)
    end = min(len(marked), column + width)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(marked) else ""
    return (prefix + marked[start:end] + suffix).replace("\t", "    ")


def scan_text(text: str, path: str = "<text>") -> List[Finding]:
    findings: List[Finding] = []
    for number, line in enumerate(text.splitlines(), start=1):
        for index, char in enumerate(line, start=1):
            cls, name, note = classify(char)
            if cls:
                findings.append(Finding(path, number, index, char, cls, name, note))
    return findings


def fix_text(text: str) -> Tuple[str, dict]:
    """Remove what can be removed safely, replace odd spaces with real ones.

    Confusables are left alone: changing a Cyrillic letter in an identifier
    changes the code, so that is a decision for a person.
    """
    out = []
    removed = 0
    replaced = 0
    for char in text:
        cls, _name, _note = classify(char)
        if cls in ("zero-width", "bidi", "tag"):
            removed += 1
            continue
        if cls == "space":
            replaced += 1
            out.append(ODD_SPACE[ord(char)][1])
            continue
        out.append(char)
    return "".join(out), {"removed": removed, "replaced": replaced}
