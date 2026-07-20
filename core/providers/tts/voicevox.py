import os
import uuid
import requests
from datetime import datetime
from core.providers.tts.base import TTSProviderBase


class TTSProvider(TTSProviderBase):
    """VOICEVOX local TTS (tieng Nhat). Goi HTTP 2 buoc: /audio_query -> /synthesis.
    Config:
      url: http://172.27.144.1:50021   # VOICEVOX engine tren Windows host
      speaker: 3                        # 3=Zundamon normal, 1=amaama, 2=Metan...
      speed: 1.0
      volume: 1.0   # volumeScale cua VOICEVOX (>1.0 = to hon). Mac dinh VOICEVOX chi
                     # dung ~43% bien do toi da -> 2.0 (~+6dB) da do khong vo tieng
                     # (0 mau clip / 59392). Firmware volume 100% la unity gain, KHONG
                     # con khuech dai duoc nua -> tang o day thay vi o board.
      output_dir: tmp/
    """

    def __init__(self, config, delete_audio_file):
        super().__init__(config, delete_audio_file)
        self.url = config.get("url", "http://127.0.0.1:50021").rstrip("/")
        self.speaker = int(config.get("speaker", 3))
        self.speed = float(config.get("speed", 1.0))
        self.volume = float(config.get("volume", 1.0))
        self.audio_file_type = config.get("format", "wav")

    def generate_filename(self, extension=".wav"):
        return os.path.join(
            self.output_file,
            f"tts-{datetime.now().date()}@{uuid.uuid4().hex}{extension}",
        )

    async def text_to_speak(self, text, output_file):
        try:
            q = requests.post(
                f"{self.url}/audio_query",
                params={"text": text, "speaker": self.speaker},
                timeout=self.tts_timeout,
            )
            q.raise_for_status()
            query = q.json()
            query["speedScale"] = self.speed
            query["volumeScale"] = self.volume
            s = requests.post(
                f"{self.url}/synthesis",
                params={"speaker": self.speaker},
                json=query,
                timeout=30,
            )
            s.raise_for_status()
            audio_bytes = s.content
            if output_file:
                os.makedirs(os.path.dirname(output_file), exist_ok=True)
                with open(output_file, "wb") as f:
                    f.write(audio_bytes)
            else:
                return audio_bytes
        except Exception as e:
            raise Exception(f"VOICEVOX TTS request failed: {e}")
