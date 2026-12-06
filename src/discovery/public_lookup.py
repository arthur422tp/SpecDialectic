"""Search adapters that expose the same public-source contract to the graph."""

import http.client
import json
import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import partial
from urllib.parse import urlencode, urlsplit

from .transport import upstream_connection

MAX_SOURCES = 3
SEARCH_PROMPT = (
    "Look up this public technical topic. Prefer official provider documentation. "
    "Give a short answer with citations and distinguish published limits from account access. "
    "Use a single focused search if possible. Topic: "
)


@dataclass(frozen=True)
class PublicSource:
    title: str
    url: str
    excerpt: str


def request_json(endpoint: str, headers: dict, payload: dict | None = None) -> dict:
    url = urlsplit(endpoint)
    path = url.path or "/"
    if url.query:
        path += "?" + url.query
    with upstream_connection(http.client.HTTPSConnection, url.hostname, url.port, 10) as connection:
        connection.request(
            "POST" if payload is not None else "GET", path,
            body=json.dumps(payload) if payload is not None else None,
            headers={"Accept": "application/json", "Content-Type": "application/json", **headers},
        )
        with connection.getresponse() as response:
            if response.status != 200:
                raise OSError(f"Public search returned HTTP {response.status}")
            data = json.loads(response.read(256_000))
    if not isinstance(data, dict) or data.get("error"):
        raise ValueError("Invalid public search response")
    return data


def normalize_sources(rows: Iterable[tuple[str, str, str]]) -> tuple[PublicSource, ...]:
    sources = {}
    for title, link, excerpt in rows:
        try:
            url = urlsplit(link)
        except ValueError:
            continue
        if url.scheme != "https" or not url.hostname or url.username is not None or len(link) > 2000:
            continue
        sources.setdefault(link, PublicSource((title or url.hostname)[:200], link, excerpt[:600]))
        if len(sources) == MAX_SOURCES:
            break
    return tuple(sources.values())


def citations(text: str, annotations: list[dict]) -> Iterable[tuple[str, str, str]]:
    for entry in annotations:
        if entry.get("type") != "url_citation":
            continue
        annotation = entry.get("url_citation", entry)
        start, end = annotation.get("start_index"), annotation.get("end_index")
        excerpt = text[start:end] if (
            isinstance(start, int) and isinstance(end, int) and 0 <= start < end <= len(text)
        ) else ""
        yield annotation.get("title", ""), annotation.get("url", ""), excerpt


def search_brave(endpoint: str, key: str, query: str) -> tuple[PublicSource, ...]:
    encoded = urlencode({"q": query, "count": MAX_SOURCES, "result_filter": "web"})
    data = request_json(f"{endpoint}?{encoded}", {"X-Subscription-Token": key})
    return normalize_sources(
        (item.get("title", ""), item.get("url", ""), item.get("description", ""))
        for item in data.get("web", {}).get("results", [])
    )


def search_responses(endpoint: str, key: str, model: str, query: str) -> tuple[PublicSource, ...]:
    data = request_json(endpoint, {"Authorization": f"Bearer {key}"}, {
        "model": model, "input": SEARCH_PROMPT + query,
        "tools": [{"type": "web_search"}], "tool_choice": "required",
        "store": False, "max_tool_calls": 1, "max_output_tokens": 1000,
    })
    return normalize_sources(
        source
        for item in data.get("output", []) if item.get("type") == "message"
        for block in item.get("content", []) if block.get("type") == "output_text"
        for source in citations(block.get("text", ""), block.get("annotations", []))
    )


def search_chat_completions(
    endpoint: str, key: str, model: str, query: str,
) -> tuple[PublicSource, ...]:
    data = request_json(endpoint, {"Authorization": f"Bearer {key}"}, {
        "model": model, "messages": [{"role": "user", "content": SEARCH_PROMPT + query}],
        "web_search_options": {},
    })
    return normalize_sources(
        source
        for choice in data.get("choices", [])
        for message in [choice["message"]]
        for source in citations(message.get("content") or "", message.get("annotations", []))
    )


