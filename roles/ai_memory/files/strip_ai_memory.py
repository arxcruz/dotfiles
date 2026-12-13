"""Remove ai-memory hooks and MCP server entries from agent JSON configs.

Prints the path of each file it changed, so Ansible can report changes.
"""
import json
import os
import sys
import tempfile

NAME = "ai-memory"


def strip_hooks(hooks):
    changed = False
    for event in list(hooks):
        groups = []
        for group in hooks[event]:
            kept = [h for h in group.get("hooks", [])
                    if NAME not in h.get("command", "")]
            if len(kept) != len(group.get("hooks", [])):
                changed = True
            if kept:
                groups.append({**group, "hooks": kept})
        if groups:
            hooks[event] = groups
        else:
            del hooks[event]
    return changed


def strip(config):
    changed = False
    if isinstance(config.get("hooks"), dict):
        changed |= strip_hooks(config["hooks"])
        if not config["hooks"]:
            del config["hooks"]
    # Claude Code (user and per-project) uses mcpServers, opencode uses mcp.
    servers = [config.get("mcpServers"), config.get("mcp")]
    servers += [p.get("mcpServers") for p in config.get("projects", {}).values()
                if isinstance(p, dict)]
    for entries in servers:
        if isinstance(entries, dict) and NAME in entries:
            del entries[NAME]
            changed = True
    return changed


def main(paths):
    for path in paths:
        if not os.path.isfile(path):
            continue
        with open(path) as f:
            config = json.load(f)
        if not strip(config):
            continue
        mode = os.stat(path).st_mode
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
        with os.fdopen(fd, "w") as f:
            json.dump(config, f, indent=2)
            f.write("\n")
        os.chmod(tmp, mode)
        os.replace(tmp, path)
        print(path)


if __name__ == "__main__":
    main(sys.argv[1:])
