#!/usr/bin/env bash
# egress-guard.sh — restrict this host's OUTBOUND traffic to the LAN plus a
# tiny allowlist of HTTPS hosts. Even if an unused/dormant provider in the tree
# tried to phone home, packets to anything off the allowlist are dropped.
#
# Allowed egress:
#   - loopback + already-established connections (never kills the live server)
#   - DNS / DHCP (needed to resolve the allowlist)
#   - LAN / private ranges (board, Windows host = VOICEVOX/Ollama, WSL subnet)
#   - TCP 443 to the hosts in ALLOW_HOSTS (Anthropic API + Open-Meteo weather)
#   - everything else outbound -> DROP
#
# Requires: iptables + root. Rules live in a dedicated chain (XZ_EGRESS) hooked
# from OUTPUT, so they never clobber other rules and are trivial to remove
# (see egress-unguard.sh). NOT persistent across `wsl --shutdown` — re-run after
# a WSL restart, or call this from start.sh.
#
# Anthropic/Cloudflare rotate IPs: this resolves them at apply time. Re-run to
# refresh (safe/idempotent). Set LOOSE=1 to allow ALL outbound 443 instead of a
# pinned IP set (weaker, but immune to IP rotation) — use if you see the bot
# lose Claude after some hours.
set -euo pipefail

ALLOW_HOSTS=(
  api.anthropic.com
  api.open-meteo.com
  geocoding-api.open-meteo.com
)
# LAN / private ranges always allowed (RFC1918 + loopback).
LAN_CIDRS=(10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 127.0.0.0/8)

CHAIN=XZ_EGRESS
LOOSE="${LOOSE:-0}"

[ "$(id -u)" = 0 ] || { echo "Run as root: sudo LOOSE=$LOOSE $0"; exit 1; }
command -v iptables >/dev/null 2>&1 || {
  echo "iptables not found. Install it first:  sudo apt-get install -y iptables"
  exit 1
}

# (Re)create the chain and hook it from OUTPUT exactly once.
iptables -N "$CHAIN" 2>/dev/null || iptables -F "$CHAIN"
iptables -C OUTPUT -j "$CHAIN" 2>/dev/null || iptables -I OUTPUT 1 -j "$CHAIN"

# 1. loopback + established (keeps the running server's current sockets alive)
iptables -A "$CHAIN" -o lo -j RETURN
iptables -A "$CHAIN" -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
# 2. DNS + DHCP
iptables -A "$CHAIN" -p udp --dport 53 -j RETURN
iptables -A "$CHAIN" -p tcp --dport 53 -j RETURN
iptables -A "$CHAIN" -p udp --dport 67:68 -j RETURN
# 3. LAN / private
for c in "${LAN_CIDRS[@]}"; do iptables -A "$CHAIN" -d "$c" -j RETURN; done
# 4. HTTPS allowlist
if [ "$LOOSE" = 1 ]; then
  iptables -A "$CHAIN" -p tcp --dport 443 -j RETURN
  echo "LOOSE mode: all outbound 443 allowed."
else
  for h in "${ALLOW_HOSTS[@]}"; do
    ips=$(getent ahostsv4 "$h" 2>/dev/null | awk '{print $1}' | sort -u)
    [ -n "$ips" ] || { echo "WARN: could not resolve $h (DNS?)"; continue; }
    for ip in $ips; do
      iptables -A "$CHAIN" -p tcp -d "$ip" --dport 443 -j RETURN
      echo "allow 443 -> $ip ($h)"
    done
  done
fi
# 5. Drop the rest (log a few per minute for debugging)
iptables -A "$CHAIN" -m limit --limit 5/min -j LOG --log-prefix "XZ_EGRESS_DROP "
iptables -A "$CHAIN" -j DROP

echo "Egress guard applied. Allowlist: ${ALLOW_HOSTS[*]} + LAN/private."
