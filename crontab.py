#!/usr/bin/env python3
"""crontab - Crontab manager and inspector.

One file. Zero deps. Tame your crons.

Usage:
  crontab.py list                  → show current crontab
  crontab.py add "*/5 * * * *" "echo hi"  → add entry
  crontab.py rm 3                  → remove entry by line number
  crontab.py enable 3              → enable disabled entry
  crontab.py disable 3             → disable (comment out) entry
  crontab.py search "backup"       → find matching entries
  crontab.py export crontab.bak    → backup crontab
  crontab.py import crontab.bak    → restore from backup
  crontab.py validate              → check for issues
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile


def get_crontab() -> str:
    try:
        r = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else ""
    except Exception:
        return ""


def set_crontab(content: str):
    with tempfile.NamedTemporaryFile(mode="w", suffix=".cron", delete=False) as f:
        f.write(content)
        f.flush()
        subprocess.run(["crontab", f.name], check=True)
        os.unlink(f.name)


def parse_entry(line: str) -> dict | None:
    line = line.strip()
    if not line:
        return None
    disabled = line.startswith("#")
    clean = line.lstrip("# ")
    m = re.match(r'^(@\w+|[\d*,/-]+\s+[\d*,/-]+\s+[\d*,/-]+\s+[\d*,/-]+\s+[\d*,/-]+)\s+(.+)$', clean)
    if m:
        return {"schedule": m.group(1), "command": m.group(2), "disabled": disabled, "raw": line}
    return {"schedule": "", "command": clean, "disabled": disabled, "raw": line, "comment": True}


def cmd_list(args):
    content = get_crontab()
    if not content.strip():
        print("(empty crontab)")
        return
    for i, line in enumerate(content.split("\n"), 1):
        if not line.strip():
            continue
        entry = parse_entry(line)
        if not entry:
            continue
        status = "  " if not entry.get("disabled") else "# "
        if entry.get("comment"):
            print(f"  {i:3d}  {status}{entry['command'][:70]}")
        else:
            print(f"  {i:3d}  {status}{entry['schedule']:20s}  {entry['command'][:50]}")


def cmd_add(args):
    content = get_crontab()
    new_line = f"{args.schedule} {args.command}\n"
    content = content.rstrip("\n") + "\n" + new_line
    set_crontab(content)
    print(f"✅ Added: {new_line.strip()}")


def cmd_rm(args):
    content = get_crontab()
    lines = content.split("\n")
    idx = args.line - 1
    if idx < 0 or idx >= len(lines):
        print(f"Line {args.line} out of range (1-{len(lines)})")
        return 1
    removed = lines.pop(idx)
    set_crontab("\n".join(lines) + "\n")
    print(f"✅ Removed line {args.line}: {removed.strip()}")


def cmd_toggle(args, disable: bool):
    content = get_crontab()
    lines = content.split("\n")
    idx = args.line - 1
    if idx < 0 or idx >= len(lines):
        print(f"Line {args.line} out of range")
        return 1
    line = lines[idx]
    if disable:
        if not line.startswith("#"):
            lines[idx] = "# " + line
            print(f"✅ Disabled line {args.line}")
        else:
            print("Already disabled")
    else:
        lines[idx] = line.lstrip("# ")
        print(f"✅ Enabled line {args.line}")
    set_crontab("\n".join(lines) + "\n")


def cmd_search(args):
    content = get_crontab()
    pattern = args.pattern.lower()
    found = 0
    for i, line in enumerate(content.split("\n"), 1):
        if pattern in line.lower():
            print(f"  {i:3d}  {line.strip()}")
            found += 1
    if not found:
        print(f"No entries matching '{args.pattern}'")


def cmd_export(args):
    content = get_crontab()
    with open(args.file, "w") as f:
        f.write(content)
    lines = len([l for l in content.split("\n") if l.strip()])
    print(f"✅ Exported {lines} entries to {args.file}")


def cmd_import(args):
    with open(args.file) as f:
        content = f.read()
    set_crontab(content)
    lines = len([l for l in content.split("\n") if l.strip()])
    print(f"✅ Imported {lines} entries from {args.file}")


def cmd_validate(args):
    content = get_crontab()
    issues = 0
    for i, line in enumerate(content.split("\n"), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        entry = parse_entry(line)
        if not entry or entry.get("comment"):
            continue
        # Check for common issues
        if ">" not in entry["command"] and "&" not in entry["command"]:
            print(f"  ⚠️  Line {i}: no output redirect (may generate mail)")
            issues += 1
        if entry["command"].startswith("cd "):
            print(f"  ⚠️  Line {i}: starts with 'cd' (use full paths instead)")
            issues += 1
        if not entry["command"].startswith("/") and not entry["command"].startswith("$"):
            print(f"  💡 Line {i}: relative command (consider full path)")
            issues += 1
    if not issues:
        print("✅ No issues found")


def main():
    p = argparse.ArgumentParser(description="Crontab manager")
    sub = p.add_subparsers(dest="cmd")

    sub.add_parser("list").set_defaults(func=cmd_list)
    sub.add_parser("validate").set_defaults(func=cmd_validate)

    s = sub.add_parser("add")
    s.add_argument("schedule")
    s.add_argument("command")
    s.set_defaults(func=cmd_add)

    s = sub.add_parser("rm")
    s.add_argument("line", type=int)
    s.set_defaults(func=cmd_rm)

    s = sub.add_parser("enable")
    s.add_argument("line", type=int)
    s.set_defaults(func=lambda a: cmd_toggle(a, False))

    s = sub.add_parser("disable")
    s.add_argument("line", type=int)
    s.set_defaults(func=lambda a: cmd_toggle(a, True))

    s = sub.add_parser("search")
    s.add_argument("pattern")
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("export")
    s.add_argument("file")
    s.set_defaults(func=cmd_export)

    s = sub.add_parser("import")
    s.add_argument("file")
    s.set_defaults(func=cmd_import)

    args = p.parse_args()
    if not args.cmd:
        p.print_help()
        return 1
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
