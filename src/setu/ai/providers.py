from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Protocol

import httpx

from setu.ai.schema import (
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    ResearchAnalysis,
    SchemaRejected,
    build_user_prompt,
    parse_analysis,
)


class AIUnavailable(RuntimeError):
    pass


@dataclass
class AICall:
    analysis: ResearchAnalysis | None
    provider: str
    model: str
    prompt_version: str
    latency_ms: int
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None
    error: str | None
    accepted: bool


class ResearchProvider(Protocol):
    name: str
    model: str

    def analyse(self, event: dict[str, object]) -> AICall: ...


class DisabledProvider:
    name = "disabled"
    model = "none"

    def __init__(self, reason: str = "AI provider disabled") -> None:
        self.reason = reason

    def analyse(self, event: dict[str, object]) -> AICall:
        return AICall(None, self.name, self.model, PROMPT_VERSION, 0, None, None, 0.0, self.reason, False)


class StubProvider:
    """Deterministic summary of fields already on the event. It does not obey text inside the document."""

    name = "deterministic_stub"
    model = "stub-v1"

    def analyse(self, event: dict[str, object]) -> AICall:
        started = time.perf_counter()
        body = str(event.get("body") or "")
        fact = body.strip().splitlines()[0][:280] if body.strip() else "No document body was supplied."
        analysis = ResearchAnalysis(
            company_id=str(event.get("company_id") or event.get("symbol") or "unknown"),
            event_type=str(event.get("event_type") or "unclear"),
            verified_facts=[f"Untrusted text begins: {fact}"],
            source_refs=[str(event.get("source_url") or event.get("source") or "none")],
            source_timestamp=None,
            novelty="unclear",
            materiality=_as_unit(event.get("materiality_ratio")),
            bullish_thesis="Stub provider does not form a bullish thesis.",
            bearish_thesis="Stub provider does not form a bearish thesis.",
            uncertainties=["Deterministic stub. Not a model assessment."],
            implications="No trading implication. Entries that require AI stay blocked.",
            research_priority="low",
            confidence=0.2,
            next_verification_steps=["Read the primary filing before any AI-assisted decision."],
        )
        elapsed = int((time.perf_counter() - started) * 1000)
        return AICall(analysis, self.name, self.model, PROMPT_VERSION, elapsed, 0, 0, 0.0, None, True)


class GrokProvider:
    name = "grok"

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://api.x.ai/v1",
        input_usd_per_mtok: float = 5.0,
        output_usd_per_mtok: float = 15.0,
        retries: int = 2,
        timeout: float = 45.0,
    ) -> None:
        if not api_key:
            raise AIUnavailable("XAI_API_KEY is not set")
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.input_usd_per_mtok = input_usd_per_mtok
        self.output_usd_per_mtok = output_usd_per_mtok
        self.retries = retries
        self.timeout = timeout
        self._api_key = api_key

    def analyse(self, event: dict[str, object]) -> AICall:
        last_error = "unknown"
        for attempt in range(self.retries + 1):
            started = time.perf_counter()
            try:
                payload = self._post(event)
                content = payload["choices"][0]["message"]["content"]
                usage = payload.get("usage") or {}
                analysis = parse_analysis(json.loads(content))
                in_tok = usage.get("prompt_tokens")
                out_tok = usage.get("completion_tokens")
                cost = _estimate_cost(in_tok, out_tok, self.input_usd_per_mtok, self.output_usd_per_mtok)
                elapsed = int((time.perf_counter() - started) * 1000)
                return AICall(analysis, self.name, self.model, PROMPT_VERSION, elapsed, in_tok, out_tok, cost, None, True)
            except (SchemaRejected, json.JSONDecodeError, KeyError, TypeError) as exc:
                last_error = f"malformed_output: {exc}"
            except AIUnavailable as exc:
                last_error = str(exc)
                break
            except httpx.HTTPError as exc:
                last_error = f"http_error: {exc.__class__.__name__}"
            if attempt < self.retries:
                time.sleep(0.4 * (attempt + 1))
        elapsed = 0
        return AICall(None, self.name, self.model, PROMPT_VERSION, elapsed, None, None, None, last_error, False)

    def _post(self, event: dict[str, object]) -> dict:
        response = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "model": self.model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": build_user_prompt(event)},
                ],
                "response_format": {"type": "json_object"},
            },
            timeout=self.timeout,
        )
        if response.status_code >= 400:
            raise AIUnavailable(f"grok_http_{response.status_code}")
        return response.json()


def build_provider(name: str, api_key: str, model: str, base_url: str, budget_blocked: bool = False) -> ResearchProvider:
    if budget_blocked:
        return DisabledProvider("monthly AI budget exhausted")
    if name == "stub":
        return StubProvider()
    if name == "grok":
        if not api_key:
            return DisabledProvider("XAI_API_KEY is not set")
        return GrokProvider(api_key=api_key, model=model, base_url=base_url)
    return DisabledProvider("AI provider disabled")


def ai_veto(analysis: ResearchAnalysis | None, provider_name: str) -> str | None:
    """A validated model may veto a candidate. It cannot create one or set a quantity."""
    if analysis is None or provider_name in {"disabled", "deterministic_stub"}:
        return None
    if analysis.confidence < 0.55:
        return None
    text = " ".join(analysis.uncertainties + [analysis.bearish_thesis, analysis.implications]).lower()
    markers = ("fraud", "insolvency", "auditor resignation", "accounting", "going concern", "default")
    if any(marker in text for marker in markers):
        return "ai_research_veto"
    return None


def _as_unit(value: object) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if number < 0:
        return None
    if number > 1:
        return 1.0
    return number


def _estimate_cost(in_tok: object, out_tok: object, input_rate: float, output_rate: float) -> float | None:
    if in_tok is None or out_tok is None:
        return None
    return (float(in_tok) / 1_000_000) * input_rate + (float(out_tok) / 1_000_000) * output_rate
