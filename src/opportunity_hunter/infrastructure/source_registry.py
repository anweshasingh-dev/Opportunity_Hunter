"""Curated HTTPS hosts and path scopes; web-search results cannot expand them."""

from dataclasses import dataclass
from urllib.parse import parse_qsl, unquote, urlsplit, urlunsplit

from opportunity_hunter.domain.models.opportunity import OpportunityType as Kind


@dataclass(frozen=True)
class SourceSpec:
    id: str
    label: str
    category: Kind
    seed_url: str
    path_prefixes: tuple[str, ...]

    @property
    def host(self) -> str:
        return urlsplit(self.seed_url).hostname or ""


SOURCES = (
    SourceSpec("google-ml-crash-course", "Google Machine Learning Crash Course", Kind.LEARNING,
               "https://developers.google.com/machine-learning/crash-course", ("/machine-learning/",)),
    SourceSpec("google-intro-ml", "Google Introduction to Machine Learning", Kind.LEARNING,
               "https://developers.google.com/machine-learning/intro-to-ml", ("/machine-learning/",)),
    SourceSpec("microsoft-tensorflow", "Microsoft Learn TensorFlow fundamentals", Kind.LEARNING,
               "https://learn.microsoft.com/en-us/training/paths/tensorflow-fundamentals/",
               ("/en-us/training/paths/", "/en-us/training/modules/")),
    SourceSpec("cern-summer", "CERN Summer Studentship", Kind.INTERNSHIP,
               "https://careers.cern/programmes/summer-studentship/", ("/programmes/",)),
    SourceSpec("cern-short-term", "CERN Short-Term Internship", Kind.INTERNSHIP,
               "https://careers.cern/programmes/short-term-internship/", ("/programmes/",)),
    SourceSpec("cern-technical", "CERN Technical Studentship", Kind.INTERNSHIP,
               "https://careers.cern/programmes/technical-studentship/", ("/programmes/",)),
    SourceSpec("cern-graduates", "CERN Entry-Level University Graduates", Kind.JOB,
               "https://careers.cern/programmes/entry-level-university-graduates/", ("/programmes/",)),
    SourceSpec("cern-professionals", "CERN Experienced Professionals", Kind.JOB,
               "https://careers.cern/programmes/experienced-professionals-staff/", ("/programmes/",)),
    SourceSpec("icml-2027", "ICML 2027 Call for Papers", Kind.RESEARCH_CONFERENCE,
               "https://icml.cc/Conferences/2027/CallForPapers", ("/Conferences/2027/",)),
)
APPROVED_SOURCES = {item.id: (item.label, item.seed_url) for item in SOURCES}
MICROSOFT_MODULE_PREFIX = "/en-us/training/modules/"


def canonical_source_url(url: str) -> str:
    """Discard known tracking, but reject credentials, arbitrary queries and path escapes."""
    try:
        if len(url) > 2048:
            raise ValueError
        parts = urlsplit(url)
        if (
            parts.scheme != "https" or not parts.hostname or parts.username is not None
            or parts.password is not None or parts.port not in {None, 443}
            or "\\" in url or any(ord(char) < 32 for char in url)
        ):
            raise ValueError
        path = unquote(unquote(parts.path))
        if any(ord(char) < 32 for char in path) or "?" in path or "#" in path:
            raise ValueError
        if "%" in path or "\\" in path or any(part in {".", ".."} for part in path.split("/")):
            raise ValueError
        remaining = [
            (key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if not key.lower().startswith("utm_") and key.lower() not in {"gclid", "fbclid"}
        ]
        if remaining:
            raise ValueError
        host = parts.hostname.lower()
        if host == "learn.microsoft.com" and path.startswith(MICROSOFT_MODULE_PREFIX):
            module_path = path[len(MICROSOFT_MODULE_PREFIX):].strip("/")
            if module_path:
                module_slug = module_path.split("/", 1)[0]
                path = f"{MICROSOFT_MODULE_PREFIX}{module_slug}/"
        elif host == "learn.microsoft.com" and path.startswith("/en-us/training/paths/"):
            path = path.rstrip("/") + "/"
        else:
            # Directory slashes are presentation details, not opportunity identity.
            path = path.rstrip("/") or "/"
        return urlunsplit(("https", host, path or "/", "", ""))
    except ValueError:
        raise ValueError("source URL is outside the supported public-page format") from None


def source_allowed(url: str, categories: tuple[Kind, ...] | None = None) -> bool:
    try:
        canonical = canonical_source_url(url)
    except ValueError:
        return False
    parts = urlsplit(canonical)
    return any(
        parts.hostname == source.host
        and any(parts.path.startswith(prefix) for prefix in source.path_prefixes)
        and (categories is None or source.category in categories)
        for source in SOURCES
    )
