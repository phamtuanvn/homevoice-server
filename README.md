# Local Voice Assistant Server (autonomous fork)

A privacy-hardened, dependency-slimmed fork of
[xiaozhi-esp32-server](https://github.com/xinnan-tech/xiaozhi-esp32-server) for running a
**fully local** voice assistant that talks to an ESP32(-S3) device over WebSocket.

The goal of this fork: an **open, auditable server with no Chinese cloud services, no telemetry,
and no baked-in third-party keys** — while keeping the proven audio/LLM pipeline of the original.

## Clean stack

| Role | Default | Notes |
|------|---------|-------|
| ASR  | **FunASR** (local) | speech-to-text on-device, no cloud |
| TTS  | **VOICEVOX** (local) | runs the VOICEVOX engine on the host |
| LLM  | **Ollama** (local, default) | offline; `ClaudeLLM` is an opt-in for higher quality |
| VAD  | **Silero** (local) | voice activity detection |

The only outbound network call in the default setup is to your **local Ollama**. If you opt in to
`ClaudeLLM`, text (not audio) goes to the Anthropic API — Anthropic does not train on API data.

## What was removed vs. upstream

Compared to the original project this fork **deletes**, not just disables:

- **`manager-api` + `manager-web` console** (the backend that chat/telemetry upload targets).
- **Chat-history upload / telemetry** — `reportHandle.report()` is hard-disabled at the single
  choke-point, so text/audio can never be uploaded even if a `manager-api` block is configured.
- **~30 unused cloud providers** (Aliyun / Volcengine / Tencent / Baidu / ByteDance ASR & TTS,
  ChatGLM / Qwen / DeepSeek / Coze / Dify LLM, …). Kept: FunASR, VOICEVOX, Claude, Ollama, Silero.
- **China-centric plugins** — news (chinanews/newsnow), Chinese weather (qweather + IP-whois),
  Home Assistant, music. Kept: `get_time`, `get_weather_local` (Open-Meteo), `set_reminder`,
  `handle_exit_intent`.
- A **real qweather API key** that upstream ships baked into `config.yaml`.

## Extra feature: reminder scheduler

`core/handle/reminder.py` lets the server push a spoken reminder to the device at a scheduled time
(fixed schedule in config, or set by voice via the `set_reminder` tool). See `data/.config.yaml`
`reminders:` block. Requires firmware that keeps the audio channel open while idle.

## Requirements

This is the **server** half. You also need the companion **firmware** flashed onto a board, plus a
couple of external services the repo cannot bundle:

| What | Why | Notes |
|------|-----|-------|
| A device running the firmware | the mic/speaker endpoint | ESP32-S3 + I2S mic (INMP441) + I2S amp (MAX98357). See the firmware repo. |
| Python 3.10+ | runs this server | a virtualenv or conda env is recommended |
| **VOICEVOX engine** | text-to-speech | separate ~1 GB app, exposes `:50021`. Japanese voices. (Swap the TTS provider for another engine if you prefer.) |
| An **LLM** | the "brain" | either an **Anthropic API key** (`ClaudeLLM`, paid, best quality) **or** local **Ollama** (`OllamaLLM`, free, no key) |
| FunASR model | speech-to-text | ~900 MB, **auto-downloads** on first run — nothing to do |

The default pipeline is fully local except the LLM. With `OllamaLLM` selected, **nothing leaves your
network**. With `ClaudeLLM`, only text (never audio) goes to Anthropic.

## Installation

```bash
# 1. Get the code
git clone <this-repo-url> && cd xiaozhi-server

# 2. Python deps (use a venv/conda env)
pip install -r requirements.txt

# 3. Create your config from the example, then edit it
cp data/.config.yaml.example data/.config.yaml
#   -> set <YOUR_SERVER_IP>, your LLM (Claude key or Ollama), VOICEVOX host,
#      weather coordinates, timezone, wake word, persona language.

# 4. Start the external services
#    - VOICEVOX engine on :50021  (must bind 0.0.0.0 so the server can reach it)
#    - Ollama on :11434           (only if you chose OllamaLLM)

# 5. Run the server
python app.py
```

On start you should see the OTA / vision / WebSocket addresses printed. Point the board's server
address at the WebSocket URL. Say the wake word ("Hi, ESP" by default) and talk.

## Configuration

Everything is driven by `data/.config.yaml` (your copy of the example), merged over the tracked
`config.yaml` defaults. The example file documents every field inline. The choices you'll most
likely change:

- **`selected_module.LLM`** — `ClaudeLLM` (cloud) vs `OllamaLLM` (local).
- **`server.weather` / `timezone_offset`** — your location and clock.
- **`active_persona` + `personas`** — the bot's character. The persona language must match your
  ASR `language` and TTS voice (the example ships a Japanese persona for VOICEVOX).
- **`wakeup_words`** — must exactly match what the firmware sends after punctuation stripping.
- **`reminders.schedule`** — timed spoken reminders.

`data/` (except this one example), `models/`, `tmp/`, and `firmware/*.bin` are git-ignored
(secrets, weights, artifacts) — never commit your real `data/.config.yaml`.

## Credits & license

Forked from **xiaozhi-esp32-server** (© 2025 xinnan-tech, MIT). This fork is MIT-licensed; see
[LICENSE](LICENSE). Wake-word (esp-sr) and the ESP-IDF audio stack on the device side are
Espressif components and run entirely on-device.
