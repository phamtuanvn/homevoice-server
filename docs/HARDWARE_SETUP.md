# Network & host setup

## LAN IP the board can reach

In `data/.config.yaml` set:

```yaml
server:
  websocket: ws://<LAN_IP>:8000/xiaozhi/v1/
  vision_explain: http://<LAN_IP>:8003/mcp/vision/explain
  firmware:
    url: http://<LAN_IP>:8003/xiaozhi/firmware.bin
  model:
    url: http://<LAN_IP>:8003/xiaozhi/srmodels.bin
```

`<LAN_IP>` = the PC’s Wi-Fi/Ethernet address (e.g. `192.168.x.y`), **not** `127.0.0.1`.

Open firewall for TCP **8000** and **8003**.

## VOICEVOX

- Run the official engine with `--host 0.0.0.0 --port 50021`.
- Working directory must be the VOICEVOX install folder (especially on Windows).
- From WSL, point TTS URL at the **Windows host** IP (often the `eth0` default gateway inside WSL), not `127.0.0.1`.

## Ollama (optional local LLM)

```bash
OLLAMA_HOST=0.0.0.0 ollama serve
ollama pull qwen3:8b   # or another chat model
```

Set `selected_module.LLM: OllamaLLM` and `base_url` accordingly.

## WSL2 note

WSL2 uses NAT. The ESP32 on Wi-Fi **cannot** dial the WSL eth IP directly. Options:

1. Run the server on **Windows native** Python, or  
2. Keep server in WSL and **portproxy** Windows `8000/8003` → WSL IP (re-run after WSL IP changes).

See also firmware Wi-Fi portal steps in [homevoice-esp32 hardware setup](https://github.com/YOUR_GITHUB_USER/homevoice-esp32/blob/master/docs/HARDWARE_SETUP.md).
