from __future__ import annotations

import os
import time
from collections.abc import Iterator
from typing import Any

from src.config import get_env_bool, get_env_float, get_env_int, get_env_str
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
        max_retries: int | None = None,
        backoff_seconds: float | None = None,
        request_timeout_seconds: float | None = None,
        reasoning_effort: str | None = None,
        verbosity: str | None = None,
        stream_include_usage: bool | None = None,
        client: Any | None = None,
    ) -> None:
        self._base_url = (base_url or get_env_str("LLM_BASE_URL", DEFAULT_LLM_BASE_URL)).strip()
        self._api_key = _configured_value(api_key, "LLM_API_KEY")
        self._model_name = _configured_value(model_name, "LLM_MODEL")
        self._max_retries = (
            get_env_int("LLM_MAX_ATTEMPTS", 1)
            if max_retries is None
            else max_retries
        )
        self._backoff_seconds = (
            get_env_float("LLM_RETRY_BACKOFF_SECONDS", 0.2)
            if backoff_seconds is None
            else backoff_seconds
        )
        self._request_timeout_seconds = (
            get_env_float("LLM_REQUEST_TIMEOUT_SECONDS", 8.5)
            if request_timeout_seconds is None
            else request_timeout_seconds
        )
        self._reasoning_effort = _optional_control_value(
            reasoning_effort,
            "LLM_REASONING_EFFORT",
            "minimal",
        )
        self._verbosity = _optional_control_value(
            verbosity,
            "LLM_VERBOSITY",
            "low",
        )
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
        if self._request_timeout_seconds <= 0:
            raise ValueError("request_timeout_seconds must be positive")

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
            timeout=self._request_timeout_seconds,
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

        initial_output_deadline = time.monotonic() + self._request_timeout_seconds
        last_error: Exception | None = None
        token_limit_parameter = (
            "max_completion_tokens"
            if _prefers_max_completion_tokens(self._model_name)
            else "max_tokens"
        )
        include_temperature = not _uses_default_temperature_only(self._model_name)
        include_reasoning_controls = _supports_reasoning_controls(self._model_name)
        include_reasoning_effort = include_reasoning_controls and bool(self._reasoning_effort)
        include_verbosity = include_reasoning_controls and bool(self._verbosity)
        attempts_made = 0
        for attempt in range(1, self._max_retries + 1):
            attempts_made = attempt
            tried_compatibility_adjustments: set[str] = set()
            while True:
                try:
                    response = self._create_completion(
                        messages=messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        token_limit_parameter=token_limit_parameter,
                        include_temperature=include_temperature,
                        include_reasoning_effort=include_reasoning_effort,
                        include_verbosity=include_verbosity,
                        deadline=initial_output_deadline,
                    )
                    _ensure_before_deadline(
                        initial_output_deadline,
                        self._request_timeout_seconds,
                    )
                    return _response_from_chat_completion(
                        response,
                        fallback_model=self._model_name,
                    )
                except Exception as exc:
                    adjustment = _compatibility_adjustment(
                        exc,
                        token_limit_parameter=token_limit_parameter,
                        include_temperature=include_temperature,
                        include_stream_options=False,
                        include_reasoning_effort=include_reasoning_effort,
                        include_verbosity=include_verbosity,
                        tried=tried_compatibility_adjustments,
                    )
                    if adjustment == "max_completion_tokens":
                        token_limit_parameter = "max_completion_tokens"
                    elif adjustment == "temperature":
                        include_temperature = False
                    elif adjustment == "reasoning_effort":
                        include_reasoning_effort = False
                    elif adjustment == "verbosity":
                        include_verbosity = False
                    else:
                        last_error = exc
                        break
                    tried_compatibility_adjustments.add(adjustment)

            if attempt >= self._max_retries or not _is_retryable_error(last_error):
                break
            _sleep_before_retry(
                self._backoff_seconds * (2 ** (attempt - 1)),
                deadline=initial_output_deadline,
                timeout_seconds=self._request_timeout_seconds,
            )

        raise OpenAICompatibleProviderError(
            f"OpenAI-compatible chat completion failed after {attempts_made} attempt(s): "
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

        initial_output_deadline = time.monotonic() + self._request_timeout_seconds
        token_limit_parameter = (
            "max_completion_tokens"
            if _prefers_max_completion_tokens(self._model_name)
            else "max_tokens"
        )
        include_temperature = not _uses_default_temperature_only(self._model_name)
        include_stream_options = self._stream_include_usage
        include_reasoning_controls = _supports_reasoning_controls(self._model_name)
        include_reasoning_effort = include_reasoning_controls and bool(self._reasoning_effort)
        include_verbosity = include_reasoning_controls and bool(self._verbosity)
        last_error: Exception | None = None
        emitted_output = False

        attempts_made = 0
        for attempt in range(1, self._max_retries + 1):
            attempts_made = attempt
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
                        include_reasoning_effort=include_reasoning_effort,
                        include_verbosity=include_verbosity,
                        deadline=initial_output_deadline,
                    )
                    for delta in _stream_deltas_from_chat_completion(
                        stream, fallback_model=self._model_name
                    ):
                        # The short application budget protects time-to-first-output.
                        # Once an SSE stream is active, the SDK's read timeout still
                        # protects every network read; imposing the same value as a
                        # total response deadline would abort healthy long answers.
                        if not emitted_output:
                            _ensure_before_deadline(
                                initial_output_deadline,
                                self._request_timeout_seconds,
                            )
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
                    adjustment = _compatibility_adjustment(
                        exc,
                        token_limit_parameter=token_limit_parameter,
                        include_temperature=include_temperature,
                        include_stream_options=include_stream_options,
                        include_reasoning_effort=include_reasoning_effort,
                        include_verbosity=include_verbosity,
                        tried=tried_compatibility_adjustments,
                    )
                    if adjustment == "max_completion_tokens":
                        token_limit_parameter = "max_completion_tokens"
                    elif adjustment == "temperature":
                        include_temperature = False
                    elif adjustment == "stream_options":
                        include_stream_options = False
                    elif adjustment == "reasoning_effort":
                        include_reasoning_effort = False
                    elif adjustment == "verbosity":
                        include_verbosity = False
                    else:
                        last_error = exc
                        break

                    tried_compatibility_adjustments.add(adjustment)
                    last_error = exc
                    continue

            if attempt < self._max_retries and _is_retryable_error(last_error):
                _sleep_before_retry(
                    self._backoff_seconds * (2 ** (attempt - 1)),
                    deadline=initial_output_deadline,
                    timeout_seconds=self._request_timeout_seconds,
                )
            else:
                break

        raise OpenAICompatibleProviderError(
            f"OpenAI-compatible streaming chat completion failed after "
            f"{attempts_made} attempt(s): {last_error}"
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
        include_reasoning_effort: bool = False,
        include_verbosity: bool = False,
        deadline: float | None = None,
    ) -> Any:
        request = {
            "model": self._model_name,
            "messages": messages,
            token_limit_parameter: max_tokens,
        }
        if include_temperature:
            request["temperature"] = temperature
        if include_reasoning_effort and self._reasoning_effort:
            request["reasoning_effort"] = self._reasoning_effort
        if include_verbosity and self._verbosity:
            request["verbosity"] = self._verbosity
        if stream:
            request["stream"] = True
            if include_stream_options:
                request["stream_options"] = {"include_usage": True}
        client = self._client
        if deadline is not None:
            remaining = _remaining_seconds(deadline, self._request_timeout_seconds)
            with_options = getattr(client, "with_options", None)
            if callable(with_options):
                client = with_options(timeout=remaining)
        return client.chat.completions.create(**request)


