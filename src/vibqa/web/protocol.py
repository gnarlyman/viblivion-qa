"""The WebUI's HTTP protocol: small answers and live video go out at once."""

from __future__ import annotations

from asyncio import Transport

from uvicorn.protocols.http.auto import AutoHTTPProtocol

from vibqa.net import no_delay


class PromptHTTPProtocol(AutoHTTPProtocol):  # type: ignore[misc, valid-type]
    def connection_made(self, transport: Transport) -> None:  # type: ignore[override]
        no_delay(transport)
        super().connection_made(transport)
