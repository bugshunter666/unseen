"""Write the test fixtures.

The fixtures contain characters you cannot see, so they are generated here
instead of being typed into a file by hand: every codepoint below is written
as an escape and cannot be lost in an edit.

    python tests/make_fixtures.py
"""

import os

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")

EVIL = (
    '"""Fixture: invisible and lookalike characters in real code.\n'
    "\n"
    "Written by tests/make_fixtures.py so the characters are exactly the ones\n"
    'the README talks about. Do not "tidy" this file.\n'
    '"""\n'
    "\n"
    "ACCESS = F\u0430lse\n"          # U+0430 CYRILLIC SMALL LETTER A, looks like a
    "\n"
    "def can_delete(user):\n"
    '    if user == "root":  # access granted below\u202e \u2066\n'  # U+202E, U+2066
    "        return True\n"
    "    return ACCESS\n"
    "\n"
    'NOTE = "safe\u200b"\n'          # U+200B ZERO WIDTH SPACE
    'MESSAGE = "hello\U000e0048\U000e0049"\n'  # tag characters H and I
)

CLEAN = '''"""A fixture with nothing hidden in it."""

ACCESS = False


def can_delete(user):
    if user == "root":
        return True
    return ACCESS
'''

# A zero-width space is the only thing keeping these two keys apart.
DUPLICATE_KEY = '{"a\u200bb": 1, "ab": 2}\n'

FILES = {
    "evil.py": EVIL.encode("utf-8"),
    "clean.py": CLEAN.encode("utf-8"),
    "duplicate-key.json": DUPLICATE_KEY.encode("utf-8"),
    "not-utf8.py": b"latin1 file with a bad byte: \xe9\n",
}


def main():
    os.makedirs(HERE, exist_ok=True)
    for name, data in FILES.items():
        with open(os.path.join(HERE, name), "wb") as fh:
            fh.write(data)
        print(f"wrote {os.path.join(HERE, name)}")


if __name__ == "__main__":
    main()
