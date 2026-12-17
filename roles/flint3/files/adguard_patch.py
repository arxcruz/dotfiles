#!/usr/bin/env python3
"""Patch the parts of AdGuardHome's config.yaml that the flint3 role manages, and nothing else.

    adguard_patch.py desired.json < config.yaml > patched.yaml

desired.json: {"upstream_dns": [...], "bootstrap_dns": [...], "upstream_mode": "...",
               "user_rules": [...], "filters": [{"name": ..., "url": ...}, ...]}
Any key left out is not touched.

The file is edited as text, not parsed and written back, so comments, key order and every setting
the role does not manage stay byte for byte as AdGuardHome (and the router's own firmware) wrote
them. A block whose values already match is left alone, so patching an up-to-date file returns it
unchanged. Standard library only.
"""
import json
import re
import sys

PLAIN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:-]*$")


def unquote(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] == "'":
        return text[1:-1].replace("''", "'")
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return json.loads(text)
    return text


def quote(value):
    if value == "":
        return '""'  # AdGuardHome (Go's yaml) writes an empty string like this
    return value if PLAIN.match(value) else "'" + value.replace("'", "''") + "'"


def name_text(name):
    """A filter's display name as a YAML scalar: plain when YAML allows it (spaces and an apostrophe
    inside the text are fine), single-quoted when it starts with an indicator or has ': ' or ' #'."""
    if re.match(r"^[-?:,\[\]{}#&*!|>'\"%@`\s]", name) or ": " in name or " #" in name or name != name.strip():
        return "'" + name.replace("'", "''") + "'"
    return name


def indent_of(line):
    return len(line) - len(line.lstrip(" "))


def find_key(lines, key, parent=None):
    """Index of the line `key:` (nested one level under `parent:` if given), or None."""
    start, end, level = 0, len(lines), 0
    if parent:
        for i, line in enumerate(lines):
            if line.rstrip() == f"{parent}:":
                start = i + 1
                break
        else:
            return None
        for j in range(start, len(lines)):
            if lines[j].strip() and not lines[j].startswith(" "):
                end = j
                break
        level = 2
    pattern = re.compile(rf"^ {{{level}}}{re.escape(key)}:(\s.*)?$")
    for i in range(start, end):
        if pattern.match(lines[i]):
            return i
    return None


def block_end(lines, key_line):
    """One past the last line that belongs to the key at key_line (its more-indented lines)."""
    base = indent_of(lines[key_line])
    i = key_line + 1
    while i < len(lines) and (not lines[i].strip() or indent_of(lines[i]) > base
                              or (indent_of(lines[i]) == base and lines[i].lstrip().startswith("- "))):
        i += 1
    while i > key_line + 1 and not lines[i - 1].strip():
        i -= 1
    return i


def set_list(lines, key, values, parent=None):
    at = find_key(lines, key, parent)
    if at is None:
        return
    end = block_end(lines, at)
    base = indent_of(lines[at])
    current = [unquote(l.lstrip()[2:]) for l in lines[at + 1:end] if l.lstrip().startswith("- ")]
    inline_empty = lines[at].split(":", 1)[1].strip() == "[]"
    if current == values and not (inline_empty and values):
        return
    head = f"{' ' * base}{key}:"
    if not values:
        lines[at:end] = [head + " []"]
    else:
        lines[at:end] = [head] + [f"{' ' * (base + 2)}- {quote(v)}" for v in values]


def set_scalar(lines, key, value, parent=None):
    at = find_key(lines, key, parent)
    if at is None:
        return
    base = indent_of(lines[at])
    lines[at] = f"{' ' * base}{key}: {value}"


def ensure_filters(lines, wanted):
    at = find_key(lines, "filters")
    if at is None:
        return
    end = block_end(lines, at)
    entries, i = [], at + 1
    while i < end:
        if re.match(r"^  - ", lines[i]):
            j = i + 1
            while j < end and not re.match(r"^  - ", lines[j]):
                j += 1
            entries.append((i, j))
            i = j
        else:
            i += 1
    urls = {}
    for start, stop in entries:
        text = "\n".join(lines[start:stop])
        url = re.search(r"^\s+(?:- )?url:\s*(\S+)", text, re.M)
        ident = re.search(r"^\s+id:\s*(\d+)", text, re.M)
        if url:
            urls[url.group(1)] = (start, stop, int(ident.group(1)) if ident else 0)
    next_id = max([v[2] for v in urls.values()] + [0]) + 1
    additions = []
    for filt in wanted:
        if filt["url"] in urls:
            start, stop, _ = urls[filt["url"]]
            for k in range(start, stop):
                if re.match(r"^\s+(?:- )?enabled:\s*false\s*$", lines[k]):
                    lines[k] = lines[k].replace("false", "true")
        else:
            additions += ["  - enabled: true", f"    url: {filt['url']}", f"    name: {name_text(filt['name'])}",
                          f"    id: {next_id}"]
            next_id += 1
    if additions:
        lines[end:end] = additions


def main():
    # The desired settings: a path to a JSON file, or the JSON itself.
    arg = sys.argv[1]
    desired = json.loads(arg) if arg.lstrip().startswith("{") else json.load(open(arg))
    text = sys.stdin.read()
    lines = text.split("\n")
    if "upstream_dns" in desired:
        set_list(lines, "upstream_dns", desired["upstream_dns"], parent="dns")
    if "bootstrap_dns" in desired:
        set_list(lines, "bootstrap_dns", desired["bootstrap_dns"], parent="dns")
    if "upstream_mode" in desired:
        at = find_key(lines, "upstream_mode", "dns")
        if at is not None and lines[at].split(":", 1)[1].strip() != desired["upstream_mode"]:
            set_scalar(lines, "upstream_mode", desired["upstream_mode"], parent="dns")
    if "user_rules" in desired:
        set_list(lines, "user_rules", desired["user_rules"])
    if "filters" in desired:
        ensure_filters(lines, desired["filters"])
    sys.stdout.write("\n".join(lines))


if __name__ == "__main__":
    main()
