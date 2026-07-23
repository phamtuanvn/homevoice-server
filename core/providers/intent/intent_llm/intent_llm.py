from typing import List, Dict
from ..base import IntentProviderBase
from plugins_func.functions.play_music import initialize_music_handler
from config.logger import setup_logging
import re
import json
import hashlib
import time

TAG = __name__
logger = setup_logging()


class IntentProvider(IntentProviderBase):
    def __init__(self, config):
        super().__init__(config)
        self.llm = None
        self.promot = ""
        # Import the global cache manager
        from core.utils.cache.manager import cache_manager, CacheType

        self.cache_manager = cache_manager
        self.CacheType = CacheType
        self.history_count = 4  # use the last 4 dialogue turns by default

    def get_intent_system_prompt(self, functions_list: str) -> str:
        """
        Dynamically generate the system prompt from the configured intent options and available functions
        Args:
            functions: the list of available functions, as a JSON-format string
        Returns:
            the formatted system prompt
        """

        # Build the function description section
        functions_desc = "Available functions:\n"
        for func in functions_list:
            func_info = func.get("function", {})
            name = func_info.get("name", "")
            desc = func_info.get("description", "")
            params = func_info.get("parameters", {})

            functions_desc += f"\nFunction name: {name}\n"
            functions_desc += f"Description: {desc}\n"

            if params:
                functions_desc += "Parameters:\n"
                for param_name, param_info in params.get("properties", {}).items():
                    param_desc = param_info.get("description", "")
                    param_type = param_info.get("type", "")
                    functions_desc += f"- {param_name} ({param_type}): {param_desc}\n"

            functions_desc += "---\n"

        prompt = (
            "You are an intent recognition assistant. Analyze the user's last utterance, determine the user's intent, and call the corresponding function.\n\n"
            "- If the user asks an exit-related question using a question word (e.g. 'how', 'why') (for example 'how do I exit?'), note that this is NOT asking you to exit — return {'function_call': {'name': 'continue_chat'}\n"
            "- Only trigger handle_exit_intent when the user explicitly uses phrasing like 'exit the system', 'end the conversation', or 'I don't want to talk to you anymore'\n\n"
            f"{functions_desc}\n"
            "Processing steps:\n"
            "1. Analyze the user's input to determine their intent\n"
            "2. Choose the best-matching function from the available function list\n"
            "3. If a matching function is found, generate the corresponding function_call format\n"
            '4. If no matching function is found, return {"function_call": {"name": "continue_chat"}}\n\n'
            "Return format requirements:\n"
            "1. Must return pure JSON\n"
            "2. Must include a function_call field\n"
            "3. function_call must include a name field\n"
            "4. If the function requires parameters, an arguments field must be included\n\n"
            "Examples:\n"
            "```\n"
            "User: what time is it?\n"
            'Return: {"function_call": {"name": "get_time"}}\n'
            "```\n"
            "```\n"
            "User: what's the current battery level?\n"
            'Return: {"function_call": {"name": "get_battery_level", "arguments": {"response_success": "Current battery level is {value}%", "response_failure": "Unable to get the current battery percentage"}}}\n'
            "```\n"
            "```\n"
            "User: what's the current screen brightness?\n"
            'Return: {"function_call": {"name": "self_screen_get_brightness"}}\n'
            "```\n"
            "```\n"
            "User: set the screen brightness to 50%\n"
            'Return: {"function_call": {"name": "self_screen_set_brightness", "arguments": {"brightness": 50}}}\n'
            "```\n"
            "```\n"
            "User: I want to end the conversation\n"
            'Return: {"function_call": {"name": "handle_exit_intent", "arguments": {"say_goodbye": "goodbye"}}}\n'
            "```\n"
            "```\n"
            "User: hello there\n"
            'Return: {"function_call": {"name": "continue_chat"}}\n'
            "```\n\n"
            "Notes:\n"
            "1. Return JSON only, with no other text\n"
            '2. If no matching function is found, return {"function_call": {"name": "continue_chat"}}\n'
            "3. Make sure the returned JSON is well-formed and includes all required fields\n"
            "Special note:\n"
            "- When a single user input contains multiple instructions (e.g. 'turn on the light and raise the volume')\n"
            "- Return a JSON array of multiple function_calls\n"
            "- Example: {'function_calls': [{name:'light_on'}, {name:'volume_up'}]}"
        )
        return prompt

    def replyResult(self, text: str, original_text: str):
        llm_result = self.llm.response_no_stream(
            system_prompt=text,
            user_prompt="Based on the above, reply to the user in a natural, human tone. Be concise and return the result directly. The user just said: "
            + original_text,
        )
        return llm_result

    async def detect_intent(self, conn, dialogue_history: List[Dict], text: str) -> str:
        if not self.llm:
            raise ValueError("LLM provider not set")
        if conn.func_handler is None:
            return '{"function_call": {"name": "continue_chat"}}'

        # Record the overall start time
        total_start_time = time.time()

        # Print the model being used
        model_info = getattr(self.llm, "model_name", str(self.llm.__class__.__name__))
        logger.bind(tag=TAG).debug(f"Using intent recognition model: {model_info}")

        # Compute the cache key
        cache_key = hashlib.md5((conn.device_id + text).encode()).hexdigest()

        # Check the cache
        cached_intent = self.cache_manager.get(self.CacheType.INTENT, cache_key)
        if cached_intent is not None:
            cache_time = time.time() - total_start_time
            logger.bind(tag=TAG).debug(
                f"Using cached intent: {cache_key} -> {cached_intent}, took: {cache_time:.4f}s"
            )
            return cached_intent

        if self.promot == "":
            functions = conn.func_handler.get_functions()
            if hasattr(conn, "mcp_client"):
                mcp_tools = conn.mcp_client.get_available_tools()
                if mcp_tools is not None and len(mcp_tools) > 0:
                    if functions is None:
                        functions = []
                    functions.extend(mcp_tools)

            self.promot = self.get_intent_system_prompt(functions)

        music_config = initialize_music_handler(conn)
        music_file_names = music_config["music_file_names"]
        prompt_music = f"{self.promot}\n<musicNames>{music_file_names}\n</musicNames>"

        home_assistant_cfg = conn.config["plugins"].get("home_assistant")
        if home_assistant_cfg:
            devices = home_assistant_cfg.get("devices", [])
        else:
            devices = []
        if len(devices) > 0:
            hass_prompt = "\nBelow is my home's smart device list (location, device name, entity_id), controllable via Home Assistant\n"
            for device in devices:
                hass_prompt += device + "\n"
            prompt_music += hass_prompt

        logger.bind(tag=TAG).debug(f"User prompt: {prompt_music}")

        # Build the prompt for the user's dialogue history
        msgStr = ""

        # Get the recent dialogue history
        start_idx = max(0, len(dialogue_history) - self.history_count)
        for i in range(start_idx, len(dialogue_history)):
            msgStr += f"{dialogue_history[i].role}: {dialogue_history[i].content}\n"

        msgStr += f"User: {text}\n"
        user_prompt = f"current dialogue:\n{msgStr}"

        # Record when preprocessing finished
        preprocess_time = time.time() - total_start_time
        logger.bind(tag=TAG).debug(f"Intent recognition preprocessing took: {preprocess_time:.4f}s")

        # Use the LLM for intent recognition
        llm_start_time = time.time()
        logger.bind(tag=TAG).debug(f"Starting LLM intent recognition call, model: {model_info}")

        intent = self.llm.response_no_stream(
            system_prompt=prompt_music, user_prompt=user_prompt
        )

        # Record when the LLM call finished
        llm_time = time.time() - llm_start_time
        logger.bind(tag=TAG).debug(
            f"LLM intent recognition complete, model: {model_info}, call took: {llm_time:.4f}s"
        )

        # Record when postprocessing started
        postprocess_start_time = time.time()

        # Clean and parse the response
        intent = intent.strip()
        # Try to extract the JSON portion
        match = re.search(r"\{.*\}", intent, re.DOTALL)
        if match:
            intent = match.group(0)

        # Record the total processing time
        total_time = time.time() - total_start_time
        logger.bind(tag=TAG).debug(
            f"[Intent recognition perf] model: {model_info}, total: {total_time:.4f}s, LLM call: {llm_time:.4f}s, query: '{text[:20]}...'"
        )

        # Try to parse as JSON
        try:
            intent_data = json.loads(intent)
            # If it contains function_call, format it for downstream processing
            if "function_call" in intent_data:
                function_data = intent_data["function_call"]
                function_name = function_data.get("name")
                function_args = function_data.get("arguments", {})

                # Log the recognized function call
                logger.bind(tag=TAG).info(
                    f"llm recognized intent: {function_name}, arguments: {function_args}"
                )

                # If continuing the chat, clean up tool-call-related history messages
                if function_name == "continue_chat":
                    # Keep only the non-tool-related messages
                    clean_history = [
                        msg
                        for msg in conn.dialogue.dialogue
                        if msg.role not in ["tool", "function"]
                    ]
                    conn.dialogue.dialogue = clean_history

                # Add to the cache
                self.cache_manager.set(self.CacheType.INTENT, cache_key, intent)

                # Postprocessing time
                postprocess_time = time.time() - postprocess_start_time
                logger.bind(tag=TAG).debug(f"Intent postprocessing took: {postprocess_time:.4f}s")

                # Make sure a fully serialized JSON string is returned
                return intent
            else:
                # Add to the cache
                self.cache_manager.set(self.CacheType.INTENT, cache_key, intent)

                # Postprocessing time
                postprocess_time = time.time() - postprocess_start_time
                logger.bind(tag=TAG).debug(f"Intent postprocessing took: {postprocess_time:.4f}s")

                # Return the plain intent
                return intent
        except json.JSONDecodeError:
            # Postprocessing time
            postprocess_time = time.time() - postprocess_start_time
            logger.bind(tag=TAG).error(
                f"Could not parse intent JSON: {intent}, postprocessing took: {postprocess_time:.4f}s"
            )
            # If parsing failed, default to the continue-chat intent
            return '{"intent": "continue_chat"}'
