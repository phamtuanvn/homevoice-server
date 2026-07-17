# Egress guard (network-level privacy lock)

The server code already blocks conversation upload (the `report()` hook is a
no-op) and ships only the local providers you selected. The **egress guard** is
the belt-and-suspenders layer: a host firewall that drops any outbound packet
to anything outside a small allowlist. Even if some dormant/unused provider in
the tree tried to phone home, the packet never leaves the machine.

## What it allows

| Destination | Why |
|---|---|
| loopback + established connections | never interrupts the running server |
| DNS (53), DHCP (67/68) | needed to resolve hostnames |
| LAN / private ranges (10/8, 172.16/12, 192.168/16) | the board, the Windows host (VOICEVOX/Ollama), the WSL subnet |
| TCP 443 → `api.anthropic.com` | Claude LLM + vision |
| TCP 443 → `api.open-meteo.com`, `geocoding-api.open-meteo.com` | weather |
| **anything else outbound** | **DROPPED** |

## Requirements

- `iptables` in WSL: `sudo apt-get install -y iptables`
- root (sudo). In this Claude Code session you can run a command as yourself by
  typing it with a leading `!` in the prompt.

## Apply (with a safety net)

The guard is designed to apply cleanly on a **running** server (it keeps
established connections and allows the resolved Anthropic IPs). Still, the first
time, use an auto-revert net so a mistake self-heals after 90s:

```bash
# auto-revert after 90s unless you cancel it
sudo bash -c '( sleep 90 && bash scripts/egress-unguard.sh ) & echo "auto-revert armed (PID $!)"'
sudo bash scripts/egress-guard.sh
```

Then confirm the bot still works (ask it something; it should reach Claude). If
all good, cancel the auto-revert:

```bash
sudo pkill -f egress-unguard.sh   # keep the guard
```

If the bot breaks, do nothing — it reverts itself in 90s (or run
`sudo bash scripts/egress-unguard.sh` immediately).

## Remove

```bash
sudo bash scripts/egress-unguard.sh
```

## Notes / caveats

- **Not persistent.** WSL firewall rules are lost on `wsl --shutdown`. Re-run
  the guard after a restart, or add it to the top of `start.sh`.
- **Anthropic IP rotation.** Anthropic sits behind Cloudflare with rotating IPs.
  The guard pins the IPs resolved *at apply time*. If, after some hours, the bot
  loses Claude (new IP not in the set), just re-run `egress-guard.sh` to refresh,
  or apply once with `sudo LOOSE=1 bash scripts/egress-guard.sh` — LOOSE allows
  *all* outbound 443 (still blocks non-HTTPS exfiltration and non-443 callbacks;
  weaker but immune to rotation).
- **What it does NOT do.** It doesn't inspect payloads or block the allowlisted
  hosts themselves — it's a destination allowlist, not a DLP. Combined with the
  code-level upload block, it's a strong practical privacy floor.
- Dropped packets are logged (rate-limited) with prefix `XZ_EGRESS_DROP` — check
  `dmesg | grep XZ_EGRESS_DROP` to see what tried to leave.
