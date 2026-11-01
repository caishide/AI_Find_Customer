"""TregWebSearchTool — routed web search via treg (https://treg.to).

One token, 20+ providers, automatic cross-provider fallback — use as either:
- a regular SEARCH_CHANNELS entry (``treg``), or
- the empty-keyword fallback when every local web channel comes up dry.

Interface mirrors the other web-search tools so it plugs into
``_web_channel_search`` unchanged: search(query, num, gl, hl) ->
[{title, link, snippet, position}].
"""

from __future__ import annotations

import logging
from typing import Optional

from config.settings import Settings, get_settings

logger = logging.getLogger(__name__)


def _make_http_client() -> "httpx.AsyncClient":  # noqa: F821
    """AsyncClient honouring env proxies; degrade gracefully when only a SOCKS
    proxy is configured and socksio is not installed."""
    import httpx

    try:
        return httpx.AsyncClient(trust_env=True, timeout=30.0)
    except RuntimeError as exc:
        if "socksio" in str(exc).lower():
            return httpx.AsyncClient(trust_env=False, timeout=30.0)
        raise


async def _treg_post(
    base_url: str,
    api_key: str,
    endpoint: str,
    body: dict,
    max_cost: float,
) -> Optional[tuple[dict, float]]:
    """POST to a treg routed endpoint. Returns (json, cost_usd) or None."""
    import httpx

    url = f"{base_url.rstrip('/')}/call/{endpoint}"
    headers = {
        "X-Treg-Token": api_key,
        "X-Treg-Route-Max-Cost": f"{max_cost}",
    }
    try:
        async with _make_http_client() as client:
            resp = await client.post(url, headers=headers, json=body)
        if resp.status_code != 200:
            logger.warning(
                "[TregTool] %s HTTP %d: %.200s", endpoint, resp.status_code, resp.text
            )
            return None
        cost_usd = 0.0
        micro = resp.headers.get("X-Treg-Cost-Micro")
        if micro:
            try:
                cost_usd = int(micro) / 1_000_000
            except ValueError:
                pass
        return resp.json(), cost_usd
    except Exception as exc:
        logger.warning("[TregTool] %s failed: %s", endpoint, exc)
        return None


def _parse_web_results(payload: dict) -> list[dict]:
    """Normalize treg.web.search output rows to the pipeline result shape."""
    output = payload.get("output") or {}
    rows = output.get("results") or []
    results = []
    for i, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            continue
        link = str(row.get("url") or row.get("link") or "").strip()
        results.append({
            "title": str(row.get("title") or "").strip(),
            "link": link,
            "snippet": str(row.get("snippet") or row.get("description") or row.get("content") or "").strip(),
            "position": i,
        })
    return results


class TregWebSearchTool:
    """Routed web search — treg picks the provider, falls back on its own."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        if not (isinstance(self._settings.treg_api_key, str) and self._settings.treg_api_key):
            raise ValueError("TregWebSearchTool requires TREG_API_KEY.")
        self._backend = "treg"

    @property
    def backend(self) -> str:
        return self._backend

    async def search(
        self,
        query: str,
        *,
        num: int = 10,
        gl: str = "",
        hl: str = "",
    ) -> list[dict]:
        """Execute a routed web search.

        Args:
            query: Search query string.
            num: Maximum results (treg default 10).
            gl: Country code — appended to the query as a hint (the routed
                endpoint takes no geo params; providers differ on support).
            hl: Language code — appended to the query as a hint.

        Returns:
            List of dicts with keys: title, link, snippet, position.
        """
        q = query
        suffix = " ".join(x for x in (gl, hl) if x)
        if suffix:
            q = f"{query} {suffix}"

        treg = await _treg_post(
            self._settings.treg_base_url,
            self._settings.treg_api_key,
            "treg.web.search",
            {"q": q, "limit": max(1, min(int(num or 10), 20))},
            getattr(self._settings, "treg_web_search_max_cost", 0.01),
        )
        if treg is None:
            raise RuntimeError("treg web search unavailable")
        payload, cost_usd = treg
        results = _parse_web_results(payload)
        logger.info(
            "[TregWeb] query=%r -> %d results ($%.5f, served by %s)",
            query, len(results), cost_usd,
            (payload.get("_treg") or {}).get("served_by", "?"),
        )
        return results

    async def close(self) -> None:
        return None
