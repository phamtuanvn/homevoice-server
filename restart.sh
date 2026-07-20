#!/usr/bin/env bash
# restart.sh — reliably (re)start the server, detached, so it survives the
# launching shell exiting. Handles the two common gotchas:
#   - conda is often not on PATH in a non-interactive shell -> use its full path
#   - a foreground/`& disown` start can die -> nohup + detach, log to ~/boot.log
#
# Usage (from Windows, or a WSL terminal):
#   wsl -d Ubuntu bash ~/xiaozhi-server/main/xiaozhi-server/restart.sh
# or inside WSL:
#   bash restart.sh
set -u

CONDA=/home/tuanp/miniconda3/bin/conda
ENV=xz
DIR=~/xiaozhi-server/main/xiaozhi-server
LOG=~/boot.log

# 1. Stop any running instance (the [a]pp.py trick avoids self-matching)
pkill -f '[a]pp.py' 2>/dev/null && echo "stopped old instance" || echo "no old instance"
sleep 2

# 2. Start detached
cd "$DIR" || { echo "server dir not found: $DIR"; exit 1; }
# Secrets (XZ_ANTHROPIC_API_KEY...) live in data/.env, gitignored - not this script.
[ -f data/.env ] && . data/.env
nohup "$CONDA" run --no-capture-output -n "$ENV" python -u app.py \
  </dev/null > "$LOG" 2>&1 &
disown
echo "starting... (log: $LOG)"

# 3. Wait for the ports to come up
for i in $(seq 1 20); do
  sleep 1
  if ss -ltn 2>/dev/null | grep -qE ':8000|:8003'; then
    echo "OK — server is up and listening on 8000 + 8003"
    exit 0
  fi
done
echo "WARN: ports not up after 20s. Last log lines:"
tail -15 "$LOG"
exit 1
