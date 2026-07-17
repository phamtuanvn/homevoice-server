#!/usr/bin/env bash
# egress-unguard.sh — remove the egress guard installed by egress-guard.sh.
# Fully reverts to normal (unrestricted) outbound traffic.
set -euo pipefail
CHAIN=XZ_EGRESS
[ "$(id -u)" = 0 ] || { echo "Run as root: sudo $0"; exit 1; }
iptables -D OUTPUT -j "$CHAIN" 2>/dev/null || true
iptables -F "$CHAIN" 2>/dev/null || true
iptables -X "$CHAIN" 2>/dev/null || true
echo "Egress guard removed (outbound traffic unrestricted)."
