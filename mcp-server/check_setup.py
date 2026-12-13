#!/usr/bin/env python3
"""
Pre-flight check for the EPLAN MCP portable package.

Run this BEFORE installing dependencies or connecting, on the target machine.
It is read-only: it does not open EPLAN, does not write any project, and only
uses the standard library.

    python check_setup.py            # human-readable checklist
    python check_setup.py --json     # machine-readable summary on the last line

Checks:
  1. Python interpreter: 64-bit, 3.10+
  2. Package layout: server source, demo project, docs present
  3. EPLAN installation scanned under the Platform root
  4. EPLAN remoting port 49152 reachable (only if EPLAN is already running)
  5. Python MCP/.NET interop imports available (only after deps are installed)

Exit code: 0 = no hard blocker, 1 = a hard blocker (Python/EPLAN/source).
A closed remoting port is reported as a WARNING, not a blocker, because
EPLAN may simply not be started yet.
"""
import argparse
import json
import os
import platform
import socket
import sys
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parent
SERVER_DIR = PKG_ROOT / "server" / "mcp_server"
DEMO_DIR = PKG_ROOT / "demo-project"
DOCS_DIR = PKG_ROOT / "docs"

PLATFORM_ROOT = os.environ.get(
    "EPLAN_PLATFORM_ROOT", r"C:\Program Files\EPLAN\Platform"
)
REMOTE_DLL = "Eplan.EplApi.RemoteClientu.dll"
GRPC_DLL = "Grpc.Net.Client.dll"
DEFAULT_PORT = "49152"

results = {"checks": [], "blockers": [], "warnings": []}


def record(name, ok, detail, blocker=False):
    entry = {"check": name, "ok": bool(ok), "detail": detail}
    results["checks"].append(entry)
    if not ok and blocker:
        results["blockers"].append({"check": name, "detail": detail})
    elif not ok:
        results["warnings"].append({"check": name, "detail": detail})
    return ok


def check_python():
    bits = "64bit" if sys.maxsize > 2**32 else "32bit"
    version_ok = sys.version_info >= (3, 10)
    detail = "Python %s (%s)" % (platform.python_version(), bits)
    if sys.maxsize <= 2**32:
        detail += " - EPLAN's 64-bit process needs a 64-bit interpreter"
    record("python_interpreter", version_ok and sys.maxsize > 2**32, detail,
           blocker=True)


def check_layout():
    needed = [
        SERVER_DIR / "server.py",
        SERVER_DIR / "requirements.txt",
        SERVER_DIR / "eplan_connection.py",
        SERVER_DIR / "api" / "actions" / "live.py",
        SERVER_DIR / "api" / "actions" / "ops.py",
        SERVER_DIR / "api" / "actions" / "terminals_live.py",
        SERVER_DIR / "connection" / "versions.py",
        DEMO_DIR / "DemoStation.elk",
        DEMO_DIR / "DemoStation.edb",
    ]
    missing = [str(p.relative_to(PKG_ROOT)) for p in needed if not p.exists()]
    record("package_layout", not missing,
           "all required files present" if not missing else
           "missing: " + ", ".join(missing), blocker=True)
    docs = list(DOCS_DIR.glob("*.md")) if DOCS_DIR.exists() else []
    record("docs_present", bool(docs),
           "report: %s" % (docs[0].name if docs else "none"))


def check_eplan_install():
    if not Path(PLATFORM_ROOT).is_dir():
        record("eplan_install", False,
               "Platform root not found: %s (set EPLAN_PLATFORM_ROOT for a "
               "non-standard install path)" % PLATFORM_ROOT, blocker=True)
        return
    installs = []
    for name in sorted(os.listdir(PLATFORM_ROOT)):
        bin_dir = Path(PLATFORM_ROOT) / name / "Bin"
        if not (bin_dir / REMOTE_DLL).exists():
            continue
        runtime = "coreclr" if (bin_dir / GRPC_DLL).exists() else "netfx"
        major = "2.9" if name.startswith("2.9") else name.split(".")[0]
        installs.append({"version": major, "full_version": name,
                          "runtime": runtime, "bin": str(bin_dir)})
    if not installs:
        record("eplan_install", False,
               "No install with %s under %s" % (REMOTE_DLL, PLATFORM_ROOT),
               blocker=True)
        return
    details = ["%s (%s, %s)" % (i["full_version"], i["version"], i["runtime"])
                for i in installs]
    record("eplan_install", True, "; ".join(details))
    results["eplan_installs"] = installs


def check_port():
    host = "localhost"
    port = int(os.environ.get("EPLAN_MCP_PORT", DEFAULT_PORT))
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(1.5)
    try:
        sock.connect((host, port))
        record("eplan_port", True, "%s:%d accepts a connection" % (host, port))
    except OSError as exc:
        record("eplan_port", False,
               "%s:%d closed (%s). Start EPLAN before connecting; this is a "
               "warning, not an install blocker." % (host, port, exc.__class__.__name__))
    finally:
        sock.close()


def check_deps():
    try:
        import mcp  # noqa: F401
        mcp_ok = True
    except ImportError:
        mcp_ok = False
    try:
        import pythonnet  # noqa: F401
        clr_ok = True
    except ImportError:
        clr_ok = False
    record("dep_mcp", mcp_ok, "mcp SDK %s" % ("importable" if mcp_ok else
           "missing - run pip install -r requirements-min.txt"),
           blocker=False)
    record("dep_pythonnet", clr_ok,
           "pythonnet %s" % ("importable" if clr_ok else
           "missing - run pip install -r requirements-min.txt"), blocker=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="emit JSON summary")
    args = ap.parse_args()

    check_python()
    check_layout()
    check_eplan_install()
    check_port()
    check_deps()

    results["ok"] = not results["blockers"]

    if not args.json:
        print("EPLAN MCP portable - pre-flight check")
        print("Package root: %s" % PKG_ROOT)
        for c in results["checks"]:
            mark = "PASS" if c["ok"] else ("WARN" if c in results["warnings"]
                                           else "FAIL")
            print("  [%s] %-20s %s" % (mark, c["check"], c["detail"]))
        if results["warnings"]:
            print("\nWarnings:")
            for w in results["warnings"]:
                print("  - %s: %s" % (w["check"], w["detail"]))
        if results["blockers"]:
            print("\nBlockers:")
            for b in results["blockers"]:
                print("  - %s: %s" % (b["check"], b["detail"]))
        print("\nOverall: %s" % ("READY" if results["ok"] else "BLOCKED"))
    else:
        print(json.dumps(results, ensure_ascii=False, indent=2))

    sys.exit(0 if results["ok"] else 1)


if __name__ == "__main__":
    main()
