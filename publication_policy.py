"""Shared output guard: publication names and source references must not be narrated or published."""
import re
from urllib.parse import urlparse

PUBLISHER_NAMES = (
    "Associated Press", "The Associated Press", "AP News",
    "Agence France-Presse", "AFP News", "Reuters", "Reuters News",
    "Bloomberg News", "Bloomberg", "Dow Jones Newswires",
    "BBC News", "BBC", "CNN", "Fox News", "Fox Business",
    "NBC News", "CBS News", "ABC News", "MSNBC", "CNBC",
    "National Public Radio", "NPR", "PBS NewsHour", "PBS News",
    "Politico", "Axios", "The New York Times", "New York Times",
    "The Washington Post", "Washington Post", "The Wall Street Journal",
    "Wall Street Journal", "Financial Times", "The Guardian",
    "USA Today", "Newsweek", "The Hill", "Al Jazeera", "Sky News",
    "The Telegraph", "The Independent", "Daily Mail", "Daily Mirror",
    "Daily Express", "The Sun", "The Times of London", "The Economist",
    "Forbes", "Business Insider", "The Atlantic", "The New Yorker",
    "Time Magazine", "Newsmax", "One America News", "OANN",
    "The Epoch Times", "HuffPost", "The Huffington Post",
    "ProPublica", "Semafor", "Vox", "Slate", "Salon", "The Intercept",
    "The Daily Beast", "The Verge", "TechCrunch", "Wired",
    "Ars Technica", "Engadget", "Mashable", "The Information",
    "CNET", "PCMag", "Variety", "Deadline", "The Hollywood Reporter",
    "Rolling Stone", "Billboard", "People Magazine", "Vanity Fair",
    "National Review", "The New Republic", "Breitbart",
    "The Daily Caller", "The Federalist", "The Dispatch",
    "The Christian Science Monitor", "Christian Science Monitor",
    "The Boston Globe", "Boston Globe", "Los Angeles Times", "LA Times",
    "New York Post", "Chicago Tribune", "Miami Herald", "Toronto Star",
    "The Globe and Mail", "CBC News", "CTV News",
    "South China Morning Post", "Hindustan Times", "The Times of India",
    "Times of India", "The Hindu", "NDTV", "India Today",
    "The Japan Times", "NHK", "Deutsche Welle", "DW News", "France 24",
    "Euronews", "TASS", "RT", "Xinhua", "The Straits Times",
    "Channel News Asia", "CNA", "The Times of Israel", "Haaretz",
    "The Jerusalem Post", "Jerusalem Post", "The Kyiv Independent",
    "Kyiv Post", "The Moscow Times", "The Irish Times",
    "The Sunday Times", "The Daily Telegraph",
)

SOURCE_NAME_KEYS = {
    "source", "source_name", "publisher", "publisher_name", "publication",
    "publication_name", "outlet", "outlet_name", "feed_title", "feed_name",
    "site_name", "media_source", "news_source", "provider_name",
}
SOURCE_URL_KEYS = {
    "url", "link", "article_url", "source_url", "feed_url", "website",
    "website_url", "source_link", "canonical_url",
}

GENERIC_SOURCE_PATTERNS = (
    r"\baccording to (?:news reports|media reports|an article|the article|the publication|the outlet|a news outlet)\b",
    r"\bas reported by\b",
    r"\bthis was first reported by\b",
    r"\b(?:the|this) (?:article|publication|news outlet|newspaper|broadcaster) (?:said|reported|stated|explained)\b",
    r"\bmedia reports? (?:say|says|said|suggest|suggests|suggested)\b",
    r"\bthe news website\b",
    r"\bthe newspaper reported\b",
    r"\bthe broadcaster reported\b",
)
URL_PATTERN = re.compile(
    r"(?:https?://|www\.)|\b(?:[a-z0-9-]+\.)+(?:com|org|net|news|co|io|tv|uk|us|gov|edu|info|biz|app|ai)\b",
    flags=re.IGNORECASE,
)


def _add_source_name(terms, value):
    if isinstance(value, dict):
        for key in ("name", "title", "display_name", "label"):
            if value.get(key):
                _add_source_name(terms, value[key])
        return
    if not isinstance(value, str):
        return
    value = re.sub(r"\s+", " ", value).strip(" \t\r\n.,;|")
    if value and len(value) >= 4 and value.casefold() not in {
        "unknown", "not specified", "not provided", "none", "n/a"
    }:
        terms.append(value)


def _add_url_domain(terms, value):
    if isinstance(value, dict):
        for key in ("url", "href", "link"):
            if value.get(key):
                _add_url_domain(terms, value[key])
        return
    if not isinstance(value, str):
        return
    candidate = value.strip()
    if not candidate:
        return
    parsed = urlparse(candidate if "://" in candidate else "//" + candidate)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if not host or "." not in host:
        return
    terms.append(host)
    labels = host.split(".")
    if len(labels) >= 2:
        terms.append(".".join(labels[-2:]))
    first_label = labels[0]
    if len(first_label) >= 5:
        terms.append(first_label)


def publication_terms_from_story(story):
    """Collect publisher/feed names and domains from RSS story metadata."""
    terms = list(PUBLISHER_NAMES)

    def walk(value):
        if isinstance(value, dict):
            for key, child in value.items():
                normalized_key = str(key).casefold()
                if normalized_key in SOURCE_NAME_KEYS:
                    _add_source_name(terms, child)
                if normalized_key in SOURCE_URL_KEYS:
                    _add_url_domain(terms, child)
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    if isinstance(story, (dict, list)):
        walk(story)

    unique = []
    seen = set()
    for term in terms:
        term = re.sub(r"\s+", " ", str(term)).strip()
        normalized = term.casefold()
        if term and normalized not in seen:
            seen.add(normalized)
            unique.append(term)
    return unique


def find_publication_mentions(text, story=None):
    """Return publication names, RSS source names/domains, and source credits."""
    text = str(text or "")
    found = []
    for term in publication_terms_from_story(story or {}):
        if len(term) < 4:
            continue
        pattern = r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])"
        if re.search(pattern, text, flags=re.IGNORECASE):
            found.append(term)
    for pattern in GENERIC_SOURCE_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            found.append("generic publication/source attribution")
    if URL_PATTERN.search(text):
        found.append("website URL or domain")
    return sorted(set(found), key=str.casefold)
