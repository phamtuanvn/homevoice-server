from config.logger import setup_logging
import json
import uuid
import requests
from core.providers.llm.base import LLMProviderBase

TAG = __name__
logger = setup_logging()


class _ToolFunction:
    def __init__(self, name, arguments):
        self.name = name
        self.arguments = arguments


class _ToolCall:
    """Bọc tool_call của Ollama native cho giống hình dạng OpenAI mà connection.py mong đợi.

    connection.py đọc .id / .function.name / .function.arguments, và CỘNG DỒN arguments như CHUỖI.
    Ollama native trả arguments là dict và không có id -> phải tự dump JSON + tự sinh id.
    """

    def __init__(self, raw):
        fn = raw.get("function", {}) or {}
        arguments = fn.get("arguments", "")
        if not isinstance(arguments, str):
            arguments = json.dumps(arguments, ensure_ascii=False)
        self.id = raw.get("id") or f"call_{uuid.uuid4().hex[:8]}"
        self.type = "function"
        self.index = 0
        self.function = _ToolFunction(fn.get("name"), arguments)


class LLMProvider(LLMProviderBase):
    def __init__(self, config):
        self.model_name = config.get("model_name")
        base = config.get("base_url", "http://localhost:11434")
        # Dung NATIVE API (/api/chat) chu KHONG dung endpoint OpenAI-compat (/v1):
        # chi /api/chat moi co "think": False de TAT HAN thinking cua qwen3.
        # Qua /v1 thi qwen3 van "suy nghi" ngam -> cham ~40s/cau (co khi treo han).
        self.native_url = (base[:-3] if base.endswith("/v1") else base).rstrip("/")

    def _chat(self, dialogue, tools=None, num_predict=200):
        payload = {
            "model": self.model_name,
            "messages": dialogue,
            "stream": True,
            "think": False,
            "options": {"num_predict": num_predict},
        }
        if tools:
            payload["tools"] = tools
        with requests.post(
            self.native_url + "/api/chat", json=payload, stream=True, timeout=120
        ) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except Exception:
                    continue
                yield data
                if data.get("done"):
                    break

    def response(self, session_id, dialogue, **kwargs):
        try:
            for data in self._chat(dialogue):
                content = (data.get("message") or {}).get("content", "")
                if content:
                    yield content
        except Exception as e:
            logger.bind(tag=TAG).error(f"Error in Ollama response generation: {e}")
            yield "ごめんね、いま おしゃべり できないの"

    def response_with_functions(self, session_id, dialogue, functions=None):
        # Dung khi Intent=function_call. TRUOC DAY ham nay con di duong /v1 cu -> qwen3 suy nghi ngam,
        # LLM khong bao gio tra loi, board dung im sau cau dau. Gio dung chung duong native voi response().
        try:
            for data in self._chat(dialogue, tools=functions, num_predict=300):
                message = data.get("message") or {}
                tool_calls = message.get("tool_calls") or []
                if tool_calls:
                    yield None, [_ToolCall(tc) for tc in tool_calls]
                content = message.get("content", "")
                if content:
                    yield content, None
        except Exception as e:
            logger.bind(tag=TAG).error(f"Error in Ollama function call: {e}")
            yield "ごめんね、いま おしゃべり できないの", None
