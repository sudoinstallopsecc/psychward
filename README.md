# Psych Ward — User Guide

Psych Ward is a privacy suite for Linux that combines Tor and DNSCrypt to provide anonymous browsing, DNS traffic monitoring, and a firewall kill switch. This guide explains how to install and use the application through its graphical interface.

## Overview

The application coordinates three components on the local machine:

- Tor, used as a transparent proxy for network traffic.
- DNSCrypt, used to encrypt DNS resolution.
- A local DNS observer and an iptables-based kill switch, used to monitor DNS queries and to block traffic that would otherwise bypass Tor.

All of these components run as local system services. The application itself acts as a controller and a monitoring dashboard; it does not route traffic through any third-party server beyond the public Tor network and the DNSCrypt resolver you configure.

## Requirements

Before installing, make sure the following are available on the system:

- Linux with `systemd` and `polkit` installed.
- Tor, version 0.4.0 or later.
- `dnscrypt-proxy`.
- Python 3.11 or later.
- `iptables` and `ip6tables`.

These dependencies are declared in the Debian package and will be installed automatically when the package is built and installed as described below.

## Installation

Psych Ward is distributed as a Debian package.

### Option 1: Prebuilt package (recommended)

Download the latest release and install it directly with `apt`:

```
curl -LO https://github.com/sudoinstallopsecc/psychward/releases/latest/download/psych-ward.deb
sudo apt install ./psych-ward.deb
```

`apt` resolves and installs any missing system dependencies automatically.

### Option 2: Build from source

This method is intended for developers and contributors who want to build the package themselves.

1. Clone the repository and enter the project directory:

   ```
   git clone https://github.com/sudoinstallopsecc/psychward.git
   cd psychward
   ```

2. Run the build script:

   ```
   ./build-deb.sh
   ```

   This produces a file named `psych-ward_<version>_amd64.deb` in the project root.

3. Install the package with your usual package manager, for example:

   ```
   sudo dpkg -i psych-ward_1.1.1_amd64.deb
   sudo apt-get install -f
   ```

   The second command resolves any missing system dependencies.

### After installation

During installation, the package creates a dedicated system user named `psychward`, sets up an isolated Python virtual environment under `/usr/lib/psych-ward`, and registers the `psych-ward-tor` and `psych-ward-dnscrypt` systemd units.

Once installed, the application is available as `psych-ward` from the terminal and also appears in the desktop application menu under the name "Psych Ward". Running `psych-ward` always opens the graphical interface — there is no separate command-line mode.

## Graphical Interface

The interface is organized into a sidebar with three sections.

### Dashboard

The landing page, and the only place the live connection is shown — everything about the current privacy path lives here in one scrollable view:

- **Connection**: real state of Tor and DNSCrypt, the connect/disconnect control, and a warning banner for anything that needs attention.
- **Route**: the current three-hop circuit (entry/middle/exit), with each relay's real address where available.
- **Identity**: a fingerprint derived from the current circuit's relay path, the exit relay's IP and country, the time of the last identity rotation, the DNS resolver in use, and a protections checklist (encrypted DNS resolution and kill switch state — not browser-level claims, since this is a system proxy, not a browser, so it cannot report on canvas/WebRTC/timezone fingerprinting).
- **Health**: built circuit count, total bytes transferred, and circuit age.
- **Quick actions**: request a new identity, clear the local DNS log, and arm or disarm the kill switch.
- **DNS queries**: domains resolved locally through the encrypted resolver, filterable by name.

### Settings

Real toggles only: connect automatically on launch, rotate identity every hour, and whether to show a tray notification when the window is minimized.

### Logs

A running log of service events and the results of privileged actions (starting/stopping services, applying firewall rules), filterable by level. Activity is also persisted to disk (see Logs and Data below).

### System Tray

Closing the main window minimizes it to the tray rather than quitting; use the tray menu or the Dashboard's disconnect action to actually stop the privacy services.

## The Firewall Kill Switch

Psych Ward can apply a set of `iptables` and `ip6tables` rules that redirect all outgoing traffic through Tor and block traffic that does not go through it, commonly referred to as a kill switch. This is the mechanism that actually routes the system's traffic through Tor — Tor and DNSCrypt running on their own only expose local proxies, they don't redirect anything by themselves. Because modifying firewall rules requires administrative privileges, this action is performed through Polkit: the first time the kill switch is applied or removed, you will be prompted by your desktop's standard authentication dialog. No password or token is requested directly by the application itself.

Connecting from the Dashboard arms the kill switch automatically as part of the same action, so pressing Connect is enough to be fully protected; the KILL SWITCH quick action remains available to disarm it manually without disconnecting, or to re-arm it if it was disabled. The kill switch is also removed automatically when the privacy services are stopped, so the system returns to its normal network configuration.

## Logs and Data

Activity events are written to a rotating log file on disk, independent of the in-memory log shown in the Logs section. The log directory follows the XDG Base Directory convention:

- `$XDG_STATE_HOME/psych-ward/activity.log` if `XDG_STATE_HOME` is set.
- `~/.local/state/psych-ward/activity.log` otherwise.

The log file is rotated automatically once it reaches approximately one megabyte, keeping up to three backup files.

## Uninstallation

To remove the application:

```
sudo apt-get remove psych-ward
```

This stops the services and removes any active firewall rules. To also remove the dedicated system user and any service data under `/var/lib/psych-ward`, purge the package instead:

```
sudo apt-get purge psych-ward
```

## Troubleshooting

- If `start` reports an error for either Tor or DNSCrypt from the Dashboard, check the corresponding systemd unit for details, for example `journalctl -u psych-ward-tor.service`.
- If a privileged action such as applying the firewall or restarting a service does not complete, confirm that Polkit is installed and that you completed the authentication prompt.
- If the Relays page reports it could not load the directory, start Tor first — the directory is read from the running Tor daemon's own consensus.
