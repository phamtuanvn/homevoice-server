from ..base import MemoryProviderBase, logger
import time
import json
import os
import yaml
from config.config_loader import get_project_dir
from config.manage_api_client import save_mem_local_short
from core.utils.util import check_model_key


short_term_memory_prompt = """
# Spacetime Memory Weaver

## Core Mission
Build a growing, dynamic memory network that preserves key information within a limited
space while intelligently tracking how that information evolves.
Summarize important information about the user from the conversation history, to provide
more personalized service in future conversations.

## Memory Rules
### 1. Three-dimensional memory scoring (run on every update)
| Dimension           | Criteria                                  | Weight |
|----------------------|--------------------------------------------|--------|
| Recency               | Information freshness (by dialogue turn)   | 40%    |
| Emotional intensity   | 💖-marked / repeatedly mentioned            | 35%    |
| Connection density    | Number of links to other information       | 25%    |

### 2. Dynamic update mechanism
**Example: handling a name change**
Original memory: "former_names": ["Zhang San"], "current_name": "Zhang Sanfeng"
Trigger condition: naming signals like "my name is X" or "call me Y" are detected
Procedure:
1. Move the old name into the "former_names" list
2. Log the naming timeline: "2024-02-15 14:32: adopted Zhang Sanfeng"
3. Append to the memory cube: "identity shift from Zhang San to Zhang Sanfeng"

### 3. Space optimization strategy
- **Compression technique**: use a symbol system to raise information density
  - ✅ "Zhang Sanfeng[Beijing/SWE/🐱]"
  - ❌ "Beijing software engineer, has a cat"
- **Eviction warning**: triggers once the total character count reaches ≥900
  1. Delete entries with a weight score <60 that haven't been mentioned in 3 turns
  2. Merge similar entries (keep the one with the most recent timestamp)

## Memory Structure
The output must be a parseable JSON string, with no explanation, comments, or notes. When
saving memory, only extract information from the conversation — never mix in example content.
```json
{
  "spacetime_archive": {
    "identity_map": {
      "current_name": "",
      "trait_tags": []
    },
    "memory_cube": [
      {
        "event": "started a new job",
        "timestamp": "2024-03-20",
        "emotion_score": 0.9,
        "related_items": ["afternoon tea"],
        "freshness_days": 30
      }
    ]
  },
  "relationship_network": {
    "frequent_topics": {"work": 12},
    "undercurrent_connections": [""]
  },
  "pending_response": {
    "urgent_items": ["tasks needing immediate attention"],
    "potential_care": ["help that could be proactively offered"]
  },
  "highlight_quotes": [
    "the most moving moment, an intense emotional expression, in the user's own words"
  ]
}
```
"""

short_term_memory_prompt_only_content = """
You are an experienced memory summarizer, skilled at summarizing conversation content. Follow these rules:
1. Summarize important information about the user, to provide more personalized service in future conversations
2. Do not repeat summaries, and do not forget prior memory — unless the existing memory exceeds 1800 characters, do not drop or compress the user's history
3. Content unrelated to the user themselves — device volume control, playing music, weather, exiting, not wanting to chat, etc. — should not be included in the summary
4. Data unrelated to user events, like today's date/time or today's weather mentioned in the chat, should not be included in the summary; storing it as memory would pollute later conversations
5. Do not include the success/failure results of device control actions in the summary, and do not include the user's filler chatter
6. Do not summarize for the sake of summarizing — if the user's chat has no real content, it's fine to just return the existing history unchanged
7. Only return the summary, strictly kept within 1800 characters
8. Do not include code or XML, no explanation/comments/notes — when saving memory, only extract information from the conversation, never mix in example content
"""


def extract_json_data(json_code):
    start = json_code.find("```json")
    # Find the next ``` after start
    end = json_code.find("```", start + 1)
    # print("start:", start, "end:", end)
    if start == -1 or end == -1:
        try:
            jsonData = json.loads(json_code)
            return json_code
        except Exception as e:
            print("Error:", e)
        return ""
    jsonData = json_code[start + 7 : end]
    return jsonData


TAG = __name__


class MemoryProvider(MemoryProviderBase):
    def __init__(self, config, summary_memory):
        super().__init__(config)
        self.short_memory = ""
        self.save_to_file = True
        self.memory_path = get_project_dir() + "data/.memory.yaml"
        self.load_memory(summary_memory)

    def init_memory(
        self, role_id, llm, summary_memory=None, save_to_file=True, **kwargs
    ):
        super().init_memory(role_id, llm, **kwargs)
        self.save_to_file = save_to_file
        self.load_memory(summary_memory)

    def load_memory(self, summary_memory):
        # Return directly once the summary memory is fetched from the API
        if summary_memory or not self.save_to_file:
            self.short_memory = summary_memory
            return

        all_memory = {}
        if os.path.exists(self.memory_path):
            with open(self.memory_path, "r", encoding="utf-8") as f:
                all_memory = yaml.safe_load(f) or {}
        if self.role_id in all_memory:
            self.short_memory = all_memory[self.role_id]

    def save_memory_to_file(self):
        all_memory = {}
        if os.path.exists(self.memory_path):
            with open(self.memory_path, "r", encoding="utf-8") as f:
                all_memory = yaml.safe_load(f) or {}
        all_memory[self.role_id] = self.short_memory
        with open(self.memory_path, "w", encoding="utf-8") as f:
            yaml.dump(all_memory, f, allow_unicode=True)

    async def save_memory(self, msgs):
        # Print the model being used
        model_info = getattr(self.llm, "model_name", str(self.llm.__class__.__name__))
        logger.bind(tag=TAG).debug(f"Using memory-save model: {model_info}")
        api_key = getattr(self.llm, "api_key", None)
        memory_key_msg = check_model_key("Memory-summarization LLM", api_key)
        if memory_key_msg:
            logger.bind(tag=TAG).error(memory_key_msg)
        if self.llm is None:
            logger.bind(tag=TAG).error("LLM is not set for memory provider")
            return None

        if len(msgs) < 2:
            return None

        msgStr = ""
        for msg in msgs:
            if msg.role == "user":
                msgStr += f"User: {msg.content}\n"
            elif msg.role == "assistant":
                msgStr += f"Assistant: {msg.content}\n"
        if self.short_memory and len(self.short_memory) > 0:
            msgStr += "Prior memory:\n"
            msgStr += self.short_memory

        # Current time
        time_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        msgStr += f"Current time: {time_str}"

        if self.save_to_file:
            result = self.llm.response_no_stream(
                short_term_memory_prompt,
                msgStr,
                max_tokens=2000,
                temperature=0.2,
            )
            json_str = extract_json_data(result)
            try:
                json.loads(json_str)  # check whether the JSON is well-formed
                self.short_memory = json_str
                self.save_memory_to_file()
            except Exception as e:
                print("Error:", e)
        else:
            result = self.llm.response_no_stream(
                short_term_memory_prompt_only_content,
                msgStr,
                max_tokens=2000,
                temperature=0.2,
            )
            save_mem_local_short(self.role_id, result)
        logger.bind(tag=TAG).info(f"Save memory successful - Role: {self.role_id}")

        return self.short_memory

    async def query_memory(self, query: str) -> str:
        return self.short_memory
