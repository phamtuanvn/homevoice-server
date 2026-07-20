# Hardware (server side)

The server is software. Physical pieces you still need:

| Piece | Why |
|-------|-----|
| PC / mini-PC on the same LAN as the board | Runs this repo + VOICEVOX (+ optional Ollama) |
| ESP32-S3 board with [homevoice-esp32](https://github.com/YOUR_GITHUB_USER/homevoice-esp32) | Mic / speaker endpoint |
| 2.4 GHz Wi-Fi | Board radio |
| (Recommended) Freenove Media Kit 1.14" **or** DIY INMP441+MAX98357 | See firmware [HARDWARE.md](https://github.com/YOUR_GITHUB_USER/homevoice-esp32/blob/master/docs/HARDWARE.md) |

### Host sizing

| LLM choice | Rough host need |
|------------|-----------------|
| Ollama 7–8B | ≥ 8–16 GB RAM free; CPU OK, GPU optional |
| Claude only | Light — ASR+TTS are the heavy local parts |

VOICEVOX engine is a separate ~1 GB install (not bundled).
