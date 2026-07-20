# Architecture (server)

```
Board  --Opus/WS-->  VAD (Silero) --> ASR (FunASR)
                                      --> Intent / tools
                                      --> LLM (Ollama | Claude)
                                      --> TTS (VOICEVOX | Piper)
         <--Opus/WS--
                |
         HTTP :8003  OTA firmware + srmodels, vision MCP
```

Privacy defaults:

- No chat-history upload (hard-disabled).  
- No China cloud provider stack.  
- Weather via Open-Meteo coordinates only (optional).  
- Claude opt-in: **text** (and vision images if enabled) leave the LAN; audio stays local.
