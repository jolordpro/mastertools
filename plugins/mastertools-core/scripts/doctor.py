#!/usr/bin/env python3
"""Check for the outside tools Master Tools modules call, and print a fix for each missing one.

Usage (run with python3 -I):
  doctor.py [--json]

Each missing item prints one line:
  missing <tool> · needed by <module and skill> · fix: <command>
With nothing missing it prints one "all tools found" line. Exit 0 when nothing is missing, else 1.
The fixes use Homebrew on macOS (the tested platform) and apt on Debian or Ubuntu.

Python modules are looked up by the python3 found on PATH, started without -I, because the
module scripts run as plain "python3 script.py" and so see the user's own site-packages.
An externally managed Python (PEP 668, https://peps.python.org/pep-0668/, accessed 2026-12-13)
refuses plain pip installs, so the fix line then adds pip's --break-system-packages flag to a
--user install.

Standard library only. PATH, the module finder and the platform are injectable for tests.
"""
import json
import os
import platform as _platform
import shutil
import subprocess
import sys

MIN_PYTHON = (3, 8)

# (tool, needed by, Homebrew package, apt package)
COMMANDS = (
    ("jq", "core hooks (checkpoint guard, compaction notice)", "jq", "jq"),
    ("bash", "core hooks", "bash", "bash"),
    ("ffmpeg", "motion-craft motion-critique (broadcast_check), c4d-redshift post-composite", "ffmpeg", "ffmpeg"),
    ("ffprobe", "motion-craft motion-critique (broadcast_check), c4d-redshift post-composite", "ffmpeg", "ffmpeg"),
    ("node", "ui-design design-taste (check.mjs), after-effects engineering (qc.sh syntax pass)", "node", "nodejs"),
)

# (import name, needed by, pip package)
MODULES = (
    ("numpy", "frames composition, c4d-redshift post-composite and elevate", "numpy"),
    ("cv2", "frames composition, c4d-redshift post-composite and elevate", "opencv-python"),
    ("PIL", "frames composition, c4d-redshift elevate and teardown", "Pillow"),
)
PLATFORM_LABEL = {"macos": "macOS (tested)", "debian": "Debian or Ubuntu (untested)",
                  "linux": "Linux (untested)", "windows": "Windows (untested)", "other": "untested"}
MODULE_LABEL = {"cv2": "OpenCV (cv2)", "PIL": "Pillow (PIL)"}

PROBE = (
    "import importlib.util, json, os, sys, sysconfig\n"
    "names = sys.argv[1:]\n"
    "missing = [n for n in names if importlib.util.find_spec(n) is None]\n"
    "managed = os.path.exists(os.path.join(sysconfig.get_path('stdlib'), 'EXTERNALLY-MANAGED'))\n"
    "print(json.dumps({'missing': missing, 'managed': managed, 'version': list(sys.version_info[:3])}))\n"
)


def detect_os(sysname=None, os_release="/etc/os-release"):
    sysname = sysname or _platform.system()
    if sysname == "Darwin":
        return "macos"
    if sysname == "Linux":
        try:
            text = open(os_release, encoding="utf-8").read().lower()
        except OSError:
            text = ""
        if "debian" in text or "ubuntu" in text:
            return "debian"
        return "linux"
    if sysname == "Windows":
        return "windows"
    return "other"


def probe_python(python3, names):
    """Default module finder: ask the python3 on PATH which modules it can import."""
    try:
        r = subprocess.run([python3, "-c", PROBE, *names], capture_output=True, text=True, timeout=30)
        return json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"missing": list(names), "managed": False, "version": None}


def tool_fix(osname, brew, apt, tool):
    if osname == "macos":
        return f"brew install {brew}"
    if osname == "debian":
        return f"sudo apt install {apt}"
    return f"install {tool} with the system package manager"


def module_fix(pkg, managed):
    flag = " --break-system-packages" if managed else ""
    return f"python3 -m pip install --user{flag} {pkg}"


def check(path=None, finder=None, osname=None):
    """Return (report dict, list of missing rows). Each row: tool, needed_by, fix."""
    path = os.environ.get("PATH", "") if path is None else path
    osname = osname or detect_os()
    rows = []
    python3 = shutil.which("python3", path=path)
    if not python3:
        fix = tool_fix(osname, "python", "python3", "python3")
        rows.append({"tool": "python3", "needed_by": "core rules hook and every module script", "fix": fix})
        info = {"missing": [m[0] for m in MODULES], "managed": False, "version": None}
    else:
        info = (finder or (lambda names: probe_python(python3, names)))([m[0] for m in MODULES])
        ver = info.get("version")
        if ver and tuple(ver[:2]) < MIN_PYTHON:
            need = ".".join(map(str, MIN_PYTHON))
            rows.append({"tool": f"python3 {need} or newer (found {'.'.join(map(str, ver))})",
                         "needed_by": "core rules hook and every module script",
                         "fix": tool_fix(osname, "python", "python3", "python3")})
    for tool, needed, brew, apt in COMMANDS:
        if not shutil.which(tool, path=path):
            rows.append({"tool": tool, "needed_by": needed, "fix": tool_fix(osname, brew, apt, tool)})
    if python3:
        for name, needed, pkg in MODULES:
            if name in info.get("missing", []):
                rows.append({"tool": MODULE_LABEL.get(name, name), "needed_by": needed,
                             "fix": module_fix(pkg, info.get("managed"))})
    report = {"platform": osname, "tested_platform": "macos", "python3": python3,
              "python_version": info.get("version"), "externally_managed": bool(info.get("managed")),
              "missing": rows}
    return report, rows


def main(argv, path=None, finder=None, osname=None, out=sys.stdout):
    as_json = "--json" in argv
    report, rows = check(path, finder, osname)
    if as_json:
        out.write(json.dumps(report, indent=2) + "\n")
    else:
        for r in rows:
            out.write(f"missing {r['tool']} · needed by {r['needed_by']} · fix: {r['fix']}\n")
        if not rows:
            out.write(f"all tools found · platform {PLATFORM_LABEL.get(report['platform'], 'other')}\n")
    return 1 if rows else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
