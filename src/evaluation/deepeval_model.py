from __future__ import annotations

import asyncio
import json
from typing import Any, Protocol

from src.evaluation.deepeval_runtime import configure_deepeval_runtime

configure_deepeval_runtime()

from deepeval.models import DeepEvalBaseLLM
from pydantic import BaseModel

from src.config import get_env_float, get_env_int, get_env_str
from src.llm.base import LLMResponse
from src.llm.openai_compatible_provider import OpenAICompatibleProvider


class _JudgeProvider(Protocol):
    @property
    def model_name(self) -> str:
        ...

    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        ...


class OpenAICompatibleDeepEvalModel(DeepEvalBaseLLM):
    """DeepEval judge adapter using the application's provider configuration.

    DeepEval remains local and vendor-neutral: no Confident AI account is needed,
    and the judge defaults to the same OpenAI-compatible endpoint as generation.
    Dedicated ``DEEPEVAL_JUDGE_*`` settings can override it for reproducible runs.
    """

    def __init__(
        self,
        *,
        provider: _JudgeProvider | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        model_name: str | None = None,
        timeout_seconds: float | None = None,
        max_tokens: int | None = None,
    ) -> None:
        self._provided_provider = provider
        self._base_url = base_url or get_env_str(
            "DEEPEVAL_JUDGE_BASE_URL",
            get_env_str("LLM_BASE_URL", "https://api.openai.com/v1"),
        )
        self._api_key = api_key or get_env_str(
            "DEEPEVAL_JUDGE_API_KEY",
            get_env_str("LLM_API_KEY", ""),
        )
        self._model_name = model_name or get_env_str(
            "DEEPEVAL_JUDGE_MODEL",
            get_env_str("LLM_MODEL", ""),
        )
        self._timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else get_env_float("DEEPEVAL_JUDGE_TIMEOUT_SECONDS", 30.0)
        )
        self._max_tokens = (
            max_tokens
            if max_tokens is not None
            else get_env_int("DEEPEVAL_JUDGE_MAX_TOKENS", 1200)
        )
        if not self._model_name:
            raise ValueError(
                "DEEPEVAL_JUDGE_MODEL or LLM_MODEL is required for DeepEval."
            )
        if self._max_tokens <= 0:
            raise ValueError("DEEPEVAL_JUDGE_MAX_TOKENS must be positive")
        if self._timeout_seconds <= 0:
            raise ValueError("DEEPEVAL_JUDGE_TIMEOUT_SECONDS must be positive")
        super().__init__(model=self._model_name)

    def load_model(self) -> _JudgeProvider:
        if self._provided_provider is not None:
            return self._provided_provider
        return OpenAICompatibleProvider(
            base_url=self._base_url,
            api_key=self._api_key,
            model_name=self._model_name,
            request_timeout_seconds=self._timeout_seconds,
            max_retries=1,
        )

    def generate(
        self,
        prompt: Any,
        schema: type[BaseModel] | None = None,
        **_: Any,
    ) -> Any:
        response = self.model.generate(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an evaluation judge. Follow the requested rubric "
                        "exactly and return only the requested JSON object."
                    ),
                },
                {"role": "user", "content": str(prompt)},
            ],
            temperature=0.0,
            max_tokens=self._max_tokens,
        )
        return _validated_or_raw(response.content, schema)

    async def a_generate(
        self,
        prompt: Any,
        schema: type[BaseModel] | None = None,
        **kwargs: Any,
    ) -> Any:
        return await asyncio.to_thread(self.generate, prompt, schema, **kwargs)

    def get_model_name(self) -> str:
        return f"openai-compatible:{self._model_name}"

    def supports_structured_outputs(self) -> bool:
        return True

    def supports_json_mode(self) -> bool:
        return True

    def supports_temperature(self) -> bool:
        return False


def _validated_or_raw(content: str, schema: type[BaseModel] | None) -> Any:
    text = str(content or "").strip()
    if schema is None:
        return text
    try:
        return schema.model_validate_json(_extract_json_object(text))
    except (ValueError, TypeError):
        return text


def _extract_json_object(value: str) -> str:
    start = value.find("{")
    end = value.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Judge response does not contain a JSON object")
    candidate = value[start : end + 1]
    json.loads(candidate)
    return candidate
