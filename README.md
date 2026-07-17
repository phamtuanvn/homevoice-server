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

## Quick start

1. Copy `config.yaml` → `data/.config.yaml` and fill in your choices (do **not** commit `data/`).
2. Install deps: `pip install -r requirements.txt`.
3. Start your local services: VOICEVOX engine (:50021) and Ollama (:11434), or set `ClaudeLLM`.
4. Run: `python app.py`.

`data/`, `models/`, `tmp/`, and `firmware/*.bin` are git-ignored (secrets, weights, artifacts).

## Credits & license

Forked from **xiaozhi-esp32-server** (© 2025 xinnan-tech, MIT). This fork is MIT-licensed; see
[LICENSE](LICENSE). Wake-word (esp-sr) and the ESP-IDF audio stack on the device side are
Espressif components and run entirely on-device.
