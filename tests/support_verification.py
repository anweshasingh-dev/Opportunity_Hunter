"""Synthetic official-page responses for offline verification tests; never fetch real sites."""

from opportunity_hunter.domain.models.opportunity import SourceSnapshot
from opportunity_hunter.domain.models.email_import import EmailSource


def verified_email_source(source: EmailSource) -> SourceSnapshot:
    return SourceSnapshot(
        id="official-" + source.content_hash[:24],
        url=source.links[0], retrieved_at=source.received_at,
        text=source.evidence_text,
    )
