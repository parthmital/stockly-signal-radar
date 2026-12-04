"""Signal catalog loader backed by config/signals.yaml."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from functools import lru_cache

from app.config import load_yaml_config
from app.models import SignalStrength


@dataclass(frozen=True)
class IndirectFrame:
    """Contextual anchor-plus-context pattern for indirect signal inference."""

    anchor_patterns: tuple[re.Pattern[str], ...]
    context_patterns: tuple[re.Pattern[str], ...]
    confidence: float
    reason: str


@dataclass(frozen=True)
class CrossPostingRule:
    """Multi-document pattern rule across all postings for one company."""

    min_planner_roles: int
    min_age_days: int
    planner_title_pattern: re.Pattern[str]


@dataclass(frozen=True)
class SignalDefinition:
    """Single Stockly buying signal loaded from config/signals.yaml."""

    id: str
    name: str
    strength: SignalStrength
    weight: float
    stockly_modules: tuple[str, ...]
    buyer_personas: tuple[str, ...]
    outreach_template: str
    direct_patterns: tuple[re.Pattern[str], ...]
    indirect_frames: tuple[IndirectFrame, ...]
    negative_exclusions: tuple[re.Pattern[str], ...]
    cross_posting_rule: CrossPostingRule | None = None


@dataclass(frozen=True)
class SignalCatalog:
    """Complete catalog of signals and strength weights."""

    version: str
    strength_weights: dict[str, float]
    signals: tuple[SignalDefinition, ...]
    by_id: dict[str, SignalDefinition] = field(default_factory=dict)


def _compile_all(patterns: list[str]) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(p) for p in patterns)


def has_negative_exclusion(signal: SignalDefinition, text: str) -> bool:
    """Return True if any configured negative exclusion pattern matches text."""
    return any(excl.search(text) for excl in signal.negative_exclusions)


def build_match_id(doc_id: str, signal_id: str, match_type: str, quote: str) -> str:
    """Generate a stable deterministic match ID using SHA-256."""
    digest = hashlib.sha256(f"{doc_id}|{signal_id}|{match_type}|{quote}".encode()).hexdigest()[:12]
    return f"m_{digest}"


@lru_cache(maxsize=1)
def get_signal_catalog() -> SignalCatalog:
    """Load and compile config/signals.yaml once per process."""
    raw = load_yaml_config("signals.yaml")
    weights: dict[str, float] = {
        str(k): float(v) for k, v in raw.get("strength_weights", {}).items()
    }
    definitions: list[SignalDefinition] = []
    for item in raw.get("signals", []):
        frames = tuple(
            IndirectFrame(
                anchor_patterns=_compile_all(f.get("anchor_any", [])),
                context_patterns=_compile_all(f.get("context_any", [])),
                confidence=float(f.get("confidence", 0.78)),
                reason=str(f.get("reason", "")),
            )
            for f in item.get("indirect_frames", [])
        )
        cp_raw = item.get("cross_posting_rule")
        cp_rule = (
            CrossPostingRule(
                min_planner_roles=int(cp_raw.get("min_planner_roles", 2)),
                min_age_days=int(cp_raw.get("min_age_days", 60)),
                planner_title_pattern=re.compile(
                    str(cp_raw.get("planner_title_regex", r"(?i)\bplanner\b"))
                ),
            )
            if isinstance(cp_raw, dict)
            else None
        )
        strength = item["strength"]
        definitions.append(
            SignalDefinition(
                id=str(item["id"]),
                name=str(item["name"]),
                strength=strength,
                weight=weights.get(strength, 1.0),
                stockly_modules=tuple(item.get("stockly_modules", [])),
                buyer_personas=tuple(item.get("buyer_personas", ["VP Supply Chain"])),
                outreach_template=str(item.get("outreach_template", "")),
                direct_patterns=_compile_all(item.get("direct_patterns", [])),
                indirect_frames=frames,
                negative_exclusions=_compile_all(item.get("negative_exclusions", [])),
                cross_posting_rule=cp_rule,
            )
        )
    by_id = {d.id: d for d in definitions}
    return SignalCatalog(
        version=str(raw.get("version", "1.0")),
        strength_weights=weights,
        signals=tuple(definitions),
        by_id=by_id,
    )
