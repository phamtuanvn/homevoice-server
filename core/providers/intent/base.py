from abc import ABC, abstractmethod
from typing import List, Dict
from config.logger import setup_logging

TAG = __name__
logger = setup_logging()


class IntentProviderBase(ABC):
    def __init__(self, config):
        self.config = config

    def set_llm(self, llm):
        self.llm = llm
        # Get the model name and type info
        model_name = getattr(llm, "model_name", str(llm.__class__.__name__))
        # Log more detail
        logger.bind(tag=TAG).info(f"Intent recognition LLM set: {model_name}")

    @abstractmethod
    async def detect_intent(self, conn, dialogue_history: List[Dict], text: str) -> str:
        """
        Detect the intent of the user's last utterance
        Args:
            dialogue_history: list of dialogue history entries, each containing role and content
        Returns:
            the detected intent, formatted as one of:
            - "continue chatting"
            - "end chat"
            - "play music <song name>" or "play random music"
            - "check weather <place name>" or "check weather [current location]"
        """
        pass
