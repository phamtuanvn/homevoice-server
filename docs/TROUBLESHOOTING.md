# Troubleshooting (server)

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| ASR outputs garbage / mixed scripts | Missing SenseVoice weights | Ensure `models/SenseVoiceSmall` is ~900MB+; re-download via ModelScope |
| Board never connects | Wrong LAN IP / firewall / WSL NAT | Use PC LAN IP; portproxy if WSL |
| No TTS audio | VOICEVOX not reachable | Bind `0.0.0.0`; check URL from server’s network namespace |
| Reminder skipped forever | *(Fixed)* Busy-skip used to mark fired before checking busy state | Update to latest — `reminder.py` now marks fired only after committing to speak, so a busy board retries next tick |
| LLM hangs (Ollama qwen3) | Thinking via OpenAI-compat | Use native `/api/chat` + `think:false` (this fork) |
| Vision fails | VLLM misconfigured | Need `ClaudeVLLM` provider + key; or disable VLLM |

Firmware issues: [homevoice-esp32 troubleshooting](https://github.com/phamtuanvn/homevoice-esp32/blob/master/docs/TROUBLESHOOTING.md).
