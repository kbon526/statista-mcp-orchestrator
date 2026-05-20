"""HTTP client for Statista MCP API using JSON-RPC 2.0 over httpx."""

from __future__ import annotations

import json
import logging
from itertools import count
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_request_id = count(1)


class StatistaClientError(Exception):
    """Error from the Statista API."""

    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code


class StatistaClient:
    """JSON-RPC 2.0 client for the Statista MCP endpoint."""

    def __init__(self, base_url: str, api_key: str, timeout: float = 30.0):
        self.base_url = base_url
        self.api_key = api_key
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None
        self._session_id: str | None = None

    async def start(self) -> None:
        self._client = httpx.AsyncClient(
            headers={
                "x-api-key": self.api_key,
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
            timeout=httpx.Timeout(self.timeout, read=300.0),
        )
        await self._initialize()

    async def stop(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def _initialize(self) -> None:
        """Perform MCP initialize + notifications/initialized handshake."""
        resp = await self._raw_request("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "statista-consumer-mcp", "version": "0.1.0"},
        })
        if "mcp-session-id" in (resp.headers if hasattr(resp, "headers") else {}):
            self._session_id = resp.headers["mcp-session-id"]
        logger.info("MCP initialize handshake completed")

        # Send initialized notification (no id field = notification)
        await self._raw_notification("notifications/initialized", {})

    async def _raw_request(self, method: str, params: dict[str, Any]) -> httpx.Response:
        assert self._client is not None
        body = {
            "jsonrpc": "2.0",
            "id": next(_request_id),
            "method": method,
            "params": params,
        }
        headers = {}
        if self._session_id:
            headers["mcp-session-id"] = self._session_id
        resp = await self._client.post(self.base_url, json=body, headers=headers)

        # Capture session ID from response
        if "mcp-session-id" in resp.headers:
            self._session_id = resp.headers["mcp-session-id"]

        resp.raise_for_status()
        return resp

    async def _raw_notification(self, method: str, params: dict[str, Any]) -> None:
        assert self._client is not None
        body = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
        }
        headers = {}
        if self._session_id:
            headers["mcp-session-id"] = self._session_id
        resp = await self._client.post(self.base_url, json=body, headers=headers)
        # Capture session ID
        if "mcp-session-id" in resp.headers:
            self._session_id = resp.headers["mcp-session-id"]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        """Call a Statista MCP tool and return parsed result."""
        resp = await self._raw_request("tools/call", {
            "name": name,
            "arguments": arguments,
        })

        data = resp.json()

        # Handle SSE-style response (text/event-stream)
        if resp.headers.get("content-type", "").startswith("text/event-stream"):
            data = self._parse_sse(resp.text)

        if "error" in data:
            err = data["error"]
            raise StatistaClientError(err.get("message", str(err)), err.get("code"))

        result = data.get("result", {})
        content = result.get("content", [])
        if content and content[0].get("type") == "text":
            text = content[0]["text"]
            try:
                return json.loads(text)
            except (json.JSONDecodeError, TypeError):
                return text
        return result

    def _parse_sse(self, text: str) -> dict:
        """Parse Server-Sent Events response to extract JSON-RPC result."""
        for line in text.split("\n"):
            if line.startswith("data: "):
                try:
                    return json.loads(line[6:])
                except json.JSONDecodeError:
                    continue
        return {}

    # ── Convenience methods ──

    async def search_consumer_insights(self, query: str) -> Any:
        return await self.call_tool("search-consumer-insights", {"query": query})

    async def fetch_consumer_insights(
        self,
        rows: str,
        columns: str | None = None,
        filters: list[str] | None = None,
        country: str | None = None,
        year: int | None = None,
    ) -> Any:
        args: dict[str, Any] = {"rows": rows}
        if columns:
            args["columns"] = columns
        if filters:
            args["filters"] = filters
        if country:
            args["country"] = country
        if year:
            args["year"] = year
        return await self.call_tool("fetch-consumer-insights", args)

    async def search_statistics(self, query: str) -> Any:
        return await self.call_tool("search-statistics", {"query": query})

    async def get_chart_data(self, chart_id: int) -> Any:
        return await self.call_tool("get-chart-data-by-id", {"id": chart_id})