def _configured_value(value: str | None, env_name: str) -> str:
    if value is not None:
        return value.strip()
    return (os.getenv(env_name) or "").strip()


def _optional_control_value(
    value: str | None,
    env_name: str,
    default: str,
) -> str | None:
    configured = value if value is not None else os.getenv(env_name, default)
    normalized = str(configured or "").strip()
    if normalized.casefold() in {"", "none", "off", "disabled"}:
        return None
    return normalized


def _compatibility_adjustment(
    exc: Exception,
    *,
    token_limit_parameter: str,
    include_temperature: bool,
    include_stream_options: bool,
    include_reasoning_effort: bool,
    include_verbosity: bool,
    tried: set[str],
) -> str | None:
    if (
        token_limit_parameter == "max_tokens"
        and _is_unsupported_max_tokens_error(exc)
        and "max_completion_tokens" not in tried
    ):
        return "max_completion_tokens"
    if (
        include_temperature
        and _is_unsupported_temperature_error(exc)
        and "temperature" not in tried
    ):
        return "temperature"
    if (
        include_stream_options
        and _is_unsupported_stream_options_error(exc)
        and "stream_options" not in tried
    ):
        return "stream_options"
    if (
        include_reasoning_effort
        and _is_unsupported_named_parameter_error(exc, "reasoning_effort")
        and "reasoning_effort" not in tried
    ):
        return "reasoning_effort"
    if (
        include_verbosity
        and _is_unsupported_named_parameter_error(exc, "verbosity")
        and "verbosity" not in tried
    ):
        return "verbosity"
    return None


def _is_retryable_error(exc: Exception | None) -> bool:
    if exc is None:
        return False
    status_code = getattr(exc, "status_code", None)
    if isinstance(status_code, int):
        return status_code in {408, 409, 429} or status_code >= 500
    error_name = exc.__class__.__name__.casefold()
    if any(marker in error_name for marker in ("timeout", "connection", "ratelimit")):
        return True
    message = str(exc).casefold()
    return any(
        marker in message
        for marker in (
            "timed out",
            "timeout",
            "connection reset",
            "connection refused",
            "temporarily unavailable",
        )
    )


def _remaining_seconds(deadline: float, timeout_seconds: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise OpenAICompatibleProviderError(
            f"LLM request exceeded the {timeout_seconds:g}-second application deadline."
        )
    return remaining


def _ensure_before_deadline(deadline: float, timeout_seconds: float) -> None:
    _remaining_seconds(deadline, timeout_seconds)


def _sleep_before_retry(
    delay_seconds: float,
    *,
    deadline: float,
    timeout_seconds: float,
) -> None:
    remaining = _remaining_seconds(deadline, timeout_seconds)
    if delay_seconds >= remaining:
        raise OpenAICompatibleProviderError(
            f"LLM retry budget exceeded the {timeout_seconds:g}-second application deadline."
        )
    if delay_seconds > 0:
        time.sleep(delay_seconds)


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


def _is_unsupported_named_parameter_error(exc: Exception, parameter: str) -> bool:
    message = str(exc).casefold()
    normalized_parameter = parameter.casefold()
    return normalized_parameter in message and any(
        marker in message
        for marker in (
            "unsupported",
            "unknown parameter",
            "not supported",
            "unrecognized",
            "extra inputs are not permitted",
        )
    )


def _prefers_max_completion_tokens(model_name: str) -> bool:
    normalized = model_name.casefold()
    return normalized.startswith(("gpt-5", "o1", "o3", "o4"))


def _uses_default_temperature_only(model_name: str) -> bool:
    normalized = model_name.casefold()
    return normalized.startswith(("gpt-5", "o1", "o3", "o4"))


def _supports_reasoning_controls(model_name: str) -> bool:
    normalized = model_name.casefold()
    return normalized.startswith(("gpt-5", "o1", "o3", "o4"))
