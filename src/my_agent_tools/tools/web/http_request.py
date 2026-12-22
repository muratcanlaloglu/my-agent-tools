"""Controlled HTTP request tool for interacting with REST and JSON APIs."""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any, Literal
from urllib.parse import urlparse

import httpx

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.web.models import HttpRequestInput, HttpRequestOutput

HTTP_REQUEST_DESCRIPTION = (
    "Send an HTTP request (GET, POST, PUT, PATCH, DELETE, HEAD) to an HTTP/HTTPS API endpoint "
    "and return the status code, headers, and decoded response body."
)

DEFAULT_TIMEOUT = 15.0
DEFAULT_MAX_BYTES = 5_000_000


def http_request(
    url: str,
    *,
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"] = "GET",
    headers: dict[str, str] | None = None,
    params: dict[str, str | int | float | bool] | None = None,
    json_body: dict[str, Any] | list[Any] | None = None,
    body: str | None = None,
    max_chars: int = 15_000,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    allowed_methods: Iterable[str] | None = None,
    allowed_domains: Iterable[str] | None = None,
    default_headers: dict[str, str] | None = None,
    client: httpx.Client | None = None,
) -> HttpRequestOutput:
    """Send an HTTP request and return a structured response."""
    validated = HttpRequestInput(
        url=url,
        method=method,
        headers=headers,
        params=params,
        json_body=json_body,
        body=body,
        max_chars=max_chars,
    )
    return _execute_http_request(
        validated,
        timeout=timeout,
        max_bytes=max_bytes,
        allowed_methods={m.upper() for m in allowed_methods} if allowed_methods else None,
        allowed_domains={d.lower().strip() for d in allowed_domains} if allowed_domains else None,
        default_headers=default_headers,
        client=client,
    )


def _execute_http_request(
    params: HttpRequestInput,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    allowed_methods: set[str] | None = None,
    allowed_domains: set[str] | None = None,
    default_headers: dict[str, str] | None = None,
    client: httpx.Client | None = None,
) -> HttpRequestOutput:
    if allowed_methods is not None and params.method not in allowed_methods:
        raise ToolExecutionError(
            f"HTTP method '{params.method}' is not allowed. "
            f"Allowed: {', '.join(sorted(allowed_methods))}.",
            tool_name="http_request",
        )

    hostname = (urlparse(params.url).hostname or "").lower()
    if allowed_domains is not None and not _is_domain_allowed(hostname, allowed_domains):
        raise ToolExecutionError(
            f"Domain '{hostname}' is not in the allowed domains list.",
            tool_name="http_request",
        )

    merged_headers: dict[str, str] = {"User-Agent": "my-agent-tools/0.1"}
    if default_headers:
        merged_headers.update(default_headers)
    if params.headers:
        merged_headers.update(params.headers)

    request_kwargs: dict[str, Any] = {
        "headers": merged_headers,
        "params": params.params,
    }
    if params.json_body is not None:
        request_kwargs["json"] = params.json_body
    elif params.body is not None:
        request_kwargs["content"] = params.body.encode("utf-8")

    owns_client = client is None
    http_client = client or httpx.Client(follow_redirects=True, timeout=timeout)
    try:
        with http_client.stream(params.method, params.url, **request_kwargs) as response:
            chunks: list[bytes] = []
            total = 0
            bytes_truncated = False
            for chunk in response.iter_bytes():
                if not chunk:
                    continue
                remaining = max_bytes - total
                if remaining <= 0:
                    bytes_truncated = True
                    break
                if len(chunk) > remaining:
                    chunks.append(chunk[:remaining])
                    bytes_truncated = True
                    break
                chunks.append(chunk)
                total += len(chunk)

            raw_bytes = b"".join(chunks)
            final_url = str(response.url)
            status_code = response.status_code
            encoding = response.encoding
            raw_ct = response.headers.get("content-type", "")
            content_type = raw_ct.split(";", 1)[0].strip().lower()
            resp_headers = dict(response.headers.items())
    except httpx.HTTPError as exc:
        raise ToolExecutionError(
            f"HTTP request failed for {params.method} {params.url}: {exc}",
            tool_name="http_request",
        ) from exc
    finally:
        if owns_client:
            http_client.close()

    decoded = raw_bytes.decode(encoding or "utf-8", errors="replace")
    if content_type == "application/json" or content_type.endswith("+json"):
        decoded = _pretty_json(decoded)

    truncated = bytes_truncated
    if len(decoded) > params.max_chars:
        decoded = decoded[: params.max_chars]
        truncated = True

    return HttpRequestOutput(
        url=final_url,
        method=params.method,
        status_code=status_code,
        ok=200 <= status_code < 400,
        content_type=content_type,
        headers=resp_headers,
        body=decoded,
        truncated=truncated,
    )


def _is_domain_allowed(hostname: str, allowed_domains: set[str]) -> bool:
    for allowed in allowed_domains:
        if hostname == allowed or hostname.endswith(f".{allowed}"):
            return True
    return False


def _pretty_json(text: str) -> str:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return text
    return json.dumps(parsed, indent=2, ensure_ascii=False)


def create_http_request_tool(
    *,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    allowed_methods: Iterable[str] | None = None,
    allowed_domains: Iterable[str] | None = None,
    default_headers: dict[str, str] | None = None,
    client: httpx.Client | None = None,
) -> Tool[HttpRequestInput, HttpRequestOutput]:
    """Create a configured `http_request` Tool instance with optional domain/method guardrails."""
    methods_set = {m.upper() for m in allowed_methods} if allowed_methods else None
    domains_set = {d.lower().strip() for d in allowed_domains} if allowed_domains else None

    def _handler(params: HttpRequestInput) -> HttpRequestOutput:
        return _execute_http_request(
            params,
            timeout=timeout,
            max_bytes=max_bytes,
            allowed_methods=methods_set,
            allowed_domains=domains_set,
            default_headers=default_headers,
            client=client,
        )

    return Tool(
        name="http_request",
        description=HTTP_REQUEST_DESCRIPTION,
        input_model=HttpRequestInput,
        output_model=HttpRequestOutput,
        handler=_handler,
        tags=("web", "http"),
    )


http_request_tool = create_http_request_tool()
