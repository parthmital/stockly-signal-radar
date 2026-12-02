"""End-to-end signal detection pipeline combining direct, indirect, and pattern detectors."""

from __future__ import annotations

import httpx

from app.detection.direct_detector import detect_direct_signals
from app.detection.indirect_detector import (
    LlmUsageStats,
    detect_cross_posting_patterns,
    detect_indirect_signals,
)
from app.detection.quote_verifier import verify_quote_in_source
from app.detection.signal_catalog import SignalCatalog, get_signal_catalog
from app.models import RawDocument, SignalMatch


async def detect_signals_for_document(
    doc: RawDocument,
    canonical_company: str,
    domain: str,
    usage: LlmUsageStats,
    catalog: SignalCatalog | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[SignalMatch]:
    """Run direct keyword pass then indirect classifier, enforcing strict quote verification."""
    active_catalog = catalog or get_signal_catalog()
    direct_matches = detect_direct_signals(doc, canonical_company, domain, active_catalog)
    found_signal_ids = {m.signal_id for m in direct_matches}

    indirect_matches = await detect_indirect_signals(
        doc=doc,
        canonical_company=canonical_company,
        domain=domain,
        exclude_signal_ids=found_signal_ids,
        usage=usage,
        catalog=active_catalog,
        client=client,
    )

    searchable = f"{doc.title}\n{doc.body_text}"
    verified_all: list[SignalMatch] = []
    for match in [*direct_matches, *indirect_matches]:
        # Hard invariant: No quote, no signal
        if verify_quote_in_source(match.evidence_quote, searchable):
            verified_all.append(match)
    return verified_all


def detect_company_pattern_signals(
    company_docs: list[RawDocument],
    canonical_company: str,
    domain: str,
    existing_matches: list[SignalMatch],
    catalog: SignalCatalog | None = None,
) -> list[SignalMatch]:
    """Run multi-document pattern detectors if not already matched directly."""
    existing_ids = {m.signal_id for m in existing_matches}
    if "difficulty_hiring_experienced_planners" in existing_ids:
        return []
    return detect_cross_posting_patterns(
        company_docs=company_docs,
        canonical_company=canonical_company,
        domain=domain,
        catalog=catalog,
    )
