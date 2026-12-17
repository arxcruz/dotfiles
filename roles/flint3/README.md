# flint3 Role

Rebuilds, or checks, the configuration of a GL.iNet router (written for a Flint 3 / GL-BE9300, OpenWrt based). After a factory reset one playbook run brings back the LAN and WAN settings, every SSID with its password, the radio channels and widths, DHCP pools and static hosts, the isolated work network and its firewall rules, AdGuard Home's upstreams, block lists and custom rules, the Bonjour reflector, SSH keys, and the `workport` helper.

It runs on your computer and talks to the router over SSH, so the router needs no Python. It has two modes:

| Mode | What it does |
|---|---|
| `verify` (default) | Changes nothing. Applies the role to a scratch copy of the router's config and lists where the router differs from it. |
| `apply` | Writes the configuration, then restarts the network, firewall, DNS and Wi-Fi. |

## What is where

This repository is public, so nothing personal is in it. The role holds the structure (Wi-Fi widths and channels, the encrypted-DNS upstreams, the block-list URLs, the work-network firewall design, `workport`). Everything personal is **site data**, one JSON document read from `~/.config/flint3/site.json` if that exists, otherwise from the notes of a Bitwarden item named `Flint3` in the personal account:

| In the site data | |
|---|---|
| `lan`, `wan`, `system` | Addresses, DHCP pool, time zone |
| `wifi.networks` | SSID and password of each interface (`wifi2g`, `wifi5g`, `wifi6g`, `wlanmld*`, `work5g`, `work6g`) |
| `hosts` | Static leases: name, IP and every MAC the machine can appear with |
| `work.peers` | Machines the work network may reach, both ways, on any port |
| `ssh_authorized_keys` | Public keys that may log in |
| `adguard.user_rules` | Your custom AdGuard filtering rules |

[`site.example.json`](site.example.json) shows the shape with placeholder values.

### Build it from the router you have now

```bash
python3 roles/flint3/files/capture_site.py 192.168.1.1 ~/.config/flint3/site.json
```

It reads the running router, writes the file with mode 0600 and prints no secrets. Run it again after changing something in the router's own web interface, then store it in Bitwarden:

```bash
roles/flint3/files/store_site.sh        # asks for your Bitwarden master password
```

The script creates the `Flint3` secure note in your personal account, or updates it if it already exists, then reads it back and checks it matches the file. It prints no secret.

With the Bitwarden item in place the local file is optional: delete it and the role reads Bitwarden instead.

## Day to day: is the router still as it should be?

```bash
ANSIBLE_BECOME_ASK_PASS=false ansible-playbook router.yml
```

The repository's `ansible.cfg` asks for a sudo password on every run; this playbook doesn't need one, so turn that off as above. The output says `Router settings: in sync` and `Overall: everything matches the role`, or lists exactly which sections differ. Passwords in the output are masked. Add `-e flint3_fail_on_drift=true` to make a difference an error, for a scheduled check.

## After a factory reset

1. Reset the router and open its web interface (`192.168.8.1` by default). Set the admin password. This is the one thing the role can't restore, and it is also the SSH password until a key is in place.
2. Connect this computer to a **LAN port with a cable**. The role changes the router's address and restarts its Wi-Fi at the end.
3. Put your SSH key on the router once, using the admin password:
   ```bash
   ssh-add -L | ssh root@192.168.8.1 'mkdir -p /etc/dropbear && cat >> /etc/dropbear/authorized_keys && chmod 600 /etc/dropbear/authorized_keys && chmod 700 /etc/dropbear'
   ```
4. Unlock Bitwarden if there's no local site file: `export BW_SESSION="$(bwp unlock --raw)"`.
5. Look first, then apply:
   ```bash
   ANSIBLE_BECOME_ASK_PASS=false ansible-playbook router.yml -e flint3_after_reset=true
   ANSIBLE_BECOME_ASK_PASS=false ansible-playbook router.yml -e flint3_after_reset=true -e flint3_mode=apply
   ```
   `flint3_after_reset` makes it forget the router's old SSH host key. The role finds the router at the address in your site data, or at the factory address if it hasn't been set up yet.
