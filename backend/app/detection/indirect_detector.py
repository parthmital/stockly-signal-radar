"""Hybrid indirect buying-signal detector.

Supports pluggable LLM classifiers (OpenAI, Gemini, Anthropic, DeepSeek, Ollama) with
strict word-for-word quote verification, plus a deterministic contextual
semantic-frame fallback and a cross-posting pattern detector.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from app.config import RadarSettings, get_settings
from app.detection.quote_verifier import split_sentences, verify_quote_in_source
from app.detection.signal_catalog import (
    SignalCatalog,
    build_match_id,
    get_signal_catalog,
    has_negative_exclusion,
)
from app.models import RawDocument, SignalMatch
from app.security import scrub_sensitive_text

logger = logging.getLogger("signal_radar.detection")

SYSTEM_PROMPT = """You are Signal Radar, a GTM analyst for manufacturing.
- You look for business pain, not technology buzzwords
- You never report a signal without a word-for-word quote from the source
- You say whether each signal is stated or inferred
- You favor precision over recall, because a false Hot lead wastes a rep's time
- You weigh signals by strength and recency
- You always return structured output

Return JSON with key "matches": a list of objects with fields:
signal_id, match_type ("indirect"),
evidence_quote (MUST appear word-for-word as a complete sentence or clause in the document),
confidence (0.0 to 1.0), reason (one concise sentence).
Rules:
- Only report ACTIVE or CURRENT operational pain; ignore past-tense or resolved problems
  (e.g., "eliminated", "used to", "turnaround completed").
