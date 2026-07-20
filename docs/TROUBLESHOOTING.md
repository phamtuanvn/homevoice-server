# Troubleshooting (server)

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| ASR outputs garbage / mixed scripts | Missing SenseVoice weights | Ensure `models/SenseVoiceSmall` is ~900MB+; re-download via ModelScope |
| Board never connects | Wrong LAN IP / firewall / WSL NAT | Use PC LAN IP; portproxy if WSL |
| No TTS audio | VOICEVOX not reachable | Bind `0.0.0.0`; check URL from server’s network namespace |
| Reminder skipped forever | Busy-skip marks fired early | Known issue: board busy at HH:MM can drop that day’s reminder — check `reminder.py` |
| LLM hangs (Ollama qwen3) | Thinking via OpenAI-compat | Use native `/api/chat` + `think:false` (this fork) |
| Vision fails | VLLM misconfigured | Need `ClaudeVLLM` provider + key; or disable VLLM |

Firmware issues: [homevoice-esp32 troubleshooting](https://github.com/YOUR_GITHUB_USER/homevoice-esp32/blob/master/docs/TROUBLESHOOTING.md).
