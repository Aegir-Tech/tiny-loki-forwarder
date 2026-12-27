from __future__ import annotations

import json
import urllib.request
import ssl
from urllib.parse import urlsplit

from tiny_loki_forwarder.config import TLSConfig

from tiny_loki_forwarder.tailer import Event


def build_loki_payload(events: list[Event]) -> bytes:
    streams: dict[tuple[tuple[str, str], ...], dict[str, object]] = {}
    for event in events:
        key = tuple(sorted(event.labels.items()))
        if key not in streams:
            streams[key] = {"stream": dict(key), "values": []}
        values = streams[key]["values"]
        assert isinstance(values, list)
        values.append([event.timestamp_ns, event.line])

    return json.dumps({"streams": list(streams.values())}).encode("utf-8")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def push_events(
    push_url: str, events: list[Event], *, timeout_seconds: int = 10,
    tls: TLSConfig | None = None,
) -> None:
    if not events:
        return

    request = urllib.request.Request(
        push_url,
        data=build_loki_payload(events),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    if tls is not None:
        if urlsplit(push_url).scheme != "https":
            raise ValueError("tls requires an https push URL")
        context = ssl.create_default_context(cafile=tls.ca_file)
        if tls.crt_file:
            context.load_cert_chain(tls.crt_file, tls.key_file, password="")
        # A collector must never leak logs or its authenticated identity by
        # following an upstream redirect, including an HTTPS-to-HTTP downgrade.
        opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=context), _NoRedirect(),
        )
        response_context = opener.open(request, timeout=timeout_seconds)
    else:
        response_context = urllib.request.urlopen(request, timeout=timeout_seconds)
    with response_context as response:
        if response.status >= 300:
            raise RuntimeError(f"loki push failed with HTTP {response.status}")