- Ignore software/IT Agile Kanban, sprint planning, and HR/labor/staffing shortages.
- Never repeat signal IDs listed under "Already matched directly".
If no indirect buying signals exist, return {"matches": []}.
"""

# Approximate USD rates per 1M tokens for transparent cost tracking
_PRICE_PER_1M: dict[str, tuple[float, float]] = {
    "openai": (0.15, 0.60),
    "gemini": (0.10, 0.40),
    "anthropic": (0.80, 4.00),
    "deepseek": (0.30, 1.20),
    "ollama": (0.0, 0.0),
}


@dataclass
class LlmUsageStats:
    """Accumulated token and cost telemetry for one run."""

    mode: str = "semantic_frame_fallback"
    tokens_input: int = 0
    tokens_output: int = 0
    cost_usd: float = 0.0


def resolve_llm_provider(settings: RadarSettings | None = None) -> str:
    """Determine active indirect classifier mode from settings and available keys."""
    cfg = settings or get_settings()
    choice = cfg.radar_llm_provider.strip().lower()
    if choice == "disabled":
        return "semantic_frame_fallback"
    if choice == "openai" and cfg.openai_api_key:
        return "openai"
    if choice == "gemini" and cfg.gemini_api_key:
        return "gemini"
    if choice == "anthropic" and cfg.anthropic_api_key:
        return "anthropic"
    if choice == "deepseek" and getattr(cfg, "deepseek_api_key", ""):
        return "deepseek"
    if choice == "ollama":
        return "ollama"
    if choice == "auto":
        if cfg.openai_api_key:
            return "openai"
        if cfg.gemini_api_key:
            return "gemini"
        if cfg.anthropic_api_key:
            return "anthropic"
        if getattr(cfg, "deepseek_api_key", ""):
            return "deepseek"
    return "semantic_frame_fallback"


def _detect_indirect_with_frames(
    doc: RawDocument,
    canonical_company: str,
    domain: str,
    catalog: SignalCatalog,
    exclude_signal_ids: set[str],
) -> list[SignalMatch]:
    """Detect implied pain using sentence-level anchor + context co-occurrence frames."""
    searchable = f"{doc.title}\n{doc.body_text}"
    sentences = split_sentences(searchable)
    matches: list[SignalMatch] = []

    for signal in catalog.signals:
        if signal.id in exclude_signal_ids or not signal.indirect_frames:
            continue

        matched_for_signal = False
        for sentence in sentences:
            if has_negative_exclusion(signal, sentence):
                continue
            for frame in signal.indirect_frames:
                has_anchor = any(a.search(sentence) for a in frame.anchor_patterns)
                if not has_anchor:
                    continue
                has_context = not frame.context_patterns or any(
                    c.search(sentence) for c in frame.context_patterns
                )
                if not has_context:
                    continue
                verified = verify_quote_in_source(sentence, searchable)
                if not verified:
                    continue
                matches.append(
                    SignalMatch(
                        match_id=build_match_id(doc.doc_id, signal.id, "indirect", verified),
                        company=doc.company_name,
                        canonical_company=canonical_company,
                        domain=domain,
                        signal_id=signal.id,
                        signal_name=signal.name,
                        strength=signal.strength,
                        match_type="indirect",
                        evidence_quote=verified,
                        source_type=doc.source_type,
                        source_name=doc.source_name,
                        source_url=doc.source_url,
                        published_at=doc.published_at,
                        confidence=frame.confidence,
                        reason=frame.reason,
                        stockly_alignment=list(signal.stockly_modules),
                        doc_id=doc.doc_id,
                    )
                )
                matched_for_signal = True
                break
            if matched_for_signal:
                break

    return matches


def _build_llm_user_prompt(
    doc: RawDocument,
    catalog: SignalCatalog,
    exclude_signal_ids: set[str] | None = None,
) -> str:
    excluded = exclude_signal_ids or set()
    signal_lines: list[str] = []
    for s in catalog.signals:
        if s.id in excluded:
            continue
        hints = "; ".join(dict.fromkeys(f.reason.rstrip(".") for f in s.indirect_frames[:2]))
        hint_suffix = f" [Examples: {hints}]" if hints else ""
        signal_lines.append(f"- {s.id} ({s.strength}): {s.name}{hint_suffix}")
    already_matched = ", ".join(sorted(excluded)) if excluded else "none"
    excerpt = f"{doc.title}\n{doc.body_text[:4500]}"
    return (
        f"Company: {doc.company_name}\nSource: {doc.source_type}\n"
        f"Already matched directly (do not repeat): {already_matched}\n"
        f"Candidate signals:\n" + "\n".join(signal_lines) + "\n\n"
        f"Document text:\n{excerpt}"
    )


def _extract_json_object(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL)
    return json.loads(cleaned)


async def _call_llm_classifier(
    client: httpx.AsyncClient,
    provider: str,
    settings: RadarSettings,
    doc: RawDocument,
    catalog: SignalCatalog,
    usage: LlmUsageStats,
    exclude_signal_ids: set[str] | None = None,
) -> list[dict]:
    user_prompt = _build_llm_user_prompt(doc, catalog, exclude_signal_ids)
    raw_content = "{}"
    in_tok = 0
    out_tok = 0

    if provider in ("openai", "deepseek"):
        is_deepseek = provider == "deepseek"
        url = (
            "https://api.deepseek.com/chat/completions"
            if is_deepseek
            else "https://api.openai.com/v1/chat/completions"
        )
        api_key = settings.deepseek_api_key if is_deepseek else settings.openai_api_key
        model = settings.radar_llm_model or ("deepseek-flash" if is_deepseek else "gpt-4o-mini")
        body: dict[str, object] = {
            "model": model,
            "temperature": 0.1,
            "max_tokens": 900,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        }
        if is_deepseek:
            # Disable default high-effort CoT so high-throughput classification stays fast.
            body["thinking"] = {"type": "disabled"}
        resp = await client.post(
            url,
            headers={"Authorization": f"Bearer {api_key}"},
            json=body,
            timeout=25.0,
        )
        resp.raise_for_status()
        payload = resp.json()
        raw_content = payload["choices"][0]["message"]["content"]
        u = payload.get("usage", {})
        in_tok = int(u.get("prompt_tokens", 0))
        out_tok = int(u.get("completion_tokens", 0))

    elif provider == "gemini":
        model = settings.radar_llm_model or "gemini-2.0-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/" f"{model}:generateContent"
        resp = await client.post(
            url,
            headers={"x-goog-api-key": settings.gemini_api_key},
            json={
                "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {
                    "temperature": 0.1,
                    "responseMimeType": "application/json",
                },
            },
            timeout=25.0,
        )
        resp.raise_for_status()
        payload = resp.json()
        raw_content = payload["candidates"][0]["content"]["parts"][0]["text"]
        u = payload.get("usageMetadata", {})
        in_tok = int(u.get("promptTokenCount", 0))
        out_tok = int(u.get("candidatesTokenCount", 0))

    elif provider == "anthropic":
        model = settings.radar_llm_model or "claude-3-5-haiku-latest"
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": settings.anthropic_api_key,
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": model,
                "max_tokens": 900,
                "temperature": 0.1,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": user_prompt}],
            },
            timeout=25.0,
        )
        resp.raise_for_status()
        payload = resp.json()
        raw_content = payload["content"][0]["text"]
        u = payload.get("usage", {})
        in_tok = int(u.get("input_tokens", 0))
        out_tok = int(u.get("output_tokens", 0))

    elif provider == "ollama":
        model = settings.radar_llm_model or "llama3.1:8b"
        resp = await client.post(
            f"{settings.ollama_base_url.rstrip('/')}/api/chat",
            json={
                "model": model,
                "stream": False,
                "format": "json",
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=45.0,
        )
        resp.raise_for_status()
        payload = resp.json()
        raw_content = payload["message"]["content"]
        in_tok = int(payload.get("prompt_eval_count", 0))
        out_tok = int(payload.get("eval_count", 0))

    in_rate, out_rate = _PRICE_PER_1M.get(provider, (0.0, 0.0))
    usage.tokens_input += in_tok
    usage.tokens_output += out_tok
    usage.cost_usd += (in_tok * in_rate + out_tok * out_rate) / 1_000_000.0

    parsed = _extract_json_object(raw_content)
    items = parsed.get("matches", [])
    return items if isinstance(items, list) else []


async def detect_indirect_signals(
    doc: RawDocument,
    canonical_company: str,
    domain: str,
    exclude_signal_ids: set[str],
    usage: LlmUsageStats,
    catalog: SignalCatalog | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[SignalMatch]:
    """Detect implied buying signals via LLM when configured, else semantic frames."""
    active_catalog = catalog or get_signal_catalog()
    provider = resolve_llm_provider()
    settings = get_settings()

    if provider == "semantic_frame_fallback":
        usage.mode = "semantic_frame_fallback"
        return _detect_indirect_with_frames(
            doc, canonical_company, domain, active_catalog, exclude_signal_ids
        )

    usage.mode = f"llm:{provider}"
    searchable = f"{doc.title}\n{doc.body_text}"
    # Skip LLM spend on obviously unrelated roles (for example software UI or legal counsel)
    if not _is_supply_chain_relevant(searchable):
        return []

    owns_client = client is None
    http = client or httpx.AsyncClient()
    try:
        candidates = await _call_llm_classifier(
            http, provider, settings, doc, active_catalog, usage, exclude_signal_ids
        )
    except Exception as exc:
        logger.warning(
            "LLM classifier (%s) failed for %s; falling back to local semantic frames: %s",
            provider,
            doc.doc_id,
            scrub_sensitive_text(str(exc)),
        )
        return _detect_indirect_with_frames(
            doc, canonical_company, domain, active_catalog, exclude_signal_ids
        )
    finally:
        if owns_client:
            await http.aclose()

    verified_matches: list[SignalMatch] = []
    for item in candidates:
        signal_id = str(item.get("signal_id", ""))
        if signal_id not in active_catalog.by_id or signal_id in exclude_signal_ids:
            continue
        quote_raw = str(item.get("evidence_quote", ""))
        verified_quote = verify_quote_in_source(quote_raw, searchable)
        if not verified_quote:
            continue
        signal_def = active_catalog.by_id[signal_id]
        confidence = max(0.0, min(1.0, float(item.get("confidence", 0.75))))
        if confidence < 0.55:
            continue
        verified_matches.append(
            SignalMatch(
                match_id=build_match_id(doc.doc_id, signal_id, "indirect", verified_quote),
                company=doc.company_name,
                canonical_company=canonical_company,
                domain=domain,
                signal_id=signal_id,
                signal_name=signal_def.name,
                strength=signal_def.strength,
                match_type="indirect",
                evidence_quote=verified_quote,
                source_type=doc.source_type,
                source_name=doc.source_name,
                source_url=doc.source_url,
                published_at=doc.published_at,
                confidence=round(confidence, 3),
                reason=str(item.get("reason", "Inferred operational signal.")).strip(),
                stockly_alignment=list(signal_def.stockly_modules),
                doc_id=doc.doc_id,
            )
        )
    return verified_matches


_RELEVANCE_RE = re.compile(
    r"\b(?:inventory|supply\s+chain|materials?|planners?|planning|procurement|purchasing|"
    r"buyers?|mrp|erp|kanban|pfep|shortages?|stockouts?|expedit\w*|schedulers?|warehouses?|"
    r"suppliers?|vendors?|production|manufacturing|assembly|replenishment|downtime|"
    r"working\s+capital|cash\s+flow|safety\s+stock|lead\s+times?|clear-to-build|"
    r"work\s+orders?|build\s+plans?|freight)\b",
    re.IGNORECASE,
)


def _is_supply_chain_relevant(text: str) -> bool:
    return len(_RELEVANCE_RE.findall(text[:3000])) >= 2


def detect_cross_posting_patterns(
    company_docs: list[RawDocument],
    canonical_company: str,
    domain: str,
    catalog: SignalCatalog | None = None,
    reference_now: datetime | None = None,
) -> list[SignalMatch]:
    """Detect signals that live across a company's posting pattern rather than one posting.

    Specifically checks difficulty_hiring_experienced_planners:
    - Multiple open planner/scheduler roles simultaneously, or
    - Any planner role open/reposted for >= min_age_days (default 60/90 days).
    """
    active_catalog = catalog or get_signal_catalog()
    signal = active_catalog.by_id.get("difficulty_hiring_experienced_planners")
    if not signal or not signal.cross_posting_rule:
        return []

    rule = signal.cross_posting_rule
    now = reference_now or datetime.now(UTC)
    planner_docs: list[tuple[RawDocument, int | None]] = []

    for doc in company_docs:
        if doc.source_type != "job_posting":
            continue
        if rule.planner_title_pattern.search(doc.title):
            age_days: int | None = None
            if doc.published_at:
                try:
                    dt = datetime.fromisoformat(doc.published_at.replace("Z", "+00:00"))
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=UTC)
                    age_days = max(0, (now - dt).days)
                except ValueError:
                    age_days = None
            planner_docs.append((doc, age_days))

    if not planner_docs:
        return []

    aged_docs = [(d, a) for d, a in planner_docs if a is not None and a >= rule.min_age_days]
    if len(planner_docs) < rule.min_planner_roles and not aged_docs:
        return []

    anchor_doc, anchor_age = aged_docs[0] if aged_docs else planner_docs[0]
    searchable_anchor = f"{anchor_doc.title}\n{anchor_doc.body_text}"
    verified_quote = verify_quote_in_source(anchor_doc.title, searchable_anchor)
    if not verified_quote:
        return []

    if aged_docs and len(planner_docs) >= rule.min_planner_roles:
        reason = (
            f"{len(planner_docs)} open planning roles and role open {anchor_age}+ days "
            f"indicate sustained planner hiring friction."
        )
        confidence = 0.86
    elif aged_docs:
        reason = (
            f"Planner role open {anchor_age}+ days suggests difficulty filling planning talent."
        )
        confidence = 0.80
    else:
        titles_preview = ", ".join(d.title for d, _ in planner_docs[:3])
        reason = f"{len(planner_docs)} concurrent planning roles open ({titles_preview})."
        confidence = 0.78

    return [
        SignalMatch(
            match_id=build_match_id(anchor_doc.doc_id, signal.id, "indirect", verified_quote),
            company=anchor_doc.company_name,
            canonical_company=canonical_company,
            domain=domain,
            signal_id=signal.id,
            signal_name=signal.name,
            strength=signal.strength,
            match_type="indirect",
            evidence_quote=verified_quote,
            source_type=anchor_doc.source_type,
            source_name=anchor_doc.source_name,
            source_url=anchor_doc.source_url,
            published_at=anchor_doc.published_at,
            confidence=confidence,
            reason=reason,
            stockly_alignment=list(signal.stockly_modules),
            doc_id=anchor_doc.doc_id,
        )
    ]
