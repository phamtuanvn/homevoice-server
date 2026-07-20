# Getting started (server)

End-to-end with the board: also follow  
[homevoice-esp32 Getting Started](https://github.com/YOUR_GITHUB_USER/homevoice-esp32/blob/master/docs/GETTING_STARTED.md).

## 1. Clone & Python env

```bash
git clone https://github.com/YOUR_GITHUB_USER/homevoice-server.git
cd homevoice-server
python3.10 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## 2. Config

```bash
cp data/.config.yaml.example data/.config.yaml
```

Edit at least:

- `<YOUR_SERVER_IP>` / websocket & OTA URLs  
- `timezone_offset`, `weather` coordinates  
- `selected_module.LLM` → `OllamaLLM` (default/local) or `ClaudeLLM` + env/key  
- `active_persona` / language matching ASR+TTS  
- VOICEVOX `url` and `speaker`

## 3. External services

1. Start **VOICEVOX** on `0.0.0.0:50021`  
2. If local LLM: start **Ollama** and pull a model  
3. FunASR weights download on first ASR use (~900 MB)

## 4. Run

```bash
python app.py
# or ./start.sh
```

Logs print WebSocket and OTA base URLs. Confirm OTA:

```bash
curl http://<LAN_IP>:8003/xiaozhi/ota/
```

## 5. Flash / configure the board

Build [homevoice-esp32](https://github.com/YOUR_GITHUB_USER/homevoice-esp32) with  
`CONFIG_OTA_URL=http://<LAN_IP>:8003/xiaozhi/ota/`, flash once, provision Wi-Fi, say **Hi, ESP**.

## 6. Optional: Vietnamese

See [VIETNAMESE.md](../VIETNAMESE.md) (`./start.sh --vietnamese`).
