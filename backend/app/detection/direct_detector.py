"""Fast deterministic regex/keyword detector for direct buying-signal mentions."""

from __future__ import annotations

from app.detection.quote_verifier import extract_sentence_for_span, verify_quote_in_source
from app.detection.signal_catalog import (
    SignalCatalog,
    build_match_id,
    get_signal_catalog,
    has_negative_exclusion,
)
from app.models import RawDocument, SignalMatch


def detect_direct_signals(
    doc: RawDocument,
    canonical_company: str,
    domain: str,
    catalog: SignalCatalog | None = None,
) -> list[SignalMatch]:
    """Scan a document for explicit, direct mentions of Stockly buying signals."""
    active_catalog = catalog or get_signal_catalog()
    searchable = f"{doc.title}\n{doc.body_text}"
    matches: list[SignalMatch] = []

    for signal in active_catalog.signals:
        for pattern in signal.direct_patterns:
            found = pattern.search(searchable)
            if not found:
                continue
            quote = extract_sentence_for_span(searchable, found.start(), found.end())
            if has_negative_exclusion(signal, quote):
                continue
            verified_quote = verify_quote_in_source(quote, searchable)
            if not verified_quote:
                continue
            matches.append(
                SignalMatch(
                    match_id=build_match_id(doc.doc_id, signal.id, "direct", verified_quote),
                    company=doc.company_name,
                    canonical_company=canonical_company,
                    domain=domain,
                    signal_id=signal.id,
                    signal_name=signal.name,
                    strength=signal.strength,
                    match_type="direct",
                    evidence_quote=verified_quote,
                    source_type=doc.source_type,
                    source_name=doc.source_name,
                    source_url=doc.source_url,
                    published_at=doc.published_at,
                    confidence=0.92,
                    reason=f"Explicitly states {signal.name}.",
                    stockly_alignment=list(signal.stockly_modules),
                    doc_id=doc.doc_id,
                )
            )
            break

    return matches