6. The run ends with a verify. If it says the router didn't come back, this computer is still on an address from the old network: replug the cable or renew the DHCP lease, then run verify again.

Parts can be run alone with tags: `flint3_ssh`, `flint3_uci` (network, DHCP, firewall, Wi-Fi), `flint3_adguard`, `flint3_avahi`, `flint3_workdns`, `flint3_workport`, `flint3_reload`.

## How it works

- **Settings** are one idempotent `uci` script, rendered from the site data and run on the router (`templates/uci-restore.sh.j2`). It only sets the options this role manages, never replaces whole files, so the firmware's own settings stay as they are. Static hosts and `work_*` firewall sections are owned by the role: a host you add in the web interface is removed on the next apply unless it is in the site data.
- **Verify** runs the same script against a scratch copy of the config and compares sections by their contents (`files/compare_uci.py`). The router's real configuration is never touched.
- **AdGuard Home's** `config.yaml` is edited as text by `files/adguard_patch.py`, changing only the upstreams, bootstrap servers, enabled block lists and custom rules. Everything else in the file, comments included, stays byte for byte, and a file that already matches is not rewritten.
- **The isolated work network** is its own subnet and firewall zone. Machines on it reach the internet and the router's DHCP, DNS and ping, and the peers named in the site data (both ways, any port), nothing else. All private address ranges are blocked towards the router's WAN side, so an upstream router's network is out of reach too. Bonjour is reflected between the two networks for the service types in `flint3_work_mdns_filters` only.
- **DNS for the work network** is deliberately narrow. Lookups the work network sends to the router are quietly handed to a second, tiny resolver (`/etc/workdns.conf`, run by `/etc/init.d/workdns`, port `flint3_work_dns_port`). It answers for the peers in the site data, say "no such name" for everything else on your network, reverse lookups included, and passes the rest to AdGuard Home. Without it the router's own resolver would tell that network the name of every device on yours. Turn it off with `flint3_work_dns_restricted: false`.
- **`workport`** (`/etc/workport` on the router, wrapper installed in `~/.local/bin`) opens a temporary port from the work network to one machine, and closes it by itself after a few hours:
  ```bash
  workport open 8000                 # work laptop -> the first peer, closes after 4 h
  workport open 3000 printer --hours 2
  workport open 9000 --in            # the other way round
  workport list | close 8000 | closeall
  ```

## Role Variables

The ones you are likely to change. The rest are in `defaults/main.yml`.

| Variable | Default | Description |
|----------|---------|-------------|
| `flint3_mode` | `verify` | `verify` or `apply` |
| `flint3_fail_on_drift` | `false` | Fail when verify finds a difference |
| `flint3_after_reset` | `false` | Forget the router's old SSH host keys |
| `flint3_site_file` | `~/.config/flint3/site.json` | The site data; Bitwarden is read if it doesn't exist |
| `flint3_bitwarden_item` | `Flint3` | The Bitwarden item whose notes hold the site data |
| `flint3_radios` | see defaults | Channel, width and power per radio |
| `flint3_work_enabled` | `true` | Manage the isolated work network |
| `flint3_work_blocked_ranges` | RFC 1918 and link-local | Ranges the work network can't reach through the WAN |
| `flint3_work_dns_restricted` | `true` | Give the work network a DNS that knows only its peers |
| `flint3_adguard_upstreams` | Quad9 and Cloudflare over TLS | AdGuard Home's DNS servers |
| `flint3_ssh_password_auth` | `"on"` | Set `"off"` to require SSH keys (and keep a session open when you do) |
| `flint3_debug` | `false` | Show output that is hidden because it can contain passwords |

## Not managed

The router's admin password, firmware version, AdGuard Home's statistics and anything you set up in the web interface that is not listed above (VPNs, port forwards, parental controls, the guest and IoT networks). Capture and diff the router's config before relying on this for those.

## Example

```yaml
- hosts: localhost
  gather_facts: false
  roles:
    - role: flint3
```
