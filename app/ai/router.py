"""AI router: task → provider mapping, retries, fallback, cost tracking (spec §54–§56).

Every AI call goes through the router so usage/cost is recorded even for
failures, transient errors are retried once, and a failing real provider
falls back to the deterministic mock instead of breaking the bot.
"""

from __future__ import annotations

import time
from typing import Any

from pydantic import ValidationError

from app.ai.mock_provider import MockImageProvider, MockTextProvider, MockVisionProvider
from app.ai.openai_compat import OpenAICompatError, OpenAICompatProvider
from app.ai.schemas import (
    ParsedContext, StylistRanking, TextGenerationProvider, VisionProvider,
    WardrobeAttributes, ImageGenerationProvider,
)
from app.config import Settings
from app.logging_setup import get_logger
from app.repositories.platform import AIUsageRepository

logger = get_logger(__name__)

# Rough per-1K-token USD prices for cost estimation; provider-specific enough
# for anomaly detection, not for invoicing (spec §55).
PRICE_PER_1K = {
    "gpt-4o-mini": (0.00015, 0.0006),
    "gpt-4o": (0.0025, 0.01),
}
DEFAULT_PRICE = (0.0005, 0.0015)

TASK_VISION = "vision_analysis"
TASK_CONTEXT = "context_parsing"
TASK_STYLIST = "outfit_stylist"
TASK_IMAGE = "image_generation"


