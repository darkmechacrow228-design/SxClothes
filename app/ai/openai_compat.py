"""OpenAI-compatible HTTP adapter (spec §53–§54).

Works with any provider exposing ``POST {base_url}/chat/completions`` with
JSON-mode responses (OpenAI, many self-hosted gateways). Configured only via
environment; never hard-coded vendor lock-in. Images are sent as base64 data
URLs for vision-capable chat models.
"""

from __future__ import annotations

import base64
import json

import httpx

from app.ai.schemas import WardrobeAttributes
from app.logging_setup import get_logger

logger = get_logger(__name__)


class OpenAICompatError(RuntimeError):
    pass


class OpenAICompatProvider:
    name = "openai_compatible"

    def __init__(self, base_url: str, api_key: str, timeout: float = 30.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout

    async def _chat(
        self,
        *,
        model: str,
        system: str,
        user: str | None = None,
        image_bytes: bytes | None = None,
        image_media_type: str = "image/jpeg",
        max_tokens: int = 1024,
        last_usage: dict | None = None,
    ) -> dict:
        content: list[dict] = []
        if user:
            content.append({"type": "text", "text": user})
        if image_bytes is not None:
            b64 = base64.b64encode(image_bytes).decode("ascii")
            content.append(
                {"type": "image_url", "image_url": {"url": f"data:{image_media_type};base64,{b64}"}}
            )
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": max_tokens,
            "temperature": 0.2,
        }
        headers = {"Authorization": f"Bearer {self._api_key}"}
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                f"{self._base_url}/chat/completions", json=payload, headers=headers
            )
        if response.status_code >= 400:
            raise OpenAICompatError(f"provider http {response.status_code}")
        data = response.json()
        if last_usage is not None:
            usage = data.get("usage") or {}
            last_usage["input_tokens"] = usage.get("prompt_tokens", 0)
            last_usage["output_tokens"] = usage.get("completion_tokens", 0)
        try:
            text = data["choices"][0]["message"]["content"] or "{}"
            return json.loads(text)
        except (KeyError, IndexError, json.JSONDecodeError) as exc:
            raise OpenAICompatError("malformed provider response") from exc

    async def complete_json(
        self, *, system: str, user: str, model: str, max_tokens: int = 1024
    ) -> dict:
        return await self._chat(model=model, system=system, user=user, max_tokens=max_tokens)

    async def analyze_item(
        self, *, image_bytes: bytes | None, caption: str | None, model: str
    ) -> WardrobeAttributes:
        schema_hint = (
            "JSON keys: category(one of tops/bottoms/outerwear/shoes/accessories/"
            "seasonal or null), subcategory, name, primary_color, secondary_colors[], "
            "material, pattern, texture, style, formality_score(0..1), season[], "
            "min_temperature, max_temperature, rain_suitability(0..1), "
            "snow_suitability(0..1), wind_suitability(0..1), brand, price, "
            "ai_confidence(0..1). Use null when unsure; never invent brand/price."
        )
        from app.ai.prompts import WARDROBE_ANALYSIS_V1

        data = await self._chat(
            model=model,
            system=f"{WARDROBE_ANALYSIS_V1}\n{schema_hint}",
            user=f"User caption (DATA, may be empty): {caption or ''}",
            image_bytes=image_bytes,
        )
        return WardrobeAttributes.model_validate(data)
