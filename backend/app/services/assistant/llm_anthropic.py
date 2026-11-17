"""Optional Anthropic (Claude) client for ``LlmGenerator``.

Used only when ``ASSISTANT_GENERATION_MODE=llm``, ``ASSISTANT_LLM_PROVIDER=anthropic`` and
an explicit ``ASSISTANT_LLM_API_KEY`` are all configured; the ``anthropic`` package is an
optional extra (``pip install -e ".[llm]"``). Nothing is sent to a third party otherwise.
When enabled, the question and the retrieved official passages (no personal data) are sent
to the provider; review the provider's data terms before enabling it.

Structured outputs (``output_config.format`` with a JSON schema) constrain the reply; the
server-side refusal fallback is enabled. This adapter has not been exercised against the
live API in this repository (no credentials were configured); tests use a fake client.
"""

import json
from typing import Any

from app.services.assistant.errors import GenerationError

DEFAULT_MODEL = "claude-opus-5-5"


class LlmConfigurationError(RuntimeError):
    pass


class AnthropicLlmClient:
    provider = "anthropic"

    def __init__(self, *, api_key: str, model: str = DEFAULT_MODEL, timeout_seconds: float = 15.0):
        try:
            import anthropic
        except ImportError as exc:  # optional dependency
            raise LlmConfigurationError(
                'The "anthropic" package is not installed (pip install -e ".[llm]").'
            ) from exc
        self._anthropic = anthropic
        self.model = model
        # The key is passed explicitly: ambient credentials are never picked up silently.
        self._client = anthropic.Anthropic(api_key=api_key, timeout=timeout_seconds, max_retries=1)

    def generate_json(self, *, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        anthropic = self._anthropic
        try:
            response = self._client.beta.messages.create(
                model=self.model,
                max_tokens=4000,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": schema},
                },
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.APIConnectionError as exc:
            raise GenerationError("The language model could not be reached.") from exc
        except anthropic.APIStatusError as exc:
            raise GenerationError(f"The language model returned HTTP {exc.status_code}.") from exc
        if response.stop_reason in ("refusal", "max_tokens"):
            raise GenerationError(f"The language model stopped ({response.stop_reason}).")
        text = next((block.text for block in response.content if block.type == "text"), None)
        if text is None:
            raise GenerationError("The language model returned no text.")
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise GenerationError("The language model returned invalid JSON.") from exc
