# Dotfiles

This repository contains my personal dotfiles and development environment configuration, managed with Ansible for easy deployment across multiple systems and operating systems.

## Overview

This repository uses Ansible roles to deploy and manage dotfiles. This approach provides several benefits:

- **OS-specific configurations**: Automatically generates appropriate configs for different operating systems (Linux, macOS)
- **Template-based**: Uses Jinja2 templates to create clean configuration files without runtime conditionals
- **Idempotent**: Can be run multiple times safely
- **Modular**: Each tool has its own role for easy management
- **Secure**: Sensitive variables can be encrypted with Ansible Vault

## Available Roles

| Role | Description |
|------|-------------|
| `system` | System-level configuration and packages (desktop and server) |
| `neovim` | Neovim text editor configuration |
| `tmux` | Terminal multiplexer configuration |
| `starship` | Starship prompt (shared by fish and zsh) |
| `zsh` | Zsh shell with modern tools (fzf, zoxide, antidote) |
| `fish` | Fish shell configuration |
| `firewall` | UFW firewall configuration (desktop) |
| `streamdeck` | Stream Deck scripts for monitor management |
| `zsa` | ZSA keyboard (ErgoDox/Moonlander) udev rules |
| `iptables` | Server firewall via iptables-persistent, default-deny inbound |
| `mariadb` | Locks MariaDB's listening socket to loopback |
| `bind9` | Disables DNS recursion (prevents open-resolver abuse) |
| `fail2ban` | Ban-time/recidive-jail hardening on top of the package defaults |
| `unattended_upgrades` | Ensures security updates actually auto-apply |
| `flint3` | Restores or checks a GL.iNet (Flint 3) router: Wi-Fi, DHCP, DNS, AdGuard Home, an isolated work network (run with `router.yml`) |

## Prerequisites

- Ansible installed on your system
- Git (for cloning the repository)
- Supported OS: Linux (Fedora, Arch Linux, Debian-based) or macOS

## Quick Start

### 1. Clone the Repository

```bash
git clone <repository-url> ~/dotfiles
cd ~/dotfiles
```

### 2. Run the Playbook

```bash
# Run all roles
ansible-playbook run.yml --ask-become-pass

# Run specific roles with tags
ansible-playbook run.yml --tags zsh,tmux --ask-become-pass

# Run on localhost
ansible-playbook run.yml -i "localhost," --connection=local --ask-become-pass
```

### Available Playbooks

- `run.yml` - Main playbook that runs all roles
- `desktop.yml` - Desktop-specific configuration
- `macos.yml` - macOS-specific configuration
- `router.yml` - Restores or checks the GL.iNet router's configuration over SSH (see [roles/flint3](roles/flint3/README.md); run it with `ANSIBLE_BECOME_ASK_PASS=false`)
- `server.yml` - Server hardening: firewall, MariaDB/BIND lockdown, fail2ban tuning, unattended-upgrades, legacy package purge, SSH hardening

Run it against a remote server (not localhost) by pointing at an inventory with that host, e.g.:

```bash
ansible-playbook server.yml -i "your.server.ip," -u your_user --ask-become-pass
```

## Secrets from Bitwarden

No secrets are stored in this repository. On work machines (not servers), the
`bitwarden_secrets` role reads them from the work Bitwarden account:

| Item | Password | Custom field |
|---|---|---|
| `LLM_Gateway` | API key | `base_url` |

Log in once with `bww login`, then unlock before running a playbook:

```bash
export BW_SESSION="$(bww unlock --raw)"
bww sync
ansible-playbook macos.yml
```

## Configuration

### OS-Specific Variables

The repository includes OS-specific variable files in the `vars/` directory:
- `vars/debian.yml` - Debian-based distributions
- `vars/fedora.yml` - Fedora
- `vars/archlinux.yml` - Arch Linux
- `vars/default.yml` - Default fallback

These are automatically loaded based on your system's distribution.

### Customizing Roles

Each role can be customized by:
1. Overriding variables in the playbook
2. Editing role defaults in `roles/<role-name>/defaults/main.yml`
3. Creating host-specific or group-specific variables in inventory

Example:
```yaml
---
- hosts: all
  roles:
    - role: zsh
      vars:
        zsh_bat_theme: "Nord"
        zsh_project_home: "$HOME/dev/projects/"
```

## Role Documentation

Each role has its own README with detailed documentation:
- [zsh](roles/zsh/README.md)

## Tips

### Running Specific Roles

Use tags to run only specific roles:
```bash
ansible-playbook run.yml --tags zsh
ansible-playbook run.yml --tags "zsh,tmux,neovim"
```

### Dry Run

Test what would change without making actual changes:
```bash
ansible-playbook run.yml --check --diff
```

### Verbose Output

For debugging:
```bash
ansible-playbook run.yml -v    # Verbose
ansible-playbook run.yml -vv   # More verbose
ansible-playbook run.yml -vvv  # Very verbose
```

## License

MIT
