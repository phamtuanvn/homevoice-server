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
      speed: 1.0            # >1 = nhanh hon, <1 = cham hon
      noise_scale: null     # bien thien tu nhien cua song am (mac dinh model, ~0.667). Tang -> bot deu deu.
      noise_w_scale: null   # bien thien do dai am vi (mac dinh model, ~0.8). Tang -> nhip doc it may moc hon.
      output_dir: tmp/
    Tai giong: python -m piper.download_voices vi_VN-vais1000-medium --data-dir models/piper
    Vi du persona oracle (dieu tiem, bot deu deu): speed 0.82, noise_scale 0.55, noise_w_scale 0.9.
    """

    def __init__(self, config, delete_audio_file):
        super().__init__(config, delete_audio_file)
        self.model_path = config.get(
            "model_path", "models/piper/vi_VN-vais1000-medium.onnx"
        )
        self.speed = float(config.get("speed", 1.0))
        self.noise_scale = config.get("noise_scale")
        self.noise_w_scale = config.get("noise_w_scale")
        self.audio_file_type = config.get("format", "wav")
        # Nap model 1 lan. length_scale = 1/speed (Piper: length_scale lon = doc cham).
        self._voice = PiperVoice.load(self.model_path)
        self._syn_config = None
        needs_config = (
            (self.speed and self.speed != 1.0)
            or self.noise_scale is not None
            or self.noise_w_scale is not None
        )
        if needs_config:
            try:
                from piper.config import SynthesisConfig

                kwargs = {}
                if self.speed and self.speed != 1.0:
                    kwargs["length_scale"] = 1.0 / self.speed
                if self.noise_scale is not None:
                    kwargs["noise_scale"] = float(self.noise_scale)
                if self.noise_w_scale is not None:
                    kwargs["noise_w_scale"] = float(self.noise_w_scale)
                self._syn_config = SynthesisConfig(**kwargs)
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
