# OTA (server)

Place artifacts under `firmware/` (git-ignored `*.bin`):

| File | Config block |
|------|----------------|
| `firmware/xiaozhi.bin` | `server.firmware.version` / `url` / `path` |
| `firmware/srmodels.bin` | `server.model.version` / `url` / `path` |

Routes (when enabled in this fork):

- `GET /xiaozhi/ota/` — JSON with websocket + firmware metadata  
- `GET /xiaozhi/firmware.bin`  
- `GET /xiaozhi/srmodels.bin`

Bump **version strings** whenever you replace a bin so devices download again.  
Firmware side: [homevoice-esp32 OTA](https://github.com/YOUR_GITHUB_USER/homevoice-esp32/blob/master/docs/OTA.md).
