import json
import uuid
from types import SimpleNamespace

import anthropic

from core.providers.llm.base import LLMProviderBase
from config.logger import setup_logging

TAG = __name__
logger = setup_logging()


class LLMProvider(LLMProviderBase):
    """Claude (Anthropic) LLM provider.

    Server dung dinh dang hoi thoai kieu OpenAI (system/user/assistant + tool_calls +
    role "tool"). Anthropic dung dinh dang khac va RAT khat khe ve ghep cap tool_use/tool_result,
    nen _split() chuyen doi cho dung. Model mac dinh: claude-haiku-4-5 (re, goi tool tot).
    """

    def __init__(self, config):
        self.model_name = config.get("model_name", "claude-haiku-4-5")
        self.max_tokens = int(config.get("max_tokens", 1024))
        api_key = config.get("api_key")
        kwargs = {"api_key": api_key}
        base_url = config.get("base_url")
        if base_url:
            kwargs["base_url"] = base_url
        self.client = anthropic.Anthropic(**kwargs)

    def _split(self, dialogue):
        """OpenAI-style dialogue -> (system_str, anthropic_messages)."""
        system_parts = []
        messages = []
        for m in dialogue:
            role = m.get("role")

            if role == "system":
                c = m.get("content")
                if c:
                    system_parts.append(str(c))
                continue

            # assistant goi tool -> content block tool_use
            if role == "assistant" and m.get("tool_calls"):
                blocks = []
                text = m.get("content")
                if text:
                    blocks.append({"type": "text", "text": str(text)})
                for tc in m["tool_calls"]:
                    fn = tc["function"]
                    raw = fn.get("arguments", "")
                    try:
                        args = json.loads(raw) if isinstance(raw, str) else (raw or {})
                    except Exception:
                        args = {}
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": tc.get("id") or uuid.uuid4().hex,
                            "name": fn["name"],
                            "input": args,
                        }
                    )
                messages.append({"role": "assistant", "content": blocks})
                continue

            # ket qua tool -> user message chua tool_result
            if role == "tool":
                messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": m.get("tool_call_id") or "",
                                "content": str(m.get("content", "")),
                            }
                        ],
                    }
                )
                continue

            # user / assistant thong thuong (bo qua content rong -> Anthropic khong nhan)
            content = m.get("content")
            if content is None or content == "":
                continue
            messages.append(
                {
                    "role": "assistant" if role == "assistant" else "user",
                    "content": str(content),
                }
            )

        system = "\n".join(system_parts)
        return system, messages

    @staticmethod
    def _to_tools(functions):
        tools = []
        for f in functions or []:
            fn = f["function"]
            tools.append(
                {
                    "name": fn["name"],
                    "description": fn.get("description", ""),
                    "input_schema": fn.get("parameters")
                    or {"type": "object", "properties": {}},
                }
            )
        return tools

    def _kwargs(self, system, messages):
        kw = {
            "model": self.model_name,
            "max_tokens": self.max_tokens,
            "messages": messages,
        }
        if system:
            # Prompt caching: danh dau system prompt (persona + thoi tiet + ngay gio + rule +
            # tools dung truoc no) la "ephemeral" -> Anthropic cache prefix nay, cac luot sau
            # trong ~5 phut / cung 1 hoi thoai KHONG tinh lai token input (~90% re hon).
            kw["system"] = [
                {
                    "type": "text",
                    "text": system,
                    "cache_control": {"type": "ephemeral"},
                }
            ]
        return kw

    def response(self, session_id, dialogue, **kwargs):
        system, messages = self._split(dialogue)
        try:
            with self.client.messages.stream(**self._kwargs(system, messages)) as stream:
                for text in stream.text_stream:
                    if text:
                        yield text
        except Exception as e:
            logger.bind(tag=TAG).error(f"Error in Claude response generation: {e}")
            yield "ごめんね、いま おしゃべり できないの"

    def response_with_functions(self, session_id, dialogue, functions=None):
        system, messages = self._split(dialogue)
        try:
            kw = self._kwargs(system, messages)
            tools = self._to_tools(functions)
            if tools:
                kw["tools"] = tools
            with self.client.messages.stream(**kw) as stream:
                for text in stream.text_stream:
                    if text:
                        yield text, None
                final = stream.get_final_message()
            for block in final.content:
                if getattr(block, "type", None) == "tool_use":
                    yield None, [
                        SimpleNamespace(
                            id=block.id,
                            type="function",
                            function=SimpleNamespace(
                                name=block.name,
                                arguments=json.dumps(block.input, ensure_ascii=False),
                            ),
                        )
                    ]
        except Exception as e:
            logger.bind(tag=TAG).error(f"Error in Claude function response: {e}")
            yield "ごめんね、いま おしゃべり できないの", None
