import anthropic

from config.logger import setup_logging
from core.providers.vllm.base import VLLMProviderBase

TAG = __name__
logger = setup_logging()


class VLLMProvider(VLLMProviderBase):
    """Claude (Anthropic) vision provider.

    Phan tich anh camera bang Claude (mac dinh Haiku - re). Dung chung API key voi LLM Claude.
    Interface (base.py): response(question, base64_image) -> str (DONG BO, tra ve chuoi).
    Anthropic KHONG train tren du lieu API -> anh camera cua be khong bi dung de train.
    Chi ton token KHI be hoi (goi tool vision), khong chup/gui lien tuc.
    """

    def __init__(self, config):
        self.model_name = config.get("model_name", "claude-haiku-4-5")
        self.max_tokens = int(config.get("max_tokens", 512))
        api_key = config.get("api_key")
        kwargs = {"api_key": api_key}
        base_url = config.get("base_url")
        if base_url:
            kwargs["base_url"] = base_url
        self.client = anthropic.Anthropic(**kwargs)
        # Anh camera ESP32 gui len la JPEG. Doi 'image/png' neu firmware chup PNG.
        self.media_type = config.get("media_type", "image/jpeg")
        # Ngon ngu tra loi (mac dinh tieng Nhat de khop persona). Doi neu can.
        self.reply_language = config.get("reply_language", "にほんご")

    def response(self, question, base64_image):
        prompt = (
            f"{question}\n"
            f"がぞうに なにが うつっているか、6さいの こどもにも わかるように "
            f"みじかく（1〜2ぶん）やさしい {self.reply_language}で こたえてね。"
            f"きごう（*, #）や えもじは つかわない。"
        )
        try:
            message = self.client.messages.create(
                model=self.model_name,
                max_tokens=self.max_tokens,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": self.media_type,
                                    "data": base64_image,
                                },
                            },
                            {"type": "text", "text": prompt},
                        ],
                    }
                ],
            )
            parts = [
                b.text for b in message.content if getattr(b, "type", None) == "text"
            ]
            return "".join(parts).strip() or "うーん、よく みえないなぁ"
        except Exception as e:
            logger.bind(tag=TAG).error(f"Error in Claude vision response: {e}")
            return "ごめんね、いま しゃしんが みえないの"
