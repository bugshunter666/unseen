# unseen

[![test](https://github.com/bugshunter666/unseen/actions/workflows/test.yml/badge.svg)](https://github.com/bugshunter666/unseen/actions/workflows/test.yml)

Finds the characters you cannot see in a file: zero-width spaces, bidirectional
controls, Unicode tag characters, fake spaces, and Cyrillic or Greek letters
standing in for Latin ones. `--fix` removes the invisible ones, then proves the
file still parses.

This is the Trojan Source problem (CVE-2021-42574) and its quieter relatives.
A reviewer reads one thing; the compiler or the shell sees another.

## Install

```
pipx install git+https://github.com/bugshunter666/unseen
```

There is no PyPI package for this tool. The name `unseen-chars` on PyPI is
unclaimed and not ours, and the name `unseen` there belongs to a different
project (a web-page prompt-injection scanner), so `pip install unseen` installs
that one, not this one. Install from the git URL above.

No network, no credentials, no service: it reads files from disk and prints
what it found. Standard library only, Python 3.8 or newer declared; the version
this was developed and tested on is 3.10.12, and the only 3.11-only path is TOML
parsing, which reports itself unavailable on older versions.

## What it finds

Point it at a file or a directory. Exit code tells CI what happened.

```
$ python -m unseen tests/fixtures/evil.py
unseen 0.1.0
  scanned 1 file(s)

findings in tests/fixtures/evil.py
  7:11  U+0430 CYRILLIC SMALL LETTER A (confusable): Cyrillic lookalike of 'a'
        ACCESS = F[U+0430]lse
  10:47  U+202E RIGHT-TO-LEFT OVERRIDE (bidi control): can reorder how the line is displayed
        ...ot":  # access granted below[U+202E] \u2066
  10:49  U+2066 LEFT-TO-RIGHT ISOLATE (bidi control): can reorder how the line is displayed
        ...":  # access granted below\u202e [U+2066]
  14:13  U+200B ZERO WIDTH SPACE (zero width)
        NOTE = "safe[U+200B]"
  15:17  U+E0048 TAG CHARACTER 'H' (tag character): invisible, can carry a hidden message
        MESSAGE = "hello[U+E0048]\U000e0049"
  15:18  U+E0049 TAG CHARACTER 'I' (tag character): invisible, can carry a hidden message
        MESSAGE = "hello\U000e0048[U+E0049]"

SUMMARY
  1 file(s) scanned, 1 with findings, 6 finding(s)
```

Provenance: that is the verbatim output of `python -m unseen tests/fixtures/evil.py`
run in a clone of this repo. The fixture is `tests/fixtures/evil.py`, written by
`python tests/make_fixtures.py`, which spells every hidden character as a
`\u` escape so it cannot be lost in an edit. The line shown under each finding
is the real line, trimmed around the character, with the character marked in
brackets and every other invisible character on that line escaped: the report
cannot reorder itself in your terminal while you read it.

`7:11` is line 7, column 11. Columns count characters, not bytes.

Clean files stay quiet, and scanning this tool's own source finds nothing:

```
$ python -m unseen unseen/ tests/test_cli.py tests/test_scan.py
unseen 0.1.0
  scanned 7 file(s)

SUMMARY
  7 file(s) scanned, 0 with findings, 0 finding(s)
```

Provenance: run in a clone of this repo, exit code 0. The only findings anywhere
in this repository are in `tests/fixtures/`, on purpose.

## Removing them: `--fix`

`--fix` deletes zero-width, bidi and tag characters, replaces fake spaces with
real ones, then re-scans the result and re-parses the file. It exits non-zero
if anything is still there. It does not touch confusables: swapping a Cyrillic
U+0430 for a Latin `a` changes an identifier, which is a decision for a person.

```
$ python -m unseen tests/fixtures/evil.py --fix
unseen 0.1.0
  scanned 1 file(s)

findings in tests/fixtures/evil.py (after fix)
  7:11  U+0430 CYRILLIC SMALL LETTER A (confusable): Cyrillic lookalike of 'a'
        ACCESS = F[U+0430]lse

FIXED
  tests/fixtures/evil.py: removed 5 invisible character(s), replaced 0 space(s)
        re-parsed: python compile ok

SUMMARY
  1 file(s) scanned, 1 with findings, 1 finding(s), 1 remaining after fix
```

Provenance: verbatim output of `python -m unseen tests/fixtures/evil.py --fix`
on a fresh copy of the fixture (`python tests/make_fixtures.py` restores it),
exit code 1 because the confusable is still there.

`re-parsed: python compile ok` is the tool checking its own work. For `.py`
files it runs `compile()`, for `.json` it parses the result. Where it has no
parser it says so instead of implying the file is fine:

```
        NOT PARSED: no parser for .js files in this tool
```

It refuses to write a file it cannot vouch for. This `.json` file uses a
zero-width space to keep two keys apart; removing it would silently merge them,
so `--fix` leaves the file alone:

```
$ python -m unseen tests/fixtures/duplicate-key.json --fix
unseen 0.1.0
  scanned 1 file(s)

findings in tests/fixtures/duplicate-key.json
  1:4  U+200B ZERO WIDTH SPACE (zero width)
        {"a[U+200B]b": 1, "ab": 2}

REFUSED
  tests/fixtures/duplicate-key.json: fix would break the file (fix would create duplicate JSON key(s): ab) (the file was left unchanged)

SUMMARY
  1 file(s) scanned, 1 with findings, 1 finding(s)
```

Provenance: verbatim output of that command in a clone of this repo, exit code 2.
The file on disk is byte-for-byte unchanged afterwards.

Writes are atomic: the fixed text goes to a temporary file in the same
directory, is checked, and only then replaces the original. A crash mid-run
leaves either the old file or the new one, never half of each.

## What it detects, exactly

| Class | Codepoints | Removed by `--fix` |
|---|---|---|
| zero width | U+200B, U+200C, U+200D, U+2060, U+FEFF, U+180E | yes |
| bidi control | U+200E, U+200F, U+202A-U+202E, U+2066-U+2069 | yes |
| tag characters | U+E0001, U+E0020-U+E007F | yes |
| fake spaces | U+00A0, U+2007, U+202F | replaced with a space |
| confusable | 25 Cyrillic and Greek letters that look like Latin | no, reported |

Say it plainly: the confusable check is a **script-mixing heuristic with a
25-character table, not a homoglyph database**. It catches the letters people
actually use to make `\u0430dmin` or `p\u0430ypal` look right in review. It will miss
lookalikes from other scripts, from mathematical alphanumerics, and from
characters that are not in its table. If you need full coverage, that is a
different tool with a much bigger table, and even those are incomplete.

It also does not detect, by design:

- characters that are invisible in some fonts but not others (rare CJK
  punctuation, combining marks with no base letter): too many false positives
  in ordinary text
- hidden HTML/CSS (`display:none`, white on white): that is a web-page problem,
  not a file problem
- confusables inside a single-script file: a Cyrillic letter in a file that is
  entirely Cyrillic is normal text, and this tool will still flag it, because
  it does not know what the file is supposed to be. Expect noise on non-Latin
  source files, and read the finding before "fixing" it.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | nothing found, or `--fix` fixed everything and nothing remains |
| 1 | findings present, or findings remain after `--fix` |
| 2 | refused: a file could not be read as UTF-8, or `--fix` would have broken it |
| 3 | usage error: bad arguments, or no files matched |

Each code means one thing, so a CI step can tell "found something" from "could
not check" from "you called it wrong". Exit 0 after `--fix` means nothing is
left to find, not that the file was proven to parse: when no parser exists for
the file type the output says `NOT PARSED` and names what is missing.

## Machine output

`--json` prints the findings as JSON. `--sarif` prints SARIF 2.1.0 for GitHub
code scanning:

```yaml
- run: pipx install git+https://github.com/bugshunter666/unseen
- run: unseen src/ --sarif > unseen.sarif
- uses: github/codeql-action/upload-sarif@v3
  with:
    sarif_file: unseen.sarif
```

The workflow above is not validated here: it names the upload action by its
documented version, and this tool only produces the SARIF file it reads.

## Limits

- UTF-8 only. A file that is not valid UTF-8 is refused (exit 2) and named,
  not scanned as something else.
- Scans text files. It does not open PDFs, archives or office documents, and
  will report a binary file's bytes as unreadable rather than guess.
- Directories are walked with `.git`, `node_modules`, `.venv`, `dist` and
  `build` skipped. Everything else, including large files, is read whole.
- No parser for `.js`, `.ts`, `.go`, `.rs`, `.java`, `.c`, `.rb`, `.sh`,
  `.yaml`, or `.toml` below Python 3.11, so `--fix` will not claim those files
  parse. It still re-scans them.
- One file at a time, no parallelism. A very large tree is slow, not wrong.

## Tests

```
git clone https://github.com/bugshunter666/unseen
cd unseen
python -m unittest discover -s tests
```

22 tests: the classifier, exact line and column numbers, the fixture, each
exit code, the SARIF and JSON output, `--fix` removing what it should and
leaving what it must not, the JSON duplicate-key refusal, and a fixed file
being re-scanned clean the second time.

## License

MIT. See `LICENSE`.