def search_gemini(
    endpoint: str, key: str, model: str, query: str, *, revision: str | None = None,
) -> tuple[PublicSource, ...]:
    headers = {"x-goog-api-key": key}
    if revision:
        headers["Api-Revision"] = revision
    data = request_json(endpoint, headers, {
        "model": model, "input": SEARCH_PROMPT + query,
        "tools": [{"type": "google_search"}], "store": False,
    })
    return normalize_sources(
        source
        for step in data.get("steps", []) if step.get("type") == "model_output"
        for block in step.get("content", []) if block.get("type") == "text"
        for source in citations(block.get("text", ""), block.get("annotations", []))
    )


SEARCH_MODES = {
    "openai-responses": (search_responses, "https://api.openai.com/v1/responses"),
    "chat-completions": (search_chat_completions, "https://api.openai.com/v1/chat/completions"),
    "gemini": (search_gemini, "https://generativelanguage.googleapis.com/v1beta/interactions"),
    "brave": (search_brave, "https://api.search.brave.com/res/v1/web/search"),
}


def configured_lookup(env: Mapping[str, str]) -> Callable[[], tuple[PublicSource, ...]]:
    mode = env.get("DISCOVERY_SEARCH_MODE") or ("brave" if env.get("BRAVE_SEARCH_API_KEY") else "openai-responses")
    if mode not in SEARCH_MODES:
        raise ValueError(f"DISCOVERY_SEARCH_MODE must be one of {', '.join(SEARCH_MODES)}")
    search, default_endpoint = SEARCH_MODES[mode]
    endpoint = env.get("DISCOVERY_SEARCH_ENDPOINT") or default_endpoint
    url = urlsplit(endpoint)
    if url.scheme != "https" or not url.hostname or url.username is not None or url.query or url.fragment:
        raise ValueError("DISCOVERY_SEARCH_ENDPOINT must be an HTTPS API URL without credentials, query, or fragment")
    key = env.get("DISCOVERY_SEARCH_API_KEY")
    if endpoint == default_endpoint:
        fallback_key = {"brave": "BRAVE_SEARCH_API_KEY", "gemini": "GEMINI_API_KEY"}.get(mode, "OPENAI_API_KEY")
        key = key or env.get(fallback_key)
        discovery_endpoint = urlsplit(env.get("DISCOVERY_MODEL_ENDPOINT", ""))
        if url.hostname == "api.openai.com" and (
            discovery_endpoint.scheme, discovery_endpoint.netloc
        ) == ("https", "api.openai.com"):
            key = key or env.get("DISCOVERY_MODEL_API_KEY")
    if not key:
        raise ValueError(f"Configure a search API key for {mode}")
    topic = env.get("DISCOVERY_SEARCH_QUERY", "").strip()
    if not topic or len(topic) > 500:
        raise ValueError("Set DISCOVERY_SEARCH_QUERY to a public topic of up to 500 characters")
    if mode == "brave":
        lookup = partial(search, endpoint, key, topic)
        lookup.topic = topic
        return lookup
    model = env.get("DISCOVERY_SEARCH_MODEL", "").strip()
    if not model and mode == "openai-responses" and endpoint == default_endpoint:
        discovery = urlsplit(env.get("DISCOVERY_MODEL_ENDPOINT", ""))
        if (discovery.scheme, discovery.netloc) == ("https", "api.openai.com"):
            model = env.get("DISCOVERY_MODEL_NAME", "").strip()
    if not model:
        raise ValueError(f"Set DISCOVERY_SEARCH_MODEL to a search-capable deployment for {mode}")
    options = {"revision": env.get("DISCOVERY_GEMINI_API_REVISION")} if mode == "gemini" else {}
    lookup = partial(search, endpoint, key, model, topic, **options)
    lookup.topic = topic
    return lookup


def startup_lookup(env: Mapping[str, str], strategy: str, *, requested: bool = False):
    search_configured = requested or any(
        value and (key.startswith("DISCOVERY_SEARCH_") or key in ("BRAVE_SEARCH_API_KEY", "GEMINI_API_KEY"))
        for key, value in env.items()
    )
    if strategy != "br":
        if search_configured:
            logging.warning("Public lookup disabled. Set DISCOVERY_WEB_STRATEGY=br to enable it.")
        return None
    try:
        return configured_lookup(env)
    except ValueError as error:
        logging.warning("Public lookup disabled. %s", error)
        return None
