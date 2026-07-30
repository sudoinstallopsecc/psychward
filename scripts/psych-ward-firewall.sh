#!/bin/bash
set -euo pipefail
PATH='/usr/sbin:/usr/bin:/sbin:/bin'

TRANS_PORT=19040
DNS_PORT=53535
SNIFFER_PORT=15353
CHAIN="PSYCHWARD"
STATE_DIR="/run/psych-ward-firewall"
STATE_FILE="$STATE_DIR/firewall-state"

ACTION="${1:-help}"
shift || true
TOR_UID=""

while [ "$#" -gt 0 ]; do
    case "$1" in
        --tor-uid)
            TOR_UID="${2:-}"
            shift 2
            ;;
        --trans-port)
            TRANS_PORT="${2:-}"
            shift 2
            ;;
        --dns-port)
            DNS_PORT="${2:-}"
            shift 2
            ;;
        --sniffer-port)
            SNIFFER_PORT="${2:-}"
            shift 2
            ;;
        *)
            echo "Unknown option: $1" >&2
            exit 1
            ;;
    esac
done

is_port() {
    case "$1" in
        ''|*[!0-9]*) return 1 ;;
        *) [ "$1" -ge 1 ] && [ "$1" -le 65535 ] ;;
    esac
}

apply_ipv6_guard() {
    ip6tables -t filter -N "$CHAIN" 2>/dev/null || ip6tables -t filter -F "$CHAIN"
    ip6tables -t filter -A "$CHAIN" -o lo -j ACCEPT
    ip6tables -t filter -A "$CHAIN" -m owner --uid-owner "$TOR_UID" -j ACCEPT
    ip6tables -t filter -A "$CHAIN" -j DROP
    # Only hook OUTPUT: the owner match used above is only valid for locally
    # generated packets. Hooking FORWARD as well is rejected by the nftables
    # backend (Invalid argument) and isn't needed since this host is a Tor
    # client, not a router.
    ip6tables -t filter -C OUTPUT -j "$CHAIN" 2>/dev/null || ip6tables -t filter -A OUTPUT -j "$CHAIN"
}

remove_ipv6_guard() {
    while ip6tables -t filter -D OUTPUT -j "$CHAIN" 2>/dev/null; do :; done
    while ip6tables -t filter -D FORWARD -j "$CHAIN" 2>/dev/null; do :; done
    ip6tables -t filter -F "$CHAIN" 2>/dev/null || true
    ip6tables -t filter -X "$CHAIN" 2>/dev/null || true
}

case "$ACTION" in
    apply)
        if ! [[ "$TOR_UID" =~ ^[0-9]+$ ]] || ! is_port "$TRANS_PORT" || ! is_port "$DNS_PORT" || ! is_port "$SNIFFER_PORT"; then
            echo "A valid Tor user ID and proxy ports are required" >&2
            exit 1
        fi
        if ! command -v iptables >/dev/null || ! command -v ip6tables >/dev/null; then
            echo "iptables and ip6tables are required to prevent network leaks" >&2
            exit 1
        fi

        # Create custom chains
        iptables -t nat -N "$CHAIN" 2>/dev/null || iptables -t nat -F "$CHAIN"
        iptables -t filter -N "$CHAIN" 2>/dev/null || iptables -t filter -F "$CHAIN"

        # NAT - Exclude Tor user
        iptables -t nat -A "$CHAIN" -m owner --uid-owner $TOR_UID -j RETURN

        # Loopback must remain local; private networks are not exempted.
        iptables -t nat -A "$CHAIN" -d 127.0.0.0/8 -j RETURN

        # NAT - Exclude our proxy ports
        iptables -t nat -A "$CHAIN" -p tcp --dport $TRANS_PORT -j RETURN
        iptables -t nat -A "$CHAIN" -p tcp --dport $DNS_PORT -j RETURN
        iptables -t nat -A "$CHAIN" -p tcp --dport $SNIFFER_PORT -j RETURN
        iptables -t nat -A "$CHAIN" -p udp --dport $DNS_PORT -j RETURN
        iptables -t nat -A "$CHAIN" -p udp --dport $SNIFFER_PORT -j RETURN

        # NAT - Redirect DNS to our sniffer (TCP and UDP, so all queries are monitored)
        iptables -t nat -A "$CHAIN" -p udp --dport 53 -j REDIRECT --to-ports $SNIFFER_PORT
        iptables -t nat -A "$CHAIN" -p tcp --dport 53 -j REDIRECT --to-ports $SNIFFER_PORT

        # NAT - Redirect TCP to Tor TransPort
        iptables -t nat -A "$CHAIN" -p tcp -j REDIRECT --to-ports $TRANS_PORT

        # Apply NAT chain
        iptables -t nat -C OUTPUT -j "$CHAIN" 2>/dev/null || iptables -t nat -A OUTPUT -j "$CHAIN"

        # FILTER - Kill switch chain
        iptables -t filter -A "$CHAIN" -o lo -j ACCEPT
        iptables -t filter -A "$CHAIN" -m owner --uid-owner $TOR_UID -j ACCEPT
        iptables -t filter -A "$CHAIN" -j DROP

        # Strict filtering prevents UDP and existing TCP leaks. FORWARD isn't
        # hooked: the owner match above only applies to locally generated
        # packets, so nftables rejects (Invalid argument) attaching this chain
        # to FORWARD, and this host is a Tor client rather than a router.
        iptables -t filter -C OUTPUT -j "$CHAIN" 2>/dev/null || iptables -t filter -A OUTPUT -j "$CHAIN"
        echo "Strict leak protection ENABLED"

        apply_ipv6_guard

        install -d -o root -g root -m 0755 "$STATE_DIR"
        install -o root -g root -m 0644 /dev/null "$STATE_FILE"

        echo "Firewall applied"
        ;;

    remove)
        while iptables -t nat -D OUTPUT -j "$CHAIN" 2>/dev/null; do :; done
        while iptables -t filter -D OUTPUT -j "$CHAIN" 2>/dev/null; do :; done
        while iptables -t filter -D FORWARD -j "$CHAIN" 2>/dev/null; do :; done
        iptables -t nat -F "$CHAIN" 2>/dev/null || true
        iptables -t filter -F "$CHAIN" 2>/dev/null || true
        iptables -t nat -X "$CHAIN" 2>/dev/null || true
        iptables -t filter -X "$CHAIN" 2>/dev/null || true
        if command -v ip6tables >/dev/null; then
            remove_ipv6_guard
        fi
        rm -f "$STATE_FILE"
        echo "Firewall removed"
        ;;

    status)
        if [ -f "$STATE_FILE" ]; then
            echo "active"
        else
            echo "inactive"
        fi
        ;;

    *)
        echo "Usage: $0 {apply|remove|status} [--tor-uid UID] [--trans-port PORT] [--dns-port PORT] [--sniffer-port PORT]"
        exit 1
        ;;
esac
