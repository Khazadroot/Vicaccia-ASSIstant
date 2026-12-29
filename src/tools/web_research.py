from __future__ import annotations

import html
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any

_DEFAULT_USER_AGENT = (
    "VicacciaAssistant/1.0 (strumento di ricerca locale non commerciale per caccia al tesoro)"
)
_MAX_FETCH_BYTES = 1_000_000
_ALLOWED_WIKI_LANGS = frozenset({"it", "en", "fr", "es", "de", "la"})

# Area di priorita: Penisola Sorrentina, Vico Equense, Monti Lattari e comuni confinanti
# Ordine Nominatim viewbox: lon_min,lat_max,lon_max,lat_min
_SORRENTO_VIEWBOX = "14.30,40.74,14.60,40.56"

_OSM_LOCK = threading.Lock()
_LAST_OSM_CALL = 0.0
_OSM_CACHE: dict[str, str] = {}


def _user_agent() -> str:
    custom = os.getenv("VICACCIA_USER_AGENT", "").strip()
    return custom if custom else _DEFAULT_USER_AGENT


def _is_public_ip(ip_str: str) -> bool:
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return not (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def _assert_public_url(url: str) -> tuple[str, str, int, str]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("URL non consentito: solo http/https.")
    if parsed.username or parsed.password:
        raise ValueError("URL non consentito: credenziali utente vietate.")
    host = parsed.hostname
    if not host:
        raise ValueError("URL privo di hostname valido.")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f"Impossibile risolvere l'host `{host}`: {exc}") from exc
    if not infos:
        raise ValueError(f"Nessun indirizzo IP risolto per `{host}`.")
    public_ip: str | None = None
    for info in infos:
        addr = info[4][0]
        if not _is_public_ip(addr):
            raise ValueError(f"Accesso bloccato a indirizzo non pubblico ({addr}).")
        public_ip = public_ip or addr
    assert public_ip is not None
    return parsed.scheme, host, port, public_ip


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        absolute = urllib.parse.urljoin(req.full_url, newurl)
        _assert_public_url(absolute)
        return super().redirect_request(req, fp, code, msg, headers, absolute)


class _HTMLTextExtractor(HTMLParser):
    _SKIP_TAGS = frozenset({"script", "style", "noscript", "svg", "template"})
    _BLOCK_TAGS = frozenset({"p", "br", "div", "li", "h1", "h2", "h3", "h4", "tr", "section"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
        elif self._skip_depth == 0 and t in self._BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif self._skip_depth == 0 and t in self._BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0 and data.strip():
            self._chunks.append(data)

    def get_text(self) -> str:
        raw = html.unescape("".join(self._chunks))
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in raw.splitlines()]
        return "\n".join(ln for ln in lines if ln)


def _http_get_json(url: str, *, timeout: float = 12.0) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": _user_agent(),
            "Accept": "application/json",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _search_tavily(query: str, api_key: str, *, max_results: int = 6) -> str:
    payload = json.dumps(
        {
            "query": query,
            "search_depth": "basic",
            "max_results": max(1, min(int(max_results), 10)),
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.tavily.com/search",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
            "User-Agent": _user_agent(),
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15.0) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))

    results = data.get("results") or []
    if not results:
        return f"Nessun risultato Tavily per `{query}`."

    lines = [f"Risultati web (Tavily) per `{query}`:"]
    for idx, item in enumerate(results, start=1):
        title = str(item.get("title", "Senza titolo")).strip()
        url = str(item.get("url", "")).strip()
        snippet = re.sub(r"\s+", " ", str(item.get("content", "")).strip())[:360]
        lines.append(f"{idx}. **{title}**\n   URL: {url}\n   Estratto: {snippet}")
    return "\n".join(lines)