class AIRouter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.mock_text = MockTextProvider()
        self.mock_vision = MockVisionProvider()
        self.mock_image = MockImageProvider()
        real = None
        if settings.ai_provider == "openai_compatible" and settings.ai_api_key:
            real = OpenAICompatProvider(
                base_url=settings.ai_base_url,
                api_key=settings.ai_api_key,
                timeout=settings.ai_request_timeout,
            )
        self.real: OpenAICompatProvider | None = real

    def estimate_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        pin, pout = PRICE_PER_1K.get(model, DEFAULT_PRICE)
        return round(input_tokens / 1000 * pin + output_tokens / 1000 * pout, 6)

    async def _tracked(
        self,
        *,
        user_id: Any,
        task: str,
        provider: str,
        model: str,
        usage_repo: AIUsageRepository | None,
        fn,
    ) -> Any:
        started = time.monotonic()
        usage_tokens: dict = {"input_tokens": 0, "output_tokens": 0}
        try:
            result = await fn(usage_tokens)
        except Exception as exc:
            latency = int((time.monotonic() - started) * 1000)
            if usage_repo:
                await usage_repo.record(
                    user_id=user_id, provider=provider, model=model, task=task,
                    latency_ms=latency, success=False, error=str(exc)[:500],
                )
            logger.warning("ai_call_failed", extra={"task": task, "provider": provider})
            raise
        latency = int((time.monotonic() - started) * 1000)
        if usage_repo:
            await usage_repo.record(
                user_id=user_id, provider=provider, model=model, task=task,
                input_tokens=usage_tokens["input_tokens"],
                output_tokens=usage_tokens["output_tokens"],
                latency_ms=latency,
                estimated_cost_us=self.estimate_cost(
                    model, usage_tokens["input_tokens"], usage_tokens["output_tokens"]
                ),
            )
        return result

    async def analyze_item(
        self,
        *,
        user_id: Any,
        image_bytes: bytes | None,
        caption: str | None,
        usage_repo: AIUsageRepository | None = None,
    ) -> WardrobeAttributes:
        """Vision task. Real provider (1 retry) → mock fallback (spec §12, §56)."""
        if self.real:
            for _attempt in range(2):
                async def call(u: dict) -> WardrobeAttributes:
                    return await self.real.analyze_item(
                        image_bytes=image_bytes, caption=caption,
                        model=self.settings.ai_vision_model,
                    )
                try:
                    return await self._tracked(
                        user_id=user_id, task=TASK_VISION, provider=self.real.name,
                        model=self.settings.ai_vision_model, usage_repo=usage_repo, fn=call,
                    )
                except (OpenAICompatError, ValidationError, TimeoutError):
                    continue
            if not self.settings.ai_fallback_to_mock:
                raise RuntimeError("vision provider failed")
        return await self._tracked(
            user_id=user_id, task=TASK_VISION, provider=self.mock_vision.name,
            model="mock", usage_repo=usage_repo,
            fn=lambda u: self.mock_vision.analyze_item(
                image_bytes=image_bytes, caption=caption, model="mock"
            ),
        )

    async def parse_context(
        self,
        *,
        user_id: Any,
        text: str,
        usage_repo: AIUsageRepository | None = None,
    ) -> ParsedContext | None:
        """Optional AI context extraction; deterministic parser is primary (spec §27)."""
        if not self.real:
            return None
        from app.ai.prompts import CONTEXT_PARSER_V1

        schema_hint = (
            'JSON: {"occasion": str|null, "location_text": str|null, "day": '
            '"today"|"tomorrow"|null, "start_hour": 0-23|null, "duration_hours": '
            "float|null, " '"formality_hint": 0..1|null, "warmer": bool, "cooler": bool, '
            '"more_casual": bool, "more_formal": bool, "exclude_categories": [str], '
            '"pin_item_query": str|null, "footwear_query": str|null, "confidence": 0..1}'
        )
        try:
            async def call(u: dict) -> dict:
                return await self.real.complete_json(
                    system=f"{CONTEXT_PARSER_V1}\n{schema_hint}",
                    user=f"DATA — now: 2026-01-01T12:00; message: {text}",
                    model=self.settings.ai_chat_model,
                )
            data = await self._tracked(
                user_id=user_id, task=TASK_CONTEXT, provider=self.real.name,
                model=self.settings.ai_chat_model, usage_repo=usage_repo, fn=call,
            )
            return ParsedContext.model_validate(data)
        except (OpenAICompatError, ValidationError, TimeoutError):
            return None

    async def rank_outfits(
        self,
        *,
        user_id: Any,
        data_block: str,
        usage_repo: AIUsageRepository | None = None,
    ) -> StylistRanking | None:
        """Optional stylistic AI rerank. Malformed output → None → deterministic path."""
        if not self.real:
            return None
        from app.ai.prompts import OUTFIT_STYLIST_V1

        schema_hint = (
            'JSON: {"outfits": [{"item_ids": ["..."], "style_label": str|null, '
            '"confidence": 0..1, "reason": str|null}] } max 3 outfits, ids from DATA only.'
        )
        try:
            async def call(u: dict) -> dict:
                return await self.real.complete_json(
                    system=f"{OUTFIT_STYLIST_V1}\n{schema_hint}",
                    user=f"DATA:\n{data_block}",
                    model=self.settings.ai_chat_model,
                )
            data = await self._tracked(
                user_id=user_id, task=TASK_STYLIST, provider=self.real.name,
                model=self.settings.ai_chat_model, usage_repo=usage_repo, fn=call,
            )
            return StylistRanking.model_validate(data)
        except (OpenAICompatError, ValidationError, TimeoutError):
            return None

    async def generate_visual(
        self,
        *,
        user_id: Any,
        prompt: str,
        usage_repo: AIUsageRepository | None = None,
    ) -> bytes | None:
        """Visualization. Failures → None → item-composition fallback (§49–§50)."""
        if self.real and self.settings.image_api_key:
            try:
                async def call(u: dict) -> bytes | None:
                    return await self._generate_image_http(prompt)
                return await self._tracked(
                    user_id=user_id, task=TASK_IMAGE, provider=self.real.name,
                    model=self.settings.image_model, usage_repo=usage_repo, fn=call,
                )
            except (OpenAICompatError, TimeoutError):
                return None
        return None  # honest no-image fallback; recommendations never depend on it

    async def _generate_image_http(self, prompt: str) -> bytes | None:
        import base64

        import httpx

        payload = {
            "model": self.settings.image_model,
            "prompt": prompt,
            "n": 1,
            "size": "1024x1024",
            "response_format": "b64_json",
        }
        async with httpx.AsyncClient(timeout=self.settings.ai_request_timeout) as client:
            response = await client.post(
                f"{self.settings.ai_base_url.rstrip('/')}/images/generations",
                json=payload,
                headers={"Authorization": f"Bearer {self.settings.image_api_key}"},
            )
        if response.status_code >= 400:
            raise OpenAICompatError(f"image provider http {response.status_code}")
        data = response.json()
        try:
            b64 = data["data"][0]["b64_json"]
            return base64.b64decode(b64)
        except (KeyError, IndexError, ValueError) as exc:
            raise OpenAICompatError("malformed image response") from exc
