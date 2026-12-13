#!/usr/bin/env python3
"""Run every Master Tools test file, each in its own process.

Usage:
    python3 -I tools/run_tests.py [--list] [--strict-deps] [--root DIR] [FILTER ...]

Finds every test_*.py under plugins/ (any depth) and tests/test_*.py at the repo root, skipping
knowledge/cards/, __pycache__/ and any fixtures/ folder. A FILTER keeps only files whose path
(relative to the root) contains it. --list prints what would run and exits. --root points at
another checkout (default: the repo that holds this script).

Each file runs as `python3 -I <file>` (this same interpreter), with the repo root as working
folder, HOME and CLAUDE_CONFIG_DIR set to a fresh empty temp folder, and a 300 s limit.
One line per file: PASS, FAIL, TIMEOUT or SKIP; then a count line. Exit 1 if any file fails or
times out, 2 if no file matched, else 0.

SKIP: the file exited 0 and either unittest reports every test skipped, or its last line of
output says skip/skipped. A file that dies on `ModuleNotFoundError` for an optional third-party
module (numpy, cv2, PIL) is also reported as SKIP with the module named, unless --strict-deps
is given (CI installs those modules, so there a missing one is a failure). Under --strict-deps a
file that skips itself and names numpy, cv2, PIL, OpenCV or Pillow in its output also fails.

Environment: the parent environment passes through, minus variables that point plugin scripts
at user data (CLAUDE_PLUGIN_*, HANDOFF_*, XDG_*, DESIGN_TASTE_*, CG_KNOWLEDGE_*,
LEADERSHIP_LIBRARY_DIR, TIGHTEN_LEDGER, TIMECARD_LEDGER).

Test contract, for anyone adding a test:
  - Name it test_*.py and put it in plugins/<plugin>/tests/ or beside the script it tests.
  - It runs alone with `python3 -I <file>` and exits 0 on pass, non-zero on fail. A file that
    only defines helpers must still run its checks under `if __name__ == "__main__":`.
  - It sets sys.path from __file__ before importing the code it tests: -I leaves the script's
    own folder off sys.path (https://docs.python.org/3/using/cmdline.html#cmdoption-I,
    accessed 2026-12-13).
  - Any subprocess it starts gets a temp HOME; it never reads or writes the real home folder.
  - No network.
  - A missing optional module, tool or app (numpy, ffmpeg, After Effects, ...) means: print one
    line saying what is skipped and why, and exit 0.
  - It finishes in under 120 s on a laptop.
Python 3 standard library only.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

DEFAULT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIMEOUT = 300
OPTIONAL_MODULES = {"numpy", "cv2", "PIL"}
OPTIONAL_SKIP_RE = re.compile(r"\b(numpy|cv2|PIL|OpenCV|Pillow)\b")
# Variables that point plugin scripts at user data; dropped so a test never reaches it.
SCRUB_PREFIXES = ("CLAUDE_PLUGIN_", "HANDOFF_", "XDG_", "DESIGN_TASTE_", "CG_KNOWLEDGE_")
SCRUB_NAMES = ("LEADERSHIP_LIBRARY_DIR", "TIGHTEN_LEDGER", "TIMECARD_LEDGER")


def discover(root):
    found = []
    pdir = os.path.join(root, "plugins")
    for dp, dns, fns in os.walk(pdir):
        dns[:] = sorted(d for d in dns if d not in ("__pycache__", "fixtures", ".git", "node_modules")
                        and not (d == "cards" and os.path.basename(dp) == "knowledge"))
        found += [os.path.join(dp, f) for f in sorted(fns) if f.startswith("test_") and f.endswith(".py")]
    tdir = os.path.join(root, "tests")
    if os.path.isdir(tdir):
        found += [os.path.join(tdir, f) for f in sorted(os.listdir(tdir))
                  if f.startswith("test_") and f.endswith(".py") and os.path.isfile(os.path.join(tdir, f))]
    return found


def classify(code, out, strict_deps):
    """Return (status, note)."""
    if code != 0:
        m = re.search(r"ModuleNotFoundError: No module named '([^'.]+)", out)
        if m and m.group(1) in OPTIONAL_MODULES and not strict_deps:
            return "SKIP", "optional module %s not installed" % m.group(1)
        return "FAIL", "exit %d" % code
    ran = re.search(r"^Ran (\d+) tests?", out, re.M)
    skipped = re.search(r"skipped=(\d+)", out)
    lines = [l for l in out.splitlines() if l.strip()]
    status, note = "PASS", ""
    if ran and skipped and ran.group(1) == skipped.group(1):
        status, note = "SKIP", "every test skipped"
    elif not ran and lines and re.search(r"\bskip(ped)?\b", lines[-1], re.I):
        status, note = "SKIP", lines[-1].strip()[:120]
    if strict_deps and status == "SKIP" and OPTIONAL_SKIP_RE.search(out):
        return "FAIL", "optional module missing under --strict-deps: " + note
    return status, note


def run_one(path, root, strict_deps):
    home = tempfile.mkdtemp(prefix="mt-test-home-")
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith(SCRUB_PREFIXES) or k in SCRUB_NAMES)}
    env["HOME"] = home
    env["CLAUDE_CONFIG_DIR"] = os.path.join(home, ".claude")
    start = time.time()
    try:
        proc = subprocess.run([sys.executable, "-I", path], cwd=root, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=TIMEOUT)
        out = proc.stdout.decode("utf-8", "replace")
        status, note = classify(proc.returncode, out, strict_deps)
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or b"").decode("utf-8", "replace")
        status, note = "TIMEOUT", "over %d s" % TIMEOUT
    finally:
        shutil.rmtree(home, ignore_errors=True)
    return status, note, out, time.time() - start


def main(argv):
    if "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0
    list_only = "--list" in argv
    strict_deps = "--strict-deps" in argv
    root = DEFAULT_ROOT
    rest = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--root":
            if i + 1 >= len(argv):
                print("--root needs a folder")
                return 2
            root = os.path.abspath(argv[i + 1])
            i += 2
            continue
        if a not in ("--list", "--strict-deps"):
            rest.append(a)
        i += 1
    files = discover(root)
    if rest:
        files = [f for f in files if any(flt in os.path.relpath(f, root) or flt in f for flt in rest)]
    if not files:
        print("no test files matched under %s" % root)
        return 2
    if list_only:
        for f in files:
            print(os.path.relpath(f, root))
        print("%d test file(s)" % len(files))
        return 0
    counts = {"PASS": 0, "FAIL": 0, "TIMEOUT": 0, "SKIP": 0}
    for f in files:
        rel = os.path.relpath(f, root)
        status, note, out, secs = run_one(f, root, strict_deps)
        counts[status] += 1
        print("%-7s %s (%.1f s)%s" % (status, rel, secs, (": " + note) if note else ""), flush=True)
        if status in ("FAIL", "TIMEOUT"):
            for line in out.splitlines()[-25:]:
                print("        | " + line)
    print("%d file(s): %d passed, %d failed, %d timed out, %d skipped"
          % (len(files), counts["PASS"], counts["FAIL"], counts["TIMEOUT"], counts["SKIP"]))
    return 1 if counts["FAIL"] or counts["TIMEOUT"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
