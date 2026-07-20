# HomeVoice Server

**Local-first** voice-assistant server for ESP32 boards. Runs on your PC/LAN:
FunASR (ASR) + Silero (VAD) + VOICEVOX or Piper (TTS) + Ollama or optional Claude (LLM text only).

Companion firmware: **[homevoice-esp32](https://github.com/YOUR_GITHUB_USER/homevoice-esp32)**.

Forked from [xiaozhi-esp32-server](https://github.com/xinnan-tech/xiaozhi-esp32-server) (MIT),
slimmed for privacy (no China cloud providers, no chat upload, no manager console).

## Docs

| Guide | Contents |
|-------|----------|
| [Getting started](docs/GETTING_STARTED.md) | Install from zero (host + link to board) |
| [Hardware](docs/HARDWARE.md) | What you need on the desk |
| [Hardware / network setup](docs/HARDWARE_SETUP.md) | LAN IP, firewall, WSL notes |
| [Architecture](docs/ARCHITECTURE.md) | Pipeline diagram |
| [OTA](docs/OTA.md) | Serve firmware & wake-word model |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | ASR garbage, reminders, TTS, IP drift |
| [Vietnamese branch](VIETNAMESE.md) | Optional VI ASR/TTS loop |

## Default stack

| Role | Default | Notes |
|------|---------|-------|
| ASR | FunASR / SenseVoice (local) | ~900 MB model (auto-download) |
| TTS | VOICEVOX (local) | Japanese; bind `0.0.0.0:50021` |
| LLM | **Ollama** (local) | Opt-in `ClaudeLLM` for higher quality (text only leaves the LAN) |
| VAD | Silero (local) | |

## Quick start

```bash
git clone https://github.com/YOUR_GITHUB_USER/homevoice-server.git
cd homevoice-server
python3.10 -m venv .venv && source .venv/bin/activate   # or conda
pip install -r requirements.txt
cp data/.config.yaml.example data/.config.yaml
# edit: <YOUR_SERVER_IP>, LLM, VOICEVOX host, timezone, weather, persona
# start VOICEVOX on :50021 and (if local LLM) Ollama on :11434
python app.py
# or: ./start.sh
```

Point the board’s `CONFIG_OTA_URL` at `http://<YOUR_SERVER_IP>:8003/xiaozhi/ota/`.

**Never commit** `data/.config.yaml` (API keys). Only `data/.config.yaml.example` is tracked.

## License & attribution

MIT. Based on xiaozhi-esp32-server by xinnan-tech. Not affiliated with Freenove or Xiaozhi commercial services.
