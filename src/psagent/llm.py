"""Provider-agnostic LLM interface and implementations (Gemini + offline FakeLLM).

Why this exists:
    Keeping all LLM calls behind a single tiny `LLMProvider` protocol lets us
    swap model backends without rewriting the agent loop, and lets tests run
    100% offline with scripted `FakeLLM` responses.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from psagent.config import Settings, load_settings

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"


@dataclass(frozen=True)
class ToolSpec:
    """Provider-neutral JSON-schema description of a callable agent tool."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """Normalized tool invocation requested by an LLM."""

    name: str
    arguments: dict[str, Any]
    call_id: str = ""


@dataclass(frozen=True)
class LLMResponse:
    """Normalized LLM output containing text, tool calls, or both."""

    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()


class LLMProvider(Protocol):
    """Minimal chat-with-tools interface implemented by every LLM backend."""

    def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
    ) -> LLMResponse:
        """Return the next assistant text response or tool calls."""
        ...


class FakeLLM:
    """Deterministic scripted LLM for offline unit and agent-loop tests."""

    def __init__(self, responses: Sequence[LLMResponse]) -> None:
        self._responses = list(responses)
        self._index = 0
        self.calls: list[dict[str, Any]] = []

    def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
    ) -> LLMResponse:
        """Record inputs for assertions and return the next scripted LLMResponse."""
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "messages": [dict(msg) for msg in messages],
                "tools": [tool.name for tool in tools],
            }
        )
        if self._index >= len(self._responses):
            raise RuntimeError(
                f"FakeLLM ran out of scripted responses after {self._index} calls."
            )
        response = self._responses[self._index]
        self._index += 1
        return response


class GeminiLLM:
    """Google Gemini backend using `google-genai` with manual tool execution."""

    def __init__(self, api_key: str, model: str = DEFAULT_GEMINI_MODEL) -> None:
        if not api_key.strip():
            raise ValueError("GEMINI_API_KEY is required when LLM_PROVIDER=gemini.")
        self.api_key = api_key.strip()
        self.model = model.strip() or DEFAULT_GEMINI_MODEL
        self._client: Any = None

    def _get_client(self) -> Any:
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
    ) -> LLMResponse:
        """Invoke Gemini with automatic function calling disabled."""
        from google.genai import types

        declarations = [
            types.FunctionDeclaration(
                name=tool.name,
                description=tool.description,
                parameters_json_schema=tool.parameters,
            )
            for tool in tools
        ]
        gemini_tools = [types.Tool(function_declarations=declarations)] if declarations else None

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=gemini_tools,
            # Keep control in our explicit Python loop rather than SDK auto-calling.
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        contents = _to_gemini_contents(messages, types)
        raw = self._get_client().models.generate_content(
            model=self.model,
            contents=contents,
            config=config,
        )
        return _from_gemini_response(raw)


def _to_gemini_contents(messages: list[dict[str, Any]], types: Any) -> list[Any]:
    """Translate provider-neutral chat messages into `google-genai` Content objects."""
    contents: list[Any] = []
    pending_tool_parts: list[Any] = []

    def _flush_tool_parts() -> None:
        if pending_tool_parts:
            contents.append(types.Content(role="user", parts=list(pending_tool_parts)))
            pending_tool_parts.clear()

    for msg in messages:
        role = msg["role"]
        if role == "tool":
            pending_tool_parts.append(
                types.Part.from_function_response(
                    name=str(msg["name"]),
                    response={"result": str(msg["content"])},
                )
            )
            continue

        _flush_tool_parts()
        if role == "user":
            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=str(msg.get("content", "")))],
                )
            )
        elif role == "assistant":
            parts: list[Any] = []
            text = str(msg.get("content", ""))
            if text:
                parts.append(types.Part.from_text(text=text))
            for call in msg.get("tool_calls", ()):
                parts.append(
                    types.Part.from_function_call(
                        name=call.name,
                        args=dict(call.arguments),
                    )
                )
            contents.append(types.Content(role="model", parts=parts))
        else:
            raise ValueError(f"Unsupported message role: {role!r}")

    _flush_tool_parts()
    return contents


def _from_gemini_response(raw: Any) -> LLMResponse:
    """Extract normalized text and ToolCall objects from a Gemini response."""
    tool_calls: list[ToolCall] = []
    text_parts: list[str] = []

    candidates = getattr(raw, "candidates", None) or []
    if candidates:
        content = getattr(candidates[0], "content", None)
        parts = getattr(content, "parts", None) or []
        for idx, part in enumerate(parts):
            fn_call = getattr(part, "function_call", None)
            if fn_call is not None:
                args = getattr(fn_call, "args", None) or {}
                tool_calls.append(
                    ToolCall(
                        name=str(fn_call.name),
                        arguments=dict(args),
                        call_id=f"call_{idx}",
                    )
                )
            part_text = getattr(part, "text", None)
            if part_text:
                text_parts.append(str(part_text))

    return LLMResponse(text="".join(text_parts), tool_calls=tuple(tool_calls))


def build_llm(settings: Settings | None = None) -> LLMProvider:
    """Construct the configured LLM backend from `.env` settings."""
    cfg = settings or load_settings()
    provider = cfg.llm_provider.strip().lower()
    if provider == "gemini":
        return GeminiLLM(
            api_key=cfg.gemini_api_key,
            model=cfg.gemini_model or DEFAULT_GEMINI_MODEL,
        )
    if provider == "fake":
        return FakeLLM([])
    raise ValueError(f"Unsupported LLM_PROVIDER: {cfg.llm_provider!r}. Use 'gemini' or 'fake'.")
