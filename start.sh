#!/bin/bash
# Bat xiaozhi server voi tuy chon persona / ngon ngu / giong.
# Vi du:
#   ./start.sh                          # mac dinh (theo data/.config.yaml)
#   ./start.sh --persona robo           # doi tinh cach
#   ./start.sh --persona hakase --lang ja
#   ./start.sh --lang en --speaker 8
#   ./start.sh --oracle                 # noi chuyen tieng Anh voi nguoi lon, nhan vat Oracle (Matrix)
# Persona co san: pipi | robo | hakase | oracle (them trong data/.config.yaml).
# Lang (ngon ngu NGHE - ASR SenseVoice): ja | en | zh | ko | yue | auto  (KHONG co vi).

set -e
PERSONA=""; LANG_CODE=""; SPEAKER=""
while [ $# -gt 0 ]; do
  case "$1" in
    --persona) PERSONA="$2"; shift 2;;
    --lang)    LANG_CODE="$2"; shift 2;;
    --speaker) SPEAKER="$2"; shift 2;;
    --vietnamese) VIETNAMESE=1; shift;;
    --oracle) ORACLE=1; shift;;
    -h|--help)
      echo "Usage: $0 [--vietnamese|--oracle] [--persona pipi|robo|hakase|vi|oracle] [--lang ja|en|zh|ko|yue|vi|auto] [--speaker <id>]"
      echo "  --vietnamese : nghe+noi tieng Viet (Whisper local ASR + Piper TTS + persona vi)"
      echo "  --oracle     : noi chuyen tieng Anh voi nguoi lon (Whisper local ASR + Piper TTS + persona oracle)"
      exit 0;;
    *) echo "Unknown option: $1 (dung -h de xem)"; exit 1;;
  esac
done

# Preset tieng Viet: Whisper (nghe) + Piper (noi) + persona vi. Khong can VOICEVOX.
if [ "${VIETNAMESE:-0}" = 1 ]; then
  export XZ_SELECTED_ASR="WhisperLocalASR"
  export XZ_SELECTED_TTS="PiperVietnameseTTS"
  PERSONA="${PERSONA:-vi}"
  LANG_CODE="${LANG_CODE:-vi}"
fi

# Preset Oracle: Whisper (nghe, en) + Piper (noi, en) + persona oracle. Khong can VOICEVOX.
if [ "${ORACLE:-0}" = 1 ]; then
  export XZ_SELECTED_ASR="WhisperLocalASR"
  export XZ_SELECTED_TTS="PiperEnglishTTS"
  PERSONA="${PERSONA:-oracle}"
  LANG_CODE="${LANG_CODE:-en}"
fi

[ -n "$PERSONA" ]   && export XZ_ACTIVE_PERSONA="$PERSONA"
[ -n "$LANG_CODE" ] && export XZ_ASR_LANGUAGE="$LANG_CODE"
[ -n "$SPEAKER" ]   && export XZ_TTS_SPEAKER="$SPEAKER"

cd "$(dirname "$0")"

# Secrets (XZ_ANTHROPIC_API_KEY...) live in data/.env, gitignored - not this script.
[ -f data/.env ] && . data/.env

# Canh bao neu VOICEVOX chua len (chi khi KHONG dung Piper - Vietnamese/Oracle khong can VOICEVOX)
if [ "${VIETNAMESE:-0}" != 1 ] && [ "${ORACLE:-0}" != 1 ]; then
  WINHOST=$(ip route 2>/dev/null | awk '/default/{print $3; exit}')
  if [ -n "$WINHOST" ] && ! curl -sf "http://$WINHOST:50021/version" >/dev/null 2>&1; then
    echo "[!] VOICEVOX (:50021) chua thay o $WINHOST -> TTS se loi."
    echo "    Bat o Windows: Start-Process run.exe --host 0.0.0.0 --port 50021 (trong thu muc voicevox)."
  fi
fi

echo "=== Bat server | persona=${PERSONA:-<config>} lang=${LANG_CODE:-<config>} asr=${XZ_SELECTED_ASR:-<config>} tts=${XZ_SELECTED_TTS:-<config>} ==="
echo "    (Ctrl-C de dung. Log hien ngay duoi day.)"
exec /home/tuanp/miniconda3/bin/conda run --no-capture-output -n xz python -u app.py
