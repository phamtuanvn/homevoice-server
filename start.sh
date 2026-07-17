#!/bin/bash
# Bat xiaozhi server voi tuy chon persona / ngon ngu / giong.
# Vi du:
#   ./start.sh                          # mac dinh (theo data/.config.yaml)
#   ./start.sh --persona robo           # doi tinh cach
#   ./start.sh --persona hakase --lang ja
#   ./start.sh --lang en --speaker 8
# Persona co san: pipi | robo | hakase (them trong data/.config.yaml).
# Lang (ngon ngu NGHE - ASR SenseVoice): ja | en | zh | ko | yue | auto  (KHONG co vi).

set -e
PERSONA=""; LANG_CODE=""; SPEAKER=""
while [ $# -gt 0 ]; do
  case "$1" in
    --persona) PERSONA="$2"; shift 2;;
    --lang)    LANG_CODE="$2"; shift 2;;
    --speaker) SPEAKER="$2"; shift 2;;
    -h|--help)
      echo "Usage: $0 [--persona pipi|robo|hakase] [--lang ja|en|zh|ko|yue|auto] [--speaker <voicevox_id>]"
      exit 0;;
    *) echo "Unknown option: $1 (dung -h de xem)"; exit 1;;
  esac
done

[ -n "$PERSONA" ]   && export XZ_ACTIVE_PERSONA="$PERSONA"
[ -n "$LANG_CODE" ] && export XZ_ASR_LANGUAGE="$LANG_CODE"
[ -n "$SPEAKER" ]   && export XZ_TTS_SPEAKER="$SPEAKER"

cd "$(dirname "$0")"

# Canh bao neu VOICEVOX (chay o Windows host) chua len -> TTS se loi
WINHOST=$(ip route 2>/dev/null | awk '/default/{print $3; exit}')
if [ -n "$WINHOST" ] && ! curl -sf "http://$WINHOST:50021/version" >/dev/null 2>&1; then
  echo "[!] VOICEVOX (:50021) chua thay o $WINHOST -> TTS se loi."
  echo "    Bat o Windows: Start-Process run.exe --host 0.0.0.0 --port 50021 (trong thu muc voicevox)."
fi

echo "=== Bat server | persona=${PERSONA:-<config>} lang=${LANG_CODE:-<config>} speaker=${SPEAKER:-<config>} ==="
echo "    (Ctrl-C de dung. Log hien ngay duoi day.)"
exec /home/tuanp/miniconda3/bin/conda run --no-capture-output -n xz python -u app.py
