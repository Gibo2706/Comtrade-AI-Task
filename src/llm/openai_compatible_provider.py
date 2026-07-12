from __future__ import annotations

import os
import time
from collections.abc import Iterator
from typing import Any

from src.config import get_env_bool, get_env_str
from src.llm.base import ChatMessage, LLMResponse, LLMStreamDelta


DEFAULT_LLM_BASE_URL = "https://api.openai.com/v1"


class OpenAICompatibleProviderError(RuntimeError):
    """Raised when an OpenAI-compatible LLM call fails."""


class OpenAICompatibleProviderConfigError(ValueError):
    """Raised when the OpenAI-compatible provider is not configured."""


class OpenAICompatibleProvider:
    provider_name = "openai_compatible"

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model_name: str | None = None,
        max_retries: int = 3,
        backoff_seconds: float = 1.0,
        stream_include_usage: bool | None = None,
        client: Any | None = None,
    ) -> None:
        self._base_url = (base_url or get_env_str("LLM_BASE_URL", DEFAULT_LLM_BASE_URL)).strip()
        self._api_key = _configured_value(api_key, "LLM_API_KEY")
        self._model_name = _configured_value(model_name, "LLM_MODEL")
        self._max_retries = max_retries
        self._backoff_seconds = backoff_seconds
        self._stream_include_usage = (
            get_env_bool("LLM_STREAM_INCLUDE_USAGE", True)
            if stream_include_usage is None
            else stream_include_usage
        )

        if not self._base_url:
            raise OpenAICompatibleProviderConfigError(
                "LLM_BASE_URL is required for the OpenAI-compatible provider."
            )
        if not self._api_key:
            raise OpenAICompatibleProviderConfigError(
                "LLM_API_KEY is required for answer generation. "
                "Set it in your environment or local .env file."
            )
        if not self._model_name:
            raise OpenAICompatibleProviderConfigError(
                "LLM_MODEL is required for answer generation. "
                "Set it in your environment or local .env file."
            )
        if self._max_retries <= 0:
            raise ValueError("max_retries must be positive")
        if self._backoff_seconds < 0:
            raise ValueError("backoff_seconds cannot be negative")

        if client is not None:
            self._client = client
            return

        try:
            from openai import OpenAI
        except ImportError as exc:
            raise OpenAICompatibleProviderError(
                "The openai package is required. Install dependencies with "
                "`python -m pip install -r requirements.txt`."
            ) from exc

        self._client = OpenAI(
            api_key=self._api_key,
            base_url=self._base_url,
            max_retries=0,
        )

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def base_url(self) -> str:
        return self._base_url

    def generate(
        self,
        messages: list[ChatMessage],
        temperature: float = 0.1,
        max_tokens: int = 900,
    ) -> LLMResponse:
        if not messages:
            raise ValueError("messages cannot be empty")
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive")

        last_error: Exception | None = None
        token_limit_parameter = (
            "max_completion_tokens"
            if _prefers_max_completion_tokens(self._model_name)
            else "max_tokens"
        )
        include_temperature = not _uses_default_temperature_only(self._model_name)
        for attempt in range(1, self._max_retries + 1):
            try:
                response = self._create_completion(
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    token_limit_parameter=token_limit_parameter,
                    include_temperature=include_temperature,
                )
                return _response_from_chat_completion(response, fallback_model=self._model_name)
            except Exception as exc:
                if _is_unsupported_max_tokens_error(exc):
                    token_limit_parameter = "max_completion_tokens"
                    try:
                        response = self._create_completion(
                            messages=messages,
                            temperature=temperature,
                            max_tokens=max_tokens,
                            token_limit_parameter=token_limit_parameter,
                            include_temperature=include_temperature,
                        )
                        return _response_from_chat_completion(response, fallback_model=self._model_name)
                    except Exception as retry_exc:
                        if _is_unsupported_temperature_error(retry_exc):
                            include_temperature = False
                            try:
                                response = self._create_completion(
                                    messages=messages,
                                    temperature=temperature,
                                    max_tokens=max_tokens,
                                    token_limit_parameter=token_limit_parameter,
                                    include_temperature=include_temperature,
                                )
                                return _response_from_chat_completion(
                                    response,
                                    fallback_model=self._model_name,
                                )
                            except Exception as second_retry_exc:
                                last_error = second_retry_exc
                                if attempt == self._max_retries:
                                    break
                                time.sleep(self._backoff_seconds * (2 ** (attempt - 1)))
                                continue

                        last_error = retry_exc
                        if attempt == self._max_retries:
                            break
                        time.sleep(self._backoff_seconds * (2 ** (attempt - 1)))
                        continue

                if _is_unsupported_temperature_error(exc):
                    include_temperature = False
                    try:
                        response = self._create_completion(
                            messages=messages,
                            temperature=temperature,
                            max_tokens=max_tokens,
                            token_limit_parameter=token_limit_parameter,
                            include_temperature=include_temperature,
                        )
                        return _response_from_chat_completion(response, fallback_model=self._model_name)
                    except Exception as retry_exc:
                        last_error = retry_exc
                        if attempt == self._max_retries:
                            break
                        time.sleep(self._backoff_seconds * (2 ** (attempt - 1)))
                        continue

                last_error = exc
                if attempt == self._max_retries:
                    break
                time.sleep(self._backoff_seconds * (2 ** (attempt - 1)))

        raise OpenAICompatibleProviderError(
            f"OpenAI-compatible chat completion failed after {self._max_retries} attempts: "
            f"{last_error}"
        ) from last_error

    def complete(
        self,
        messages: list[ChatMessage],
        temperature: float = 0.1,
        max_tokens: int = 900,
    ) -> LLMResponse:
        return self.generate(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    def stream_complete(
        self,
        messages: list[ChatMessage],
        temperature: float = 0.1,
        max_tokens: int = 900,
    ) -> Iterator[LLMStreamDelta]:
        if not messages:
            raise ValueError("messages cannot be empty")
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive")

        token_limit_parameter = (
            "max_completion_tokens"
            if _prefers_max_completion_tokens(self._model_name)
            else "max_tokens"
        )
        include_temperature = not _uses_default_temperature_only(self._model_name)
        include_stream_options = self._stream_include_usage
        last_error: Exception | None = None
        emitted_output = False

        for attempt in range(1, self._max_retries + 1):
            tried_compatibility_adjustments: set[str] = set()
            while True:
                try:
                    stream = self._create_completion(
                        messages=messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        token_limit_parameter=token_limit_parameter,
                        include_temperature=include_temperature,
                        stream=True,
                        include_stream_options=include_stream_options,
                    )
                    for delta in _stream_deltas_from_chat_completion(
                        stream, fallback_model=self._model_name
                    ):
                        if delta.text:
                            emitted_output = True
                        yield delta
                    return
                except Exception as exc:
                    if emitted_output:
                        raise OpenAICompatibleProviderError(
                            "OpenAI-compatible stream failed after output began; "
                            "the request was not retried to avoid duplicate text."
                        ) from exc
                    if (
                        _is_unsupported_max_tokens_error(exc)
                        and "max_completion_tokens" not in tried_compatibility_adjustments
                    ):
                        token_limit_parameter = "max_completion_tokens"
                        tried_compatibility_adjustments.add("max_completion_tokens")
                        last_error = exc
                        continue
                    if (
                        _is_unsupported_temperature_error(exc)
                        and "temperature" not in tried_compatibility_adjustments
                    ):
                        include_temperature = False
                        tried_compatibility_adjustments.add("temperature")
                        last_error = exc
                        continue
                    if (
                        _is_unsupported_stream_options_error(exc)
                        and include_stream_options
                        and "stream_options" not in tried_compatibility_adjustments
                    ):
                        include_stream_options = False
                        tried_compatibility_adjustments.add("stream_options")
                        last_error = exc
                        continue

                    last_error = exc
                    break

            if attempt < self._max_retries:
                time.sleep(self._backoff_seconds * (2 ** (attempt - 1)))

        raise OpenAICompatibleProviderError(
            f"OpenAI-compatible streaming chat completion failed after "
            f"{self._max_retries} attempts: {last_error}"
        ) from last_error

    def _create_completion(
        self,
        messages: list[ChatMessage],
        temperature: float,
        max_tokens: int,
        token_limit_parameter: str,
        include_temperature: bool,
        stream: bool = False,
        include_stream_options: bool = False,
    ) -> Any:
        request = {
            "model": self._model_name,
            "messages": messages,
            token_limit_parameter: max_tokens,
        }
        if include_temperature:
            request["temperature"] = temperature
        if stream:
            request["stream"] = True
            if include_stream_options:
                request["stream_options"] = {"include_usage": True}
        return self._client.chat.completions.create(**request)


def _configured_value(value: str | None, env_name: str) -> str:
    if value is not None:
        return value.strip()
    return (os.getenv(env_name) or "").strip()


def _response_from_chat_completion(response: Any, fallback_model: str) -> LLMResponse:
    choices = _get(response, "choices", []) or []
    if not choices:
        raise OpenAICompatibleProviderError("LLM response did not include any choices")

    first_choice = choices[0]
    message = _get(first_choice, "message", {})
    content = _extract_message_content(message)
    if not content:
        raise OpenAICompatibleProviderError("LLM response choice did not include content")

    usage = _get(response, "usage", None)
    raw_metadata = {
        "response_id": _get(response, "id", None),
        "created": _get(response, "created", None),
        "finish_reason": _get(first_choice, "finish_reason", None),
    }

    return LLMResponse(
        content=content,
        model=str(_get(response, "model", fallback_model) or fallback_model),
        prompt_tokens=_int_or_none(_get(usage, "prompt_tokens", None)),
        completion_tokens=_int_or_none(_get(usage, "completion_tokens", None)),
        total_tokens=_int_or_none(_get(usage, "total_tokens", None)),
        raw_metadata={key: value for key, value in raw_metadata.items() if value is not None},
    )


def _stream_deltas_from_chat_completion(
    stream: Any,
    fallback_model: str,
) -> Iterator[LLMStreamDelta]:
    try:
        for chunk in stream:
            usage = _usage_to_dict(_get(chunk, "usage", None))
            choices = _get(chunk, "choices", []) or []
            if not choices:
                if usage is not None:
                    yield LLMStreamDelta(
                        usage=usage,
                        raw_metadata=_stream_raw_metadata(chunk, fallback_model),
                    )
                continue

            first_choice = choices[0]
            delta = _get(first_choice, "delta", {})
            content = _extract_delta_content(delta)
            finish_reason = _optional_str(_get(first_choice, "finish_reason", None))
            if content or finish_reason or usage:
                yield LLMStreamDelta(
                    text=content,
                    finish_reason=finish_reason,
                    usage=usage,
                    raw_metadata=_stream_raw_metadata(chunk, fallback_model),
                )
    except OpenAICompatibleProviderError:
        raise
    except Exception as exc:
        raise OpenAICompatibleProviderError(
            f"OpenAI-compatible streaming response failed while reading chunks: {exc}"
        ) from exc


def _extract_delta_content(delta: Any) -> str:
    content = _get(delta, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            text = _get(part, "text", None)
            if isinstance(text, str):
                parts.append(text)
        return "".join(parts)
    return str(content) if content else ""


def _stream_raw_metadata(chunk: Any, fallback_model: str) -> dict[str, Any]:
    raw_metadata = {
        "response_id": _get(chunk, "id", None),
        "created": _get(chunk, "created", None),
        "model": _get(chunk, "model", fallback_model),
    }
    return {key: value for key, value in raw_metadata.items() if value is not None}


def _usage_to_dict(usage: Any) -> dict[str, Any] | None:
    if usage is None:
        return None
    if isinstance(usage, dict):
        return dict(usage)
    values = {
        "prompt_tokens": _get(usage, "prompt_tokens", None),
        "completion_tokens": _get(usage, "completion_tokens", None),
        "total_tokens": _get(usage, "total_tokens", None),
    }
    return {key: value for key, value in values.items() if value is not None}


def _extract_message_content(message: Any) -> str:
    content = _get(message, "content", "")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            text = _get(part, "text", None)
            if isinstance(text, str):
                parts.append(text)
                continue
            nested_content = _get(part, "content", None)
            if isinstance(nested_content, str):
                parts.append(nested_content)
                continue
            value = _get(part, "value", None)
            if isinstance(value, str):
                parts.append(value)
        return "\n".join(parts).strip()

    for fallback_key in ("refusal", "output_text", "reasoning_content"):
        fallback_value = _get(message, fallback_key, None)
        if isinstance(fallback_value, str) and fallback_value.strip():
            return fallback_value.strip()

    return str(content).strip() if content else ""


def _get(value: Any, key: str, default: Any = None) -> Any:
    if value is None:
        return default
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _optional_str(value: Any) -> str | None:
    if value in (None, ""):
        return None
    return str(value)


def _is_unsupported_max_tokens_error(exc: Exception) -> bool:
    message = str(exc).casefold()
    return (
        "unsupported parameter" in message
        and "max_tokens" in message
        and "max_completion_tokens" in message
    )


def _is_unsupported_temperature_error(exc: Exception) -> bool:
    message = str(exc).casefold()
    return (
        "unsupported value" in message
        and "temperature" in message
        and "default" in message
    )


def _is_unsupported_stream_options_error(exc: Exception) -> bool:
    message = str(exc).casefold()
    return "stream_options" in message and (
        "unsupported" in message
        or "unknown" in message
        or "not supported" in message
        or "unrecognized" in message
    )


def _prefers_max_completion_tokens(model_name: str) -> bool:
    normalized = model_name.casefold()
    return normalized.startswith(("gpt-5", "o1", "o3", "o4"))


def _uses_default_temperature_only(model_name: str) -> bool:
    normalized = model_name.casefold()
    return normalized.startswith(("gpt-5", "o1", "o3", "o4"))
