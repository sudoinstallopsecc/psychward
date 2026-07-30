#!/bin/bash
set -euo pipefail
# This runs as root through pkexec. pkexec already sanitises the environment,
# but pin PATH and clear PYTHONPATH here too so the root interpreter can never
# be steered at attacker-controlled modules by an inherited environment.
PATH='/usr/sbin:/usr/bin:/sbin:/bin'
unset PYTHONHOME PYTHONSTARTUP LD_PRELOAD LD_LIBRARY_PATH

TOR_UNIT='psych-ward-tor.service'
DNSCRYPT_UNIT='psych-ward-dnscrypt.service'
APP_DIR='/usr/lib/psych-ward'

case "${1:-}" in
    start-all)
        systemctl start "$TOR_UNIT" "$DNSCRYPT_UNIT"
        ;;
    stop-all)
        systemctl stop "$DNSCRYPT_UNIT" "$TOR_UNIT"
        ;;
    daemon)
        cd "$APP_DIR"
        export PYTHONPATH="$APP_DIR"
        exec "$APP_DIR/venv/bin/python3" -u -m src.service_daemon
        ;;
    *)
        echo "Usage: $0 {start-all|stop-all|daemon}" >&2
        exit 1
        ;;
esac