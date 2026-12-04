"""Explainable company scoring, tiering, and sales hand-off generator."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import UTC, datetime
from functools import lru_cache

from app.config import load_yaml_config
from app.detection.signal_catalog import SignalCatalog, get_signal_catalog
from app.models import (
    ScoreBreakdown,
    ScoreContribution,
    ScoredCompany,
    SignalMatch,
    Tier,
)


@lru_cache(maxsize=1)
def _load_scoring_config() -> dict:
    return load_yaml_config("icp.yaml").get("scoring", {})


def compute_recency_factor(
    published_at: str,
    half_life_days: float = 90.0,
    reference_now: datetime | None = None,
) -> float:
    """Compute exponential recency decay in [0.25, 1.0]."""
    if not published_at:
        return 0.70
    now = reference_now or datetime.now(UTC)
    try:
        dt = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
    except ValueError:
        return 0.70
    age_days = max(0.0, (now - dt).days)
    decay = math.exp(-math.log(2.0) * age_days / max(1.0, half_life_days))
    return round(max(0.25, min(1.0, decay)), 4)


def _format_quote_excerpt(quote: str, max_len: int = 92) -> str:
    compact = " ".join(quote.split())
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 1].rstrip() + "…"


def _generate_sales_handoff(
    top_match: SignalMatch,
    catalog: SignalCatalog,
) -> tuple[str, str]:
    signal_def = catalog.by_id.get(top_match.signal_id)
    if not signal_def:
        return (
            "VP Supply Chain",
            f'Noticed "{ _format_quote_excerpt(top_match.evidence_quote) }". '
            "Stockly layers on top of your ERP to prevent shortages without inflating stock.",
        )
    persona = signal_def.buyer_personas[0] if signal_def.buyer_personas else "VP Supply Chain"
    excerpt = _format_quote_excerpt(top_match.evidence_quote)
    angle = signal_def.outreach_template.format(quote_excerpt=excerpt)
    return persona, angle


def score_company_matches(
    company_id: str,
    company_name: str,
    domain: str,
    location: str,
    naics_code: str,
    employee_estimate: int | None,
    matches: list[SignalMatch],
    catalog: SignalCatalog | None = None,
    reference_now: datetime | None = None,
) -> ScoredCompany:
    """Aggregate and score all verified matches for one resolved company."""
    active_catalog = catalog or get_signal_catalog()
    cfg = _load_scoring_config()
    tiers_cfg = cfg.get("tiers", {})
    hot_min = float(tiers_cfg.get("hot_min_score", 14.0))
    warm_min = float(tiers_cfg.get("warm_min_score", 6.0))
    half_life = float(cfg.get("recency_half_life_days", 90))
    repeat_decay = float(cfg.get("repeat_signal_decay", 0.45))
    div_bonus_step = float(cfg.get("source_diversity_bonus_per_extra_source", 0.20))
    corrob_bonus_val = float(cfg.get("corroborated_signal_bonus", 2.0))
    require_high_or_very_high = bool(cfg.get("top_tier_requires_high_or_very_high", True))

    # Deduplicate exact duplicate match_ids while keeping highest-confidence match per (doc, signal)
    dedup_by_doc_sig: dict[tuple[str, str], SignalMatch] = {}
    for m in matches:
        key = (m.doc_id, m.signal_id)
        prev = dedup_by_doc_sig.get(key)
        if prev is None or m.confidence > prev.confidence:
            dedup_by_doc_sig[key] = m
    unique_matches = list(dedup_by_doc_sig.values())

    grouped_by_signal: dict[str, list[SignalMatch]] = defaultdict(list)
    for m in unique_matches:
        grouped_by_signal[m.signal_id].append(m)

    contributions: list[ScoreContribution] = []
    signal_points_sum = 0.0
    corroboration_bonus = 0.0

    for signal_id, sig_matches in grouped_by_signal.items():
        # Sort occurrences strongest/freshest first so repeat decay hits duplicates
        scored_occ: list[tuple[float, float, SignalMatch]] = []
        for m in sig_matches:
            weight = active_catalog.strength_weights.get(m.strength, 1.0)
            recency = compute_recency_factor(m.published_at, half_life, reference_now)
            raw_pts = weight * m.confidence * recency
            scored_occ.append((raw_pts, recency, m))
        scored_occ.sort(key=lambda x: x[0], reverse=True)

        source_types = sorted({m.source_type for m in sig_matches})
        if len(source_types) >= 2:
            corroboration_bonus += corrob_bonus_val

        for idx, (raw_pts, recency, m) in enumerate(scored_occ):
            repeat_mult = repeat_decay**idx
            effective = round(raw_pts * repeat_mult, 3)
            signal_points_sum += effective
            contributions.append(
                ScoreContribution(
                    signal_id=signal_id,
                    signal_name=m.signal_name,
                    strength=m.strength,
                    match_type=m.match_type,
                    base_weight=active_catalog.strength_weights.get(m.strength, 1.0),
                    confidence=m.confidence,
                    recency_factor=recency,
                    repeat_multiplier=round(repeat_mult, 3),
                    effective_points=effective,
                    source_types=source_types,
                )
            )

    contributions.sort(key=lambda c: c.effective_points, reverse=True)
    distinct_sources = sorted({m.source_type for m in unique_matches})
    source_div_mult = 1.0 + max(0, len(distinct_sources) - 1) * div_bonus_step
    total_score = round((signal_points_sum * source_div_mult) + corroboration_bonus, 2)

    has_high_or_very_high = any(m.strength in ("Very high", "High") for m in unique_matches)

    if total_score >= hot_min:
        if require_high_or_very_high and not has_high_or_very_high:
            tier: Tier = "Warm"
            tier_note = (
                "Score met Hot threshold, capped at Warm because only Conditional/Low "
                "signals were detected."
            )
        else:
            tier = "Hot"
            tier_note = (
                f"Score {total_score} meets the {hot_min} Hot threshold with a High or "
                "Very high signal."
            )
    elif total_score >= warm_min:
        tier = "Warm"
        tier_note = f"Score {total_score} in Warm range ({warm_min}-{hot_min})."
    else:
        tier = "Watch"
        tier_note = f"Score {total_score} below {warm_min}."

    # Rank unique matches by contribution strength for top_signals and outreach
    unique_matches.sort(
        key=lambda m: active_catalog.strength_weights.get(m.strength, 1.0) * m.confidence,
        reverse=True,
    )
    seen_sig_names: list[str] = []
    for m in unique_matches:
        if m.signal_name not in seen_sig_names:
            seen_sig_names.append(m.signal_name)

    modules: list[str] = []
    for m in unique_matches:
        for mod in m.stockly_alignment:
            if mod not in modules:
                modules.append(mod)

    dates = [m.published_at for m in unique_matches if m.published_at]
    date_last_seen = max(dates) if dates else datetime.now(UTC).strftime("%Y-%m-%d")
    persona, outreach = _generate_sales_handoff(unique_matches[0], active_catalog)

    emp_range = f"~{employee_estimate:,}" if employee_estimate is not None else "50-5,000"

    return ScoredCompany(
        company_id=company_id,
        company=company_name,
        domain=domain,
        location=location or "United States",
        naics_code=naics_code,
        industry_label="Manufacturing" + (f" (NAICS {naics_code})" if naics_code else ""),
        employee_range=emp_range,
        score=total_score,
        tier=tier,
        signal_count=len(unique_matches),
        distinct_signal_count=len(grouped_by_signal),
        top_signals=seen_sig_names[:3],
        matched_stockly_modules=modules,
        date_last_seen=date_last_seen[:10],
        likely_buyer_persona=persona,
        outreach_angle=outreach,
        score_breakdown=ScoreBreakdown(
            signal_points_sum=round(signal_points_sum, 3),
            source_diversity_multiplier=round(source_div_mult, 2),
            corroboration_bonus=round(corroboration_bonus, 2),
            breadth_count=len(grouped_by_signal),
            distinct_source_types=distinct_sources,
            has_high_or_very_high=has_high_or_very_high,
            tier_rule_note=tier_note,
            contributions=contributions,
        ),
        matches=unique_matches,
    )
