"""Sockets, where asyncio on Windows needs help."""

from __future__ import annotations

import socket
from typing import Any


def no_delay(connection: Any) -> None:
    """Send the small writes of an accepted asyncio connection (transport or StreamWriter) at once.

    asyncio does this for every TCP connection, except the accepted ones on Windows: `_set_nodelay` looks at
    `socket.proto`, and the accept socket has none. Nagle's algorithm then holds a small write until the other
    side has confirmed the one before, up to 0.25 s behind a reverse proxy. On this PC itself nothing shows.
    """
    sock = connection.get_extra_info("socket")
    if sock is not None and sock.family in (socket.AF_INET, socket.AF_INET6):
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
