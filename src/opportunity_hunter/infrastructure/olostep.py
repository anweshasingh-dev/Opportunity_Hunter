"""Small synchronous search adapter with a fixed endpoint and sanitized errors."""

import json

import httpx
from pydantic import SecretStr

from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.domain.models.discovery import SearchHit, SearchQuery

SEARCH_ENDPOINT = "https://api.olostep.com/v1/searches"


class OlostepSearch:
    def __init__(self, api_key: SecretStr, *, transport: httpx.BaseTransport | None = None) -> None:
        self.api_key = api_key
        self.transport = transport

    def search(self, query: SearchQuery, *, limit: int, timeout_seconds: float) -> tuple[SearchHit, ...]:
        if not self.api_key.get_secret_value().strip():
            raise ExtractionError("Add OLOSTEP_API_KEY to .env to use web search.")
        if not 1 <= limit <= 6 or not query.domains:
            raise ExtractionError("Search limits or approved source domains are invalid.")
        try:
            with httpx.Client(
                timeout=min(20.0, max(0.1, timeout_seconds)), trust_env=False,
                follow_redirects=False, transport=self.transport,
            ) as client:
                with client.stream(
                    "POST", SEARCH_ENDPOINT,
                    headers={"Authorization": "Bearer " + self.api_key.get_secret_value()},
                    json={"query": query.text, "limit": limit, "include_domains": list(query.domains)},
                ) as response:
                    if response.status_code in {401, 403}:
                        raise ExtractionError("Olostep rejected access. Check the key and account permissions.")
                    if response.status_code == 429:
                        raise ExtractionError("Olostep is rate-limited or out of credits.")
                    if response.status_code != 200:
                        raise ExtractionError("Olostep search is unavailable. The run can use approved seed pages.")
                    data = bytearray()
                    for chunk in response.iter_bytes():
                        data.extend(chunk)
                        if len(data) > 1_000_000:
                            raise ExtractionError("Olostep returned an oversized response.")
            payload = json.loads(data)
            links = payload["result"]["links"]
            if not isinstance(links, list):
                raise ValueError
            hits = []
            for link in links[:limit]:
                if isinstance(link, dict) and isinstance(link.get("url"), str):
                    hits.append(SearchHit(
                        url=link["url"], title=str(link.get("title") or "")[:400],
                        description=str(link.get("description") or "")[:1200],
                    ))
            return tuple(hits)
        except ExtractionError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise ExtractionError("Olostep returned an unusable search response or connection error.") from None
