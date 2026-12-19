"""Command line entry point for unseen."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from typing import Dict, List, Optional

from . import __version__
from .parsers import check_parse
from .scan import CLASS_LABEL, Finding, context, fix_text, scan_text

EXIT_CLEAN = 0
EXIT_FINDINGS = 1
EXIT_REFUSED = 2
EXIT_USAGE = 3

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "dist", "build"}


class Parser(argparse.ArgumentParser):
    """Usage errors exit 3, not argparse's default 2, so each code means one thing."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"{self.prog}: {message}", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def collect(paths: List[str]) -> List[str]:
    files: List[str] = []
    for path in paths:
        if os.path.isdir(path):
            for root, dirs, names in os.walk(path):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                for name in sorted(names):
                    files.append(os.path.join(root, name))
        elif os.path.isfile(path):
            files.append(path)
    return files


def render(results: Dict[str, List[Finding]], scanned: int, fixed: Dict[str, dict],
           refusals: Dict[str, str], remaining: int) -> str:
    out = [f"unseen {__version__}"]
    out.append(f"  scanned {scanned} file(s)")
    for path, findings in results.items():
        if not findings:
            continue
        out.append("")
        out.append(f"findings in {path}" + (" (after fix)" if path in fixed else ""))
        for finding in findings:
            out.append(f"  {finding.line}:{finding.column}  {finding.describe()}")
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                lines = fh.read().splitlines()
            if 0 < finding.line <= len(lines):
                out.append(f"        {context(lines[finding.line - 1], finding.column)}")
    if fixed:
        out.append("")
        out.append("FIXED")
        for path, counts in fixed.items():
            out.append(f"  {path}: removed {counts['removed']} invisible character(s), "
                       f"replaced {counts['replaced']} space(s)")
            if counts["parse"] == "ok":
                out.append(f"        re-parsed: {counts['parse_message']} ok")
            else:
                out.append(f"        NOT PARSED: {counts['parse_message']}")
    if refusals:
        out.append("")
        out.append("REFUSED")
        for path, reason in refusals.items():
            out.append(f"  {path}: {reason} (the file was left unchanged)")
    out.append("")
    out.append("SUMMARY")
    total = sum(len(f) for f in results.values())
    out.append(f"  {scanned} file(s) scanned, {len([p for p, f in results.items() if f])} with findings, "
               f"{total} finding(s)" + (f", {remaining} remaining after fix" if fixed else ""))
    return "\n".join(out)


def sarif(results: Dict[str, List[Finding]]) -> dict:
    rules = []
    seen = set()
    for findings in results.values():
        for finding in findings:
            if finding.cls in seen:
                continue
            seen.add(finding.cls)
            rules.append({
                "id": finding.cls,
                "name": CLASS_LABEL[finding.cls].replace(" ", ""),
                "shortDescription": {"text": CLASS_LABEL[finding.cls]},
            })
    results_json = []
    for path, findings in results.items():
        if not findings:
            continue
        results_json.append({
            "ruleId": findings[0].cls,
            "level": "error" if findings[0].cls in ("bidi", "confusable") else "warning",
            "message": {"text": "; ".join(f.describe() for f in findings)},
            "locations": [{
                "physicalLocation": {
                    "artifactLocation": {"uri": path},
                    "region": {"startLine": f.line, "startColumn": f.column},
                }
            } for f in findings],
        })
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "unseen", "version": __version__, "rules": rules}},
            "results": results_json,
        }],
    }


def main(argv: Optional[List[str]] = None) -> int:
    p = Parser(
        prog="unseen",
        description="Find invisible and lookalike characters in files, and remove the ones that "
                    "can be removed without breaking the file.",
        epilog="Examples:\n"
               "  unseen src/\n"
               "  unseen file.py --fix\n"
               "  unseen src/ --sarif > unseen.sarif",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("paths", nargs="+", help="files or directories to scan")
    p.add_argument("--fix", action="store_true",
                   help="remove invisible characters, re-scan, and refuse to write a file that "
                        "no longer parses")
    p.add_argument("--sarif", action="store_true", help="SARIF 2.1.0 output for CI")
    p.add_argument("--json", action="store_true", help="plain JSON output")
    p.add_argument("--version", action="version", version=f"unseen {__version__}")
    args = p.parse_args(argv)

    files = collect(args.paths)
    if not files:
        print("unseen: nothing to scan", file=sys.stderr)
        return EXIT_USAGE

    results: Dict[str, List[Finding]] = {}
    fixed: Dict[str, dict] = {}
    refusals: Dict[str, str] = {}

    for path in files:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError) as exc:
            refusals[path] = f"cannot read as UTF-8: {exc}"
            continue
        findings = scan_text(text, path)
        if args.fix and findings:
            new_text, counts = fix_text(text)
            if new_text != text:
                state, message = check_parse(path, new_text, text)
                if state == "failed":
                    refusals[path] = f"fix would break the file ({message})"
                    results[path] = findings
                    continue
                fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)))
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(new_text)
                os.replace(tmp, path)
                fixed[path] = counts
                fixed[path]["parse"] = state
                fixed[path]["parse_message"] = message
                findings = scan_text(new_text, path)
        results[path] = findings

    remaining = sum(len(f) for f in results.values())

    if args.sarif:
        print(json.dumps(sarif(results), indent=2))
    elif args.json:
        print(json.dumps({
            "tool": "unseen",
            "version": __version__,
            "scanned": len(files),
            "findings": [
                {"path": f.path, "line": f.line, "column": f.column, "codepoint": f.codepoint,
                 "name": f.name, "class": f.cls, "note": f.note}
                for fs in results.values() for f in fs
            ],
            "fixed": fixed,
            "refused": refusals,
            "remaining": remaining,
        }, indent=2, ensure_ascii=False))
    else:
        print(render(results, len(files), fixed, refusals, remaining))

    if refusals:
        return EXIT_REFUSED
    return EXIT_CLEAN if remaining == 0 else EXIT_FINDINGS


if __name__ == "__main__":
    raise SystemExit(main())