def _search_ddgs(query: str, *, max_results: int = 6, region: str = "it-it") -> str:
    try:
        from ddgs import DDGS
    except ImportError as exc:
        raise RuntimeError(
            "Pacchetto `ddgs` non installato. Esegui `pip install ddgs` oppure "
            "aggiungi una chiave gratuita `TAVILY_API_KEY`."
        ) from exc

    results = DDGS().text(
        query,
        region=region,
        safesearch="moderate",
        max_results=max(1, min(int(max_results), 10)),
        backend="auto",
    )
    if not results:
        return f"Nessun risultato web trovato per `{query}`."

    lines = [f"Risultati web (ddgs) per `{query}`:"]
    for idx, item in enumerate(results, start=1):
        title = str(item.get("title", "Senza titolo")).strip()
        href = str(item.get("href", "")).strip()
        body = re.sub(r"\s+", " ", str(item.get("body", "")).strip())[:360]
        lines.append(f"{idx}. **{title}**\n   URL: {href}\n   Estratto: {body}")
    return "\n".join(lines)


def web_search(
    query: str,
    *,
    tavily_api_key: str = "",
    max_results: int = 6,
    region: str = "it-it",
) -> str:
    clean_q = query.strip()
    if not clean_q:
        return "Query web vuota."

    tavily_note = ""
    if tavily_api_key.strip():
        try:
            return _search_tavily(clean_q, tavily_api_key, max_results=max_results)
        except Exception as exc:
            tavily_note = f"(Tavily non disponibile: {exc}; fallback su ddgs)\n"

    try:
        return tavily_note + _search_ddgs(clean_q, max_results=max_results, region=region)
    except Exception as exc:
        return (
            f"{tavily_note}Errore ricerca web per `{clean_q}`: {exc}. "
            "Prova a riformulare la query oppure usa `wiki_lookup` / `osm_lookup`."
        )


def wiki_lookup(query: str, *, lang: str = "it", max_results: int = 3) -> str:
    clean_q = query.strip()
    if not clean_q:
        return "Query Wikipedia vuota."
    code = lang.strip().lower()
    if code not in _ALLOWED_WIKI_LANGS:
        code = "it"
    limit = max(1, min(int(max_results), 5))
    endpoint = f"https://{code}.wikipedia.org/w/api.php"

    search_params = urllib.parse.urlencode(
        {
            "action": "query",
            "list": "search",
            "srsearch": clean_q,
            "srlimit": limit,
            "format": "json",
            "formatversion": 2,
        }
    )
    try:
        search_data = _http_get_json(f"{endpoint}?{search_params}")
    except Exception as exc:
        return f"Errore ricerca Wikipedia ({code}) per `{clean_q}`: {exc}"

    hits = (search_data.get("query") or {}).get("search") or []
    titles = [str(h.get("title", "")).strip() for h in hits if h.get("title")]
    if not titles:
        return f"Nessuna voce Wikipedia ({code}) trovata per `{clean_q}`."

    extract_params = urllib.parse.urlencode(
        {
            "action": "query",
            "prop": "extracts|info",
            "exintro": 1,
            "explaintext": 1,
            "inprop": "url",
            "redirects": 1,
            "titles": "|".join(titles),
            "format": "json",
            "formatversion": 2,
        }
    )
    try:
        ext_data = _http_get_json(f"{endpoint}?{extract_params}")
    except Exception as exc:
        return f"Errore lettura estratti Wikipedia ({code}): {exc}"

    pages = (ext_data.get("query") or {}).get("pages") or []
    blocks: list[str] = [f"Voci Wikipedia ({code}) per `{clean_q}`:"]
    for page in pages:
        if page.get("missing"):
            continue
        title = str(page.get("title", "")).strip()
        url = str(page.get("fullurl", "")).strip()
        extract = re.sub(r"\s+", " ", str(page.get("extract", "")).strip())[:950]
        if not extract:
            extract = "(voce priva di estratto introduttivo)"
        blocks.append(f"- **{title}**\n  URL: {url}\n  Intro: {extract}")
    return "\n".join(blocks)


