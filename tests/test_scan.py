import os
import unittest

from unseen.scan import classify, fix_text, scan_text

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


class ClassifyTests(unittest.TestCase):
    def test_zero_width(self):
        self.assertEqual(classify("\u200b")[0], "zero-width")
        self.assertEqual(classify("\ufeff")[0], "zero-width")

    def test_bidi(self):
        self.assertEqual(classify("\u202e")[0], "bidi")
        self.assertEqual(classify("\u2066")[0], "bidi")

    def test_odd_space(self):
        self.assertEqual(classify("\u00a0")[0], "space")

    def test_tag_characters(self):
        cls, name, note = classify("\U000E0041")
        self.assertEqual(cls, "tag")
        self.assertIn("'A'", name)

    def test_confusable_cyrillic(self):
        cls, name, note = classify("\u0430")
        self.assertEqual(cls, "confusable")
        self.assertIn("CYRILLIC", name)
        self.assertIn("'a'", note)

    def test_plain_ascii_is_quiet(self):
        self.assertEqual(classify("a"), ("", "", ""))
        self.assertEqual(classify(" "), ("", "", ""))
        self.assertEqual(classify("\n"), ("", "", ""))


class ScanTests(unittest.TestCase):
    def test_line_and_column_are_exact(self):
        findings = scan_text("abc\ndef\u200b\n", "x.py")
        self.assertEqual(len(findings), 1)
        self.assertEqual((findings[0].line, findings[0].column), (2, 4))
        self.assertEqual(findings[0].codepoint, "U+200B")

    def test_fixture_finds_all_four(self):
        with open(os.path.join(FIXTURES, "evil.py"), encoding="utf-8") as fh:
            findings = scan_text(fh.read(), "evil.py")
        self.assertEqual([f.codepoint for f in findings],
                         ["U+0430", "U+202E", "U+2066", "U+200B", "U+E0048", "U+E0049"])
        self.assertEqual(findings[0].line, 7)


class FixTests(unittest.TestCase):
    def test_removes_invisible_and_keeps_confusables(self):
        text = "a\u200bb\u202e\u00a0\u0430\U000E0042"
        fixed, counts = fix_text(text)
        self.assertEqual(fixed, "ab \u0430")
        self.assertEqual(counts, {"removed": 3, "replaced": 1})

    def test_fix_is_idempotent(self):
        text = "x\u200b\u00a0y"
        once, _ = fix_text(text)
        twice, counts = fix_text(once)
        self.assertEqual(once, twice)
        self.assertEqual(counts, {"removed": 0, "replaced": 0})


if __name__ == "__main__":
    unittest.main()


class Boundaries(unittest.TestCase):
    """The edges of every range and every truncation, tested one by one.

    Mutation testing found these comparisons unguarded: the suites checked that
    a character in the middle of a range was caught, never the first or the last
    value of the range, and never the exact column where the context string
    starts or stops trimming. Off-by-one here is the bug the tool exists to
    report, so the edges get their own tests.
    """

    def test_first_and_last_tag_character_are_named(self):
        self.assertEqual(classify("\U000E0020")[0], "tag")
        self.assertEqual(classify("\U000E007E")[0], "tag")
        self.assertEqual(classify("\U000E0020")[1], "TAG CHARACTER ' '")
        self.assertEqual(classify("\U000E007E")[1], "TAG CHARACTER '~'")

    def test_just_outside_the_tag_range_is_not_tagged_as_ascii(self):
        self.assertEqual(classify("\U000E001F")[0], "")
        self.assertEqual(classify("\U000E0080")[0], "")

    def test_ascii_printable_range_ends_where_it_says(self):
        from unseen.scan import _tag_letter
        self.assertEqual(_tag_letter(0xE0020), "' '")
        self.assertEqual(_tag_letter(0xE007E), "'~'")
        self.assertEqual(_tag_letter(0xE001F), "")
        self.assertEqual(_tag_letter(0xE007F), "")

    def test_context_marks_the_character_at_the_column(self):
        from unseen.scan import context
        self.assertIn("[U+200B]", context("ab\u200bc", 3))

    def test_context_shows_other_invisible_characters_as_escapes(self):
        from unseen.scan import context
        marked = context("a\u200bb\u200cc", 3)
        self.assertIn("\\u200b", marked)
        self.assertIn("\\u200c", marked)

    def test_context_escapes_a_character_above_the_bmp_with_eight_hex_digits(self):
        from unseen.scan import context
        marked = context("a\U000E0041b\u200bc", 5)
        self.assertIn("\\U000e0041", marked)

    def test_context_does_not_prefix_a_short_line(self):
        from unseen.scan import context
        self.assertFalse(context("ab\u200bc", 3).startswith("..."))

    def test_context_does_not_suffix_a_line_that_fits(self):
        from unseen.scan import context
        self.assertFalse(context("ab\u200bc", 3).endswith("..."))

    def test_context_trims_a_long_line_on_both_sides(self):
        from unseen.scan import context
        line = "x" * 60 + "\u200b" + "y" * 60
        marked = context(line, 61)
        self.assertTrue(marked.startswith("..."))
        self.assertTrue(marked.endswith("..."))
        self.assertIn("[U+200B]", marked)

    def test_context_starts_trimming_exactly_where_it_says(self):
        from unseen.scan import context
        line = "x" * 28 + "\u200b" + "y" * 5
        self.assertFalse(context(line, 29).startswith("..."))
        line = "x" * 29 + "\u200b" + "y" * 5
        self.assertTrue(context(line, 30).startswith("..."))

    def test_context_ends_trimming_exactly_where_it_says(self):
        from unseen.scan import context
        # the marked line replaces one character with "[U+200B]", so its length
        # is len(line) + 7; the window ends at column + width
        line = "x" * 5 + "\u200b" + "y" * 21
        self.assertFalse(context(line, 6).endswith("..."))
        line = "x" * 5 + "\u200b" + "y" * 22
        self.assertTrue(context(line, 6).endswith("..."))


class ParseEdges(unittest.TestCase):
    def test_toml_is_parsed_not_treated_as_yaml(self):
        from unseen.parsers import check_parse
        state, message = check_parse("a.toml", "key = 1\n")
        self.assertNotIn("YAML", message)
        self.assertIn(state, ("ok", "unavailable"))

    def test_a_finding_on_the_last_line_still_gets_its_context(self):
        from unseen.cli import main
        import io
        from contextlib import redirect_stdout
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
            fh.write("first\nsecond\u200b\n")
            path = fh.name
        buf = io.StringIO()
        with redirect_stdout(buf):
            main([path])
        self.assertIn("[U+200B]", buf.getvalue())


class RangeEnds(unittest.TestCase):
    def test_the_last_tag_character_is_still_a_tag(self):
        self.assertEqual(classify("\U000E007F")[0], "tag")

    def test_the_first_and_last_escaped_tag_codes_are_escaped(self):
        from unseen.scan import context
        self.assertIn("\\U000e0000", context("a\U000E0000b\u200bc", 5))
        self.assertIn("\\U000e007f", context("a\U000E007Fb\u200bc", 5))

    def test_a_txt_file_is_not_sent_to_the_toml_parser(self):
        from unseen.parsers import check_parse
        state, message = check_parse("a.txt", "anything\n")
        self.assertNotIn("toml", message.lower())
