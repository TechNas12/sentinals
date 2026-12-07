"""A thin OpenAI client that returns validated Pydantic objects (structured outputs)."""

import os
import threading
from typing import TypeVar

from pydantic import BaseModel

from demo_1.config import get_openai_api_key, get_openai_model

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self) -> None:
        key = get_openai_api_key()
        if not key:
            raise LLMError("OPENAI_API_KEY is not set in .env, so the AI audit can't run.")
        from openai import OpenAI  # imported here so the rest of the API works without it

        self.model = get_openai_model()
        self._client = OpenAI(
            api_key=key,
            base_url=os.getenv("OPENAI_BASE_URL") or None,
            organization=os.getenv("OPENAI_ORG_ID") or None,
            timeout=180,
            max_retries=2,
        )
        self._lock = threading.Lock()
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0, "calls": 0}

    def parse(self, system: str, user: str, schema: type[T]) -> T:
        try:
            completion = self._client.chat.completions.parse(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                response_format=schema,
            )
        except Exception as exc:  # network, auth, rate limit, schema errors
            raise LLMError(f"OpenAI request failed: {exc}") from exc

        with self._lock:
            self.usage["calls"] += 1
            if completion.usage:
                self.usage["prompt_tokens"] += completion.usage.prompt_tokens
                self.usage["completion_tokens"] += completion.usage.completion_tokens

        message = completion.choices[0].message
        if message.refusal:
            raise LLMError(f"The model refused: {message.refusal}")
        if message.parsed is None:
            raise LLMError("The model returned no parsable answer")
        return message.parsed
