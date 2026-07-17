import os
import time
import numpy as np
from typing import Optional, Tuple, List

from config.logger import setup_logging
from core.providers.asr.base import ASRProviderBase
from core.providers.asr.dto.dto import InterfaceType
from faster_whisper import WhisperModel

TAG = __name__
logger = setup_logging()


class ASRProvider(ASRProviderBase):
    """faster-whisper local ASR (offline). Da ngon ngu, CO tieng Viet (khac FunASR/SenseVoice).
    Config:
      model_size: small        # tiny/base/small/medium/large-v3. 'small' = nen toi thieu cho vi.
      language: auto           # auto = tu do; hoac vi/ja/en/... (ep 1 ngon ngu -> nhanh + on hon)
      device: cpu
      compute_type: int8
      output_dir: tmp/
    Model tu tai ve tu HuggingFace lan dau (small ~500MB).
    """

    def __init__(self, config: dict, delete_audio_file: bool):
        super().__init__()
        self.interface_type = InterfaceType.LOCAL
        self.model_size = config.get("model_size", "small")
        self.language = config.get("language", "auto")
        self.device = config.get("device", "cpu")
        self.compute_type = config.get("compute_type", "int8")
        self.output_dir = config.get("output_dir", "tmp/")
        self.delete_audio_file = delete_audio_file
        os.makedirs(self.output_dir, exist_ok=True)
        logger.bind(tag=TAG).info(
            f"nap faster-whisper model={self.model_size} device={self.device} ({self.compute_type})..."
        )
        self.model = WhisperModel(
            self.model_size, device=self.device, compute_type=self.compute_type
        )

    async def speech_to_text(
        self, opus_data: List[bytes], session_id: str, audio_format="opus"
    ) -> Tuple[Optional[str], Optional[str]]:
        file_path = None
        try:
            if audio_format == "pcm":
                pcm_data = opus_data
            else:
                pcm_data = self.decode_opus(opus_data)
            combined = b"".join(pcm_data)
            if not combined:
                return "", None
            # PCM 16-bit 16kHz mono -> float32 [-1,1] cho whisper
            audio = np.frombuffer(combined, dtype=np.int16).astype(np.float32) / 32768.0
            lang = None if self.language in ("auto", "", None) else self.language
            start = time.time()
            segments, info = self.model.transcribe(audio, language=lang, beam_size=1)
            text = "".join(s.text for s in segments).strip()
            logger.bind(tag=TAG).debug(
                f"Whisper ASR {time.time() - start:.2f}s [{getattr(info, 'language', '?')}]: {text}"
            )
            return text, file_path
        except Exception as e:
            logger.bind(tag=TAG).error(f"Whisper ASR loi: {e}", exc_info=True)
            return "", file_path
