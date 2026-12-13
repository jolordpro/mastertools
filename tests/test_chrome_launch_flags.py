#!/usr/bin/env python3
"""Fail if any script launches Chrome headless without the mock keychain flags.

Why: tests run under a fake HOME (tools/run_tests.py). Real Google Chrome started there
cannot find the login keychain, and macOS shows one "Keychain Not Found" dialog per launch
on the user's screen. '--use-mock-keychain' and '--password-store=basic' stop that.

Rule: any script under plugins/ or tools/ that names a Chrome or Chromium binary and passes
'--headless' must also pass both flags. Python 3 standard library only.
"""
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTS = (".mjs", ".js", ".cjs", ".ts", ".py", ".sh")
SKIP_DIRS = {"node_modules", "__pycache__", "fixtures", "cards", ".git"}
BINARY = re.compile(r"Google Chrome|Chromium|chromium|chrome-headless-shell|google-chrome")
HEADLESS = re.compile(r"--headless")
REQUIRED = ("--use-mock-keychain", "--password-store=basic")
SELF = os.path.abspath(__file__)


def offenders(root):
    bad = []
    for top in ("plugins", "tools"):
        base = os.path.join(root, top)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for name in filenames:
                if not name.endswith(EXTS):
                    continue
                path = os.path.join(dirpath, name)
                if os.path.abspath(path) == SELF:
                    continue
                try:
                    text = open(path, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                if BINARY.search(text) and HEADLESS.search(text):
                    missing = [f for f in REQUIRED if f not in text]
                    if missing:
                        bad.append((os.path.relpath(path, root), missing))
    return bad


def self_test():
    """Known positive: a planted launch without the flags must be caught."""
    with tempfile.TemporaryDirectory() as tmp:
        d = os.path.join(tmp, "plugins", "x", "scripts")
        os.makedirs(d)
        with open(os.path.join(d, "bad.mjs"), "w") as f:
            f.write("spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', ['--headless=new'])\n")
        with open(os.path.join(d, "good.mjs"), "w") as f:
            f.write("spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', "
                    "['--headless=new', '--use-mock-keychain', '--password-store=basic'])\n")
        found = [p for p, _ in offenders(tmp)]
        return found == [os.path.join("plugins", "x", "scripts", "bad.mjs")]


if __name__ == "__main__":
    if not self_test():
        print("FAIL: self-test did not catch a planted Chrome launch without the keychain flags")
        sys.exit(1)
    bad = offenders(ROOT)
    for path, missing in bad:
        print(f"FAIL: {path} launches Chrome headless without {', '.join(missing)}")
    if bad:
        sys.exit(1)
    print("ok: every headless Chrome launch passes --use-mock-keychain and --password-store=basic")
