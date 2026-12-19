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
