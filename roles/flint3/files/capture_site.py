#!/usr/bin/env python3
"""Read a running GL.iNet router over SSH and write the private "site data" the flint3 role needs.

The role's repo is public, so everything personal (Wi-Fi names and passwords, MAC and IP addresses,
static hosts, AdGuard custom rules, your SSH public key) lives in one JSON document that is kept
outside of it: a local file, and a Bitwarden item. This script builds that document from the router
as it is now, so it can be refreshed after changing something in the router's own web interface.

    capture_site.py 192.168.1.1 ~/.config/flint3/site.json

The file is written with mode 0600 and nothing secret is printed. Standard library only.
"""
import json
import os
import re
import shlex
import subprocess
import sys

# uci wifi-iface sections the role manages; the SSID and key of each come from the site data.
WIFI_SECTIONS = ["wifi2g", "wifi5g", "wifi6g", "wlanmld2g", "wlanmld5g", "wlanmld6g", "work5g", "work6g"]


def ssh(host, command):
    result = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", f"root@{host}", command],
        capture_output=True, text=True, check=True,
    )
    return result.stdout


def parse_uci_show(text):
    """`uci show` output as {"file.section": {option: str | [str]}, "file.section/type": type}."""
    pattern = re.compile(r"^([\w-]+)\.(@?[\w-]+(?:\[\d+\])?)(?:\.([\w-]+))?=(.*)$")
    data = {}
    for line in text.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        file, section, option, value = match.groups()
        key = f"{file}.{section}"
        if option is None:
            data[key + "/type"] = value
            data.setdefault(key, {})
            continue
        values = shlex.split(value)
        data.setdefault(key, {})[option] = values[0] if len(values) == 1 else values
    return data


def adguard_user_rules(config_yaml):
    """The `user_rules:` list of AdGuardHome's config.yaml, without needing a YAML library."""
    rules, inside = [], False
    for line in config_yaml.splitlines():
        if re.match(r"^user_rules:\s*(\[\])?\s*$", line):
            inside = not line.rstrip().endswith("[]")
            continue
        if inside:
            item = re.match(r"^\s+-\s+(.*)$", line)
            if not item:
                break
            text = item.group(1).rstrip()
            if len(text) >= 2 and text[0] == text[-1] == "'":
                text = text[1:-1].replace("''", "'")
            elif len(text) >= 2 and text[0] == text[-1] == '"':
                text = json.loads(text)
            rules.append(text)
    return rules


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    host, out = sys.argv[1], os.path.expanduser(sys.argv[2])

    uci = {}
    for name in ("system", "network", "dhcp", "wireless", "firewall"):
        uci.update(parse_uci_show(ssh(host, f"uci show {name}")))

    def get(key, option, default=None):
        return uci.get(key, {}).get(option, default)

    site = {
        "router": {"address": get("network.lan", "ipaddr", host)},
        "system": {
            "timezone": get("system.@system[0]", "timezone"),
            "zonename": get("system.@system[0]", "zonename"),
        },
        "lan": {
            "ip": get("network.lan", "ipaddr"),
            "netmask": get("network.lan", "netmask"),
            "dhcp_start": int(get("dhcp.lan", "start", 100)),
            "dhcp_limit": int(get("dhcp.lan", "limit", 150)),
            "leasetime": get("dhcp.lan", "leasetime", "12h"),
        },
        "wan": {key: get("network.wan", opt) for key, opt in
                (("proto", "proto"), ("ip", "ipaddr"), ("netmask", "netmask"), ("gateway", "gateway"), ("dns", "dns"))
                if get("network.wan", opt) is not None},
        "wifi": {
            "country": get("wireless.wifi0", "country"),
            "networks": {
                section: {"ssid": get(f"wireless.{section}", "ssid"), "key": get(f"wireless.{section}", "key")}
                for section in WIFI_SECTIONS if f"wireless.{section}" in uci
            },
        },
        "hosts": [],
        "work": {"peers": []},
        "ssh_authorized_keys": [k for k in ssh(host, "cat /etc/dropbear/authorized_keys 2>/dev/null").splitlines()
                                if k.strip() and not k.startswith("#")],
        "adguard": {"user_rules": adguard_user_rules(ssh(host, "cat /etc/AdGuardHome/config.yaml 2>/dev/null"))},
    }

    for key, options in uci.items():
        if key.startswith("dhcp.") and uci.get(key + "/type") == "host" and options.get("name"):
            macs = options.get("mac", [])
            site["hosts"].append({"name": options["name"], "ip": options.get("ip"),
                                  "macs": [macs] if isinstance(macs, str) else macs})
    site["hosts"].sort(key=lambda h: h["name"])

    for key, options in uci.items():
        match = re.fullmatch(r"firewall\.work_(.+)_out", key)
        if match and options.get("dest_ip"):
            site["work"]["peers"].append({"name": match.group(1), "ip": options["dest_ip"]})

    os.makedirs(os.path.dirname(out), mode=0o700, exist_ok=True)
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump(site, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.chmod(out, 0o600)

    networks = site["wifi"]["networks"]
    print(f"wrote {out} (mode 600)")
    print(f"  wifi networks: {', '.join(networks)}; keys present: "
          f"{sum(1 for n in networks.values() if n.get('key'))}/{len(networks)}")
    print(f"  static hosts: {', '.join(h['name'] for h in site['hosts'])}")
    print(f"  work peers: {', '.join(p['name'] for p in site['work']['peers']) or 'none'}")
    print(f"  ssh keys: {len(site['ssh_authorized_keys'])}, adguard user rules: {len(site['adguard']['user_rules'])}")


if __name__ == "__main__":
    main()
