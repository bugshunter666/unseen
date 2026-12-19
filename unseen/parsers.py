"""Does the file still parse after a fix? Only claim what we can check."""

from __future__ import annotations

import json
import os
from typing import Tuple


def _duplicate_keys(text: str):
    """Keys that appear twice in one JSON object. json.loads keeps the last one silently."""
    dups = set()

    def hook(pairs):
        seen = set()
        for key, _value in pairs:
            if key in seen:
                dups.add(key)
            seen.add(key)
        return dict(pairs)

    json.loads(text, object_pairs_hook=hook)
    return dups


def check_parse(path: str, text: str, original: str = "") -> Tuple[str, str]:
    """Return (state, message) where state is ok, failed or unavailable.

    With `original` given, a fix is also refused when it would merge two JSON
    keys into one, which parses fine but silently loses a value.
    """
    suffix = os.path.splitext(path)[1].lower()
    if suffix == ".py":
        try:
            compile(text, path, "exec")
            return ("ok", "python compile")
        except SyntaxError as exc:
            return ("failed", f"python compile failed: {exc.msg} at line {exc.lineno}")
    if suffix == ".json":
        try:
            dups = _duplicate_keys(text)
        except ValueError as exc:
            return ("failed", f"json parse failed: {exc}")
        if dups and original:
            try:
                before = _duplicate_keys(original)
            except ValueError:
                before = set()
            new = sorted(dups - before)
            if new:
                return ("failed", "fix would create duplicate JSON key(s): " + ", ".join(new))
        return ("ok", "json parse")
    if suffix in (".yaml", ".yml"):
        return ("unavailable", "no YAML parser available without a dependency")
    if suffix == ".toml":
        try:
            import tomllib  # type: ignore
        except ImportError:
            return ("unavailable", "tomllib needs Python 3.11 or newer")
        try:
            tomllib.loads(text)
            return ("ok", "toml parse")
        except Exception as exc:  # tomllib raises its own error type
            return ("failed", f"toml parse failed: {exc}")
    if suffix in (".js", ".ts", ".jsx", ".tsx", ".go", ".rs", ".java", ".c", ".h", ".rb", ".sh"):
        return ("unavailable", f"no parser for {suffix} files in this tool")
    return ("unavailable", "no parser for this file type")
