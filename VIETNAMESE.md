# vietnamese branch — Vietnamese (hear + speak), fully local

Adds a **local Vietnamese loop** to the assistant: it hears Vietnamese, thinks (Claude), and speaks
Vietnamese — all without cloud STT/TTS (only the LLM text goes to Anthropic, same as the JP build).

`master` stays Japanese/local; this branch only *adds* Vietnamese providers.

## Pieces
| Role | Provider | Notes |
|------|----------|-------|
| ASR (hear) | **faster-whisper** (`whisper_local`) | multilingual incl. Vietnamese; `small` model (~500MB), CPU |
| TTS (speak) | **Piper** (`piper`) | local Vietnamese voice `vi_VN-vais1000-medium` (~63MB) |
| LLM | Claude | persona `vi` replies in Vietnamese |

## One-time setup
```bash
pip install -r requirements.txt        # piper-tts + faster-whisper
python -m piper.download_voices vi_VN-vais1000-medium --data-dir models/piper
# (the whisper 'small' model auto-downloads on first run)
```

## Run
```bash
./start.sh --vietnamese
```
This sets ASR=WhisperLocalASR, TTS=PiperVietnameseTTS, persona=vi, lang=vi via env overrides —
**without editing data/.config.yaml** (so `master` on the same machine is unaffected).

Speak Vietnamese to the board after the wake word. Try: "Kể chuyện cho con nghe", "Đố vui đi".

## Notes / limits
- **Accuracy:** `small` transcribes clean Vietnamese well; child speech is harder. Bump to
  `medium` in `config.yaml` (WhisperLocalASR.model_size) for better accuracy at the cost of CPU speed.
- **No VOICEVOX needed** for Vietnamese (Piper does the voice). VOICEVOX is only for the JP build.
- Piper voice model + whisper model live under `models/` (git-ignored). Re-download with the commands above.
- Verified locally: Piper synth → Whisper transcribe round-trips Vietnamese correctly; provider `to_tts`
  produces opus frames; `WhisperLocalASR` returns Vietnamese text from PCM.
