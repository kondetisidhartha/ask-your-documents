"""The only place that talks to the language model."""

import logging
from typing import Annotated

from fastapi import Depends
from openai import AsyncOpenAI, OpenAIError

from ..config import Settings, get_settings

logger = logging.getLogger(__name__)


class LLMUnavailableError(Exception):
    """The service is down, not set up, or its free limit is reached."""


class LLM:
    def __init__(self, client: AsyncOpenAI, models: list[str]):
        self.client, self.models = client, models

    async def ask(self, messages: list[dict]) -> str:
        """Tries the models one after another, because each one has its own free limit."""
        problem = "no model"
        for model in self.models:
            try:
                response = await self.client.chat.completions.create(
                    model=model, messages=messages, temperature=0, max_tokens=1500
                )
                return (response.choices[0].message.content or "").strip()
            except OpenAIError as exc:
                problem = f"{model}: {type(exc).__name__}"
                logger.warning("The model did not answer. %s", problem)
        raise LLMUnavailableError(problem)


def get_llm(settings: Annotated[Settings, Depends(get_settings)]) -> LLM:
    client = AsyncOpenAI(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key.get_secret_value(),
        timeout=settings.llm_timeout_seconds,
        max_retries=0,
    )
    return LLM(client, [name.strip() for name in settings.llm_model.split(",")])