def osm_lookup(query: str, *, max_results: int = 5) -> str:
    global _LAST_OSM_CALL
    clean_q = query.strip()
    if not clean_q:
        return "Query geografica vuota."

    cache_key = f"{clean_q.lower()}:{max_results}"
    with _OSM_LOCK:
        cached = _OSM_CACHE.get(cache_key)
        if cached is not None:
            return cached
        elapsed = time.monotonic() - _LAST_OSM_CALL
        if elapsed < 1.1:
            time.sleep(1.1 - elapsed)
        _LAST_OSM_CALL = time.monotonic()

    params = urllib.parse.urlencode(
        {
            "q": clean_q,
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": max(1, min(int(max_results), 8)),
            "countrycodes": "it",
            "viewbox": _SORRENTO_VIEWBOX,
            "bounded": 0,
            "accept-language": "it",
        }
    )
    url = f"https://nominatim.openstreetmap.org/search?{params}"
    try:
        items = _http_get_json(url, timeout=12.0)
    except Exception as exc:
        return f"Errore ricerca OpenStreetMap Nominatim per `{clean_q}`: {exc}"

    if not items:
        out = f"Nessun luogo OpenStreetMap trovato per `{clean_q}`."
    else:
        lines = [f"Luoghi OpenStreetMap per `{clean_q}` (priorità Penisola Sorrentina):"]
        for idx, item in enumerate(items, start=1):
            name = str(item.get("display_name", "")).strip()
            lat = str(item.get("lat", ""))
            lon = str(item.get("lon", ""))
            cls = f"{item.get('class', '')}/{item.get('type', '')}".strip("/")
            lines.append(f"{idx}. {name}\n   Tipo: `{cls}` | Coordinate: `{lat}, {lon}`")
        out = "\n".join(lines)

    with _OSM_LOCK:
        if len(_OSM_CACHE) > 200:
            _OSM_CACHE.clear()
        _OSM_CACHE[cache_key] = out
    return out


def fetch_page_text(url: str, *, max_chars: int = 2600) -> str:
    clean_url = url.strip()
    try:
        scheme, host, port, public_ip = _assert_public_url(clean_url)
    except ValueError as exc:
        return f"URL rifiutato: {exc}"

    try:
        current_url = clean_url
        for _redirect_count in range(4):
            scheme, host, port, public_ip = _assert_public_url(current_url)
            parsed = urllib.parse.urlparse(current_url)
            target = parsed.path or "/"
            if parsed.query:
                target += f"?{parsed.query}"

            host_header = host if port in (80, 443) else f"{host}:{port}"
            headers = {
                "User-Agent": _user_agent(),
                "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.1",
                "Accept-Language": "it-IT,it;q=0.9,en;q=0.6",
                "Host": host_header,
            }

            if scheme == "https":
                context = ssl.create_default_context()
                conn = http.client.HTTPSConnection(
                    public_ip,
                    port=port,
                    timeout=12.0,
                    context=context,
                    server_hostname=host,
                )
            else:
                conn = http.client.HTTPConnection(public_ip, port=port, timeout=12.0)

            conn.request("GET", target, headers=headers)
            resp = conn.getresponse()
            status = resp.status
            ctype = str(resp.getheader("Content-Type", "")).lower()

            if status in (301, 302, 303, 307, 308):
                location = resp.getheader("Location")
                conn.close()
                if not location:
                    return f"Impossibile leggere `{clean_url}`: redirect senza destinazione."
                current_url = urllib.parse.urljoin(current_url, location)
                continue

            if status >= 400:
                conn.close()
                return f"Impossibile leggere `{clean_url}`: HTTP {status}."
            if ctype and not any(tok in ctype for tok in ("text/", "html", "xml", "json")):
                conn.close()
                return f"Contenuto non testuale saltato (`{ctype}`)."
            raw = resp.read(_MAX_FETCH_BYTES)
            conn.close()
            charset_match = re.search(r"charset=([\w\-]+)", ctype)
            encoding = charset_match.group(1) if charset_match else "utf-8"
            decoded = raw.decode(encoding, errors="replace")
            break
        else:
            return f"Impossibile leggere `{clean_url}`: troppi redirect."
    except (http.client.HTTPException, ssl.SSLError, OSError) as exc:
        return f"Impossibile leggere `{clean_url}`: {exc}"

    parser = _HTMLTextExtractor()
    parser.feed(decoded)
    text = parser.get_text()
    if not text:
        return f"Nessun testo leggibile estratto da `{clean_url}`."
    limit = max(400, min(int(max_chars), 6000))
    suffix = "\n[...testo troncato...]" if len(text) > limit else ""
    return f"Contenuto estratto da {clean_url}:\n\n{text[:limit]}{suffix}"