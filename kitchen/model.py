"""Minimal JSON completion client for the API-based agents."""

import json
import os
from dataclasses import dataclass
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .schemas import JsonObject, decode_json_object

COMPLETIONS_URL = "https://api.openai.com/v1/chat/completions"


class ModelClient(Protocol):
    """Interface available to every agent."""

    def complete(self, instruction: str, payload: JsonObject) -> JsonObject:
        """Return the model's JSON object for one agent turn."""
        ...


@dataclass
class Usage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


class ModelError(RuntimeError):
    """An API failure that prevented a completion."""


class ModelOutputError(ModelError):
    """A completion that could not be used as the requested JSON object."""


class OpenAIClient:
    def __init__(self, model: str, timeout: float = 90):
        self.model = model
        self.timeout = timeout
        self.usage = Usage()
        self._key = os.environ.get("OPENAI_API_KEY")
        if not self._key:
            raise ValueError("Set OPENAI_API_KEY before running an API system.")

    def complete(self, instruction: str, payload: JsonObject) -> JsonObject:
        body = json.dumps({
            "model": self.model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": instruction + "\nReturn valid JSON."},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
        }).encode("utf-8")
        request = Request(
            COMPLETIONS_URL,
            data=body,
            headers={
                "Authorization": f"Bearer {self._key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        self.usage.calls += 1
        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.load(response)
        except HTTPError as exc:
            try:
                details = json.load(exc).get("error", {}).get("message")
            except (ValueError, AttributeError):
                details = None
            finally:
                exc.close()
            message = f"Model API returned HTTP {exc.code}"
            if isinstance(details, str):
                message += f": {details}"
            raise ModelError(message.replace(self._key, "[redacted]")) from exc
        except (URLError, TimeoutError, ValueError) as exc:
            raise ModelError(f"Model API request failed: {exc}") from exc
        try:
            usage = result.get("usage") or {}
            self.usage.input_tokens += usage.get("prompt_tokens", 0)
            self.usage.output_tokens += usage.get("completion_tokens", 0)
            choice = result["choices"][0]
            if choice["finish_reason"] != "stop":
                raise ModelOutputError(f"Model completion ended with {choice['finish_reason']}")
            return decode_json_object(choice["message"]["content"])
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
            raise ModelOutputError("Model returned an unusable JSON completion.") from exc
