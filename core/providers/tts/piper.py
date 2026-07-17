import os
import uuid
import wave
import asyncio
from datetime import datetime

from piper import PiperVoice
from core.providers.tts.base import TTSProviderBase


class TTSProvider(TTSProviderBase):
    """Piper local TTS (offline, mien phi). Dung cho tieng Viet (vi_VN) hoac ngon ngu khac
    co giong Piper. Nap model .onnx 1 lan trong __init__.
    Config:
      model_path: models/piper/vi_VN-vais1000-medium.onnx   # duong dan model .onnx
      speed: 1.0                                             # >1 = nhanh hon, <1 = cham hon
      output_dir: tmp/
    Tai giong: python -m piper.download_voices vi_VN-vais1000-medium --data-dir models/piper
    """

    def __init__(self, config, delete_audio_file):
        super().__init__(config, delete_audio_file)
        self.model_path = config.get(
            "model_path", "models/piper/vi_VN-vais1000-medium.onnx"
        )
        self.speed = float(config.get("speed", 1.0))
        self.audio_file_type = config.get("format", "wav")
        # Nap model 1 lan. length_scale = 1/speed (Piper: length_scale lon = doc cham).
        self._voice = PiperVoice.load(self.model_path)
        self._syn_config = None
        if self.speed and self.speed != 1.0:
            try:
                from piper.config import SynthesisConfig

                self._syn_config = SynthesisConfig(length_scale=1.0 / self.speed)
            except Exception:
                self._syn_config = None

    def generate_filename(self, extension=".wav"):
        return os.path.join(
            self.output_file,
            f"tts-{datetime.now().date()}@{uuid.uuid4().hex}{extension}",
        )

    def _synth_to_wav(self, text, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with wave.open(path, "wb") as wf:
            self._voice.synthesize_wav(text, wf, syn_config=self._syn_config)

    async def text_to_speak(self, text, output_file):
        try:
            if output_file:
                await asyncio.to_thread(self._synth_to_wav, text, output_file)
            else:
                tmp = self.generate_filename(".wav")
                await asyncio.to_thread(self._synth_to_wav, text, tmp)
                with open(tmp, "rb") as f:
                    data = f.read()
                try:
                    os.remove(tmp)
                except Exception:
                    pass
                return data
        except Exception as e:
            raise Exception(f"Piper TTS synthesis failed: {e}")
