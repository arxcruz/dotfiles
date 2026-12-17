#!/usr/bin/env python3
"""Compare what the router has with what the flint3 role would set, from `uci export` text.

stdin is made of blocks:  "@@@ live <file>" or "@@@ want <file>" followed by that file's `uci export`.
Output is the differences only. Sections are compared by their contents, not by their names, because
the router names its own sections cfg1a2b3c while the role uses readable names; a section that is
the same apart from its name is not a difference. Secrets are masked. Exit status 1 if anything differs.
Standard library only.
"""
import re
import shlex
import sys

SECRET = re.compile(r"^(key|.*password.*|.*passphrase.*|psk|secret|.*_key)$", re.I)
# Options the firmware adds on its own to sections the role also writes: not a difference.
IGNORED = {("host", "tag"), ("host", "network")}


def sections(text):
    result, current = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("package "):
            continue
        parts = shlex.split(line)
        if parts[0] == "config":
            current = {"type": parts[1], "name": parts[2] if len(parts) > 2 else "", "opts": {}}
            result.append(current)
        elif parts[0] in ("option", "list") and current is not None:
            key, value = parts[1], parts[2] if len(parts) > 2 else ""
            if (current["type"], key) in IGNORED:
                continue
            if parts[0] == "list":
                current["opts"].setdefault(key, []).append(value)
            else:
                current["opts"][key] = value
    for section in result:
        for key, value in list(section["opts"].items()):
            if isinstance(value, list) and len(value) == 1:
                section["opts"][key] = value[0]
    return result


def freeze(section):
    items = []
    for key, value in sorted(section["opts"].items()):
        items.append((key, tuple(sorted(value)) if isinstance(value, list) else value))
    return (section["type"], tuple(items))


def show(frozen, label):
    kind, items = frozen
    shown = ", ".join(f"{k}={'***' if SECRET.match(k) else (list(v) if isinstance(v, tuple) else v)}" for k, v in items)
    return f"    {label} {kind}: {shown}"


def main():
    blocks, name, kind = {}, None, None
    for line in sys.stdin.read().splitlines():
        match = re.match(r"^@@@ (live|want) (\S+)$", line)
        if match:
            kind, name = match.groups()
            blocks.setdefault(name, {})[kind] = []
        elif name:
            blocks[name][kind].append(line)
    drift = 0
    for name, sides in blocks.items():
        live = [freeze(s) for s in sections("\n".join(sides.get("live", [])))]
        want = [freeze(s) for s in sections("\n".join(sides.get("want", [])))]
        only_live = list(live)
        only_want = []
        for item in want:
            if item in only_live:
                only_live.remove(item)
            else:
                only_want.append(item)
        if only_live or only_want:
            drift += 1
            print(f"{name}: differs")
            for item in only_live:
                print(show(item, "router has  "))
            for item in only_want:
                print(show(item, "role wants  "))
        else:
            print(f"{name}: in sync")
    sys.exit(1 if drift else 0)


if __name__ == "__main__":
    main()
