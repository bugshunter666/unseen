import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

from unseen.cli import main

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(list(args))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_clean_file_exits_0(self):
        code, out, _ = run(os.path.join(FIXTURES, "clean.py"))
        self.assertEqual(code, 0)
        self.assertIn("0 with findings", out)

    def test_fixture_exits_1_and_names_the_characters(self):
        code, out, _ = run(os.path.join(FIXTURES, "evil.py"))
        self.assertEqual(code, 1)
        self.assertIn("U+202E RIGHT-TO-LEFT OVERRIDE (bidi control)", out)
        self.assertIn("CYRILLIC SMALL LETTER A (confusable)", out)
        self.assertIn("7:11", out)

    def test_usage_error_exits_3(self):
        code, _, err = run("--nope")
        self.assertEqual(code, 3)
        self.assertIn("usage:", err)

    def test_missing_path_exits_3(self):
        code, _, err = run(os.path.join(FIXTURES, "does-not-exist"))
        self.assertEqual(code, 3)
        self.assertIn("nothing to scan", err)

    def test_unreadable_file_exits_2(self):
        code, out, _ = run(os.path.join(FIXTURES, "not-utf8.py"))
        self.assertEqual(code, 2)
        self.assertIn("REFUSED", out)

    def test_sarif_output_parses(self):
        code, out, _ = run(os.path.join(FIXTURES, "evil.py"), "--sarif")
        self.assertEqual(code, 1)
        doc = json.loads(out)
        self.assertEqual(doc["version"], "2.1.0")
        self.assertEqual(doc["runs"][0]["tool"]["driver"]["name"], "unseen")

    def test_json_output(self):
        code, out, _ = run(os.path.join(FIXTURES, "evil.py"), "--json")
        self.assertEqual(code, 1)
        doc = json.loads(out)
        self.assertEqual(len(doc["findings"]), 6)
        self.assertEqual(doc["findings"][0]["codepoint"], "U+0430")


class FixTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def copy(self, name):
        target = os.path.join(self.dir, name)
        shutil.copy(os.path.join(FIXTURES, name), target)
        return target

    def test_fix_removes_invisible_leaves_confusable_and_exits_1(self):
        path = self.copy("evil.py")
        code, out, _ = run(path, "--fix")
        self.assertEqual(code, 1)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertNotIn("\u200b", text)
        self.assertNotIn("\u202e", text)
        self.assertNotIn("\u2066", text)
        self.assertIn("\u0430", text)
        self.assertIn("1 finding(s), 1 remaining after fix", out)
        self.assertIn("re-parsed: python compile ok", out)
        # the file still parses, which is the point of running the parser
        compile(text, path, "exec")

    def test_fix_twice_is_quiet_on_the_second_run(self):
        path = self.copy("evil.py")
        run(path, "--fix")
        code, out, _ = run(path, "--fix")
        self.assertEqual(code, 1)  # the confusable is still there, by design
        self.assertNotIn("FIXED", out)

    def test_fix_refuses_to_merge_json_keys(self):
        path = self.copy("duplicate-key.json")
        with open(path, encoding="utf-8") as fh:
            before = fh.read()
        code, out, _ = run(path, "--fix")
        self.assertEqual(code, 2)
        self.assertIn("duplicate JSON key", out)
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), before)

    def test_fix_clean_file_writes_nothing(self):
        path = self.copy("clean.py")
        stamp = os.stat(path).st_mtime_ns
        code, out, _ = run(path, "--fix")
        self.assertEqual(code, 0)
        self.assertEqual(os.stat(path).st_mtime_ns, stamp)
        self.assertNotIn("FIXED", out)


class PackagingTests(unittest.TestCase):
    def test_console_script_runs(self):
        proc = subprocess.run([sys.executable, "-m", "unseen", "--version"],
                              cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("unseen 0.1.0", proc.stdout)


if __name__ == "__main__":
    unittest.main()
