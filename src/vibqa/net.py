"""Sockets, where asyncio on Windows needs help."""

from __future__ import annotations

import asyncio
import errno
import socket
from contextlib import suppress
from typing import Any

_TRANSIENT_ACCEPT_WINERRORS = frozenset({64, 121, 995, 1236, 10053, 10054, 10057})
_TRANSIENT_ACCEPT_ERRNOS = frozenset({errno.ECONNABORTED, errno.ECONNRESET, errno.ENOTCONN, errno.ETIMEDOUT})


def no_delay(connection: Any) -> None:
    """Send the small writes of an accepted asyncio connection (transport or StreamWriter) at once.

    asyncio does this for every TCP connection, except the accepted ones on Windows: `_set_nodelay` looks at
    `socket.proto`, and the accept socket has none. Nagle's algorithm then holds a small write until the other
    side has confirmed the one before, up to 0.25 s behind a reverse proxy. On this PC itself nothing shows.
    """
    sock = connection.get_extra_info("socket")
    if sock is not None and sock.family in (socket.AF_INET, socket.AF_INET6):
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)


def _transient_accept_error(exc: BaseException) -> bool:
    return isinstance(exc, OSError) and (
        getattr(exc, "winerror", None) in _TRANSIENT_ACCEPT_WINERRORS
        or getattr(exc, "errno", None) in _TRANSIENT_ACCEPT_ERRNOS
    )


def keep_listening(loop: asyncio.AbstractEventLoop | None = None) -> None:
    """Keep Windows ProactorEventLoop listening across transient AcceptEx failures (e.g. WinError 64).

    CPython's `ProactorEventLoop._start_serving` closes the listening socket on any OSError raised by
    `IocpProactor.accept`, leaving the server process alive and deaf. Wrap `proactor.accept` to close any
    allocated accept socket, consume internal `accept_coro` task exceptions, and retry transient aborts.
    """
    loop = loop or asyncio.get_running_loop()
    proactor = getattr(loop, "_proactor", None)
    if proactor is None or not callable(getattr(proactor, "accept", None)):
        return
    if getattr(proactor, "_vibqa_keep_listening", False):
        return
    proactor._vibqa_keep_listening = True
    raw_accept = proactor.accept
    raw_get_accept_socket = getattr(proactor, "_get_accept_socket", None)
    active_sockets: list[list[socket.socket]] = []

    if callable(raw_get_accept_socket):
        def _tracked_get_accept_socket(family: int) -> socket.socket:
            conn = raw_get_accept_socket(family)
            if active_sockets:
                active_sockets[-1].append(conn)
            return conn

        proactor._get_accept_socket = _tracked_get_accept_socket

    def _absorb(task: asyncio.Task[Any]) -> None:
        if not task.cancelled():
            task.exception()

    def _close_all(socks: list[socket.socket]) -> None:
        for sock in socks:
            with suppress(OSError):
                sock.close()

    def _listener_open(listener: socket.socket) -> bool:
        try:
            return listener.fileno() != -1
        except OSError:
            return False

    def _accept(listener: socket.socket) -> asyncio.Future[tuple[socket.socket, Any]]:
        outer: asyncio.Future[tuple[socket.socket, Any]] = loop.create_future()

        def _call_raw(captured: list[socket.socket]) -> asyncio.Future[tuple[socket.socket, Any]]:
            had_create_task = "create_task" in loop.__dict__
            prev_create_task = loop.__dict__.get("create_task")
            base_create_task = loop.create_task

            def _tracked_create_task(coro: Any, *args: Any, **kwargs: Any) -> asyncio.Task[Any]:
                task = base_create_task(coro, *args, **kwargs)
                if getattr(getattr(coro, "cr_code", None), "co_name", "") == "accept_coro":
                    task.add_done_callback(_absorb)
                return task

            active_sockets.append(captured)
            loop.create_task = _tracked_create_task  # type: ignore[method-assign]
            try:
                return raw_accept(listener)
            finally:
                active_sockets.pop()
                if had_create_task:
                    loop.create_task = prev_create_task  # type: ignore[method-assign]
                else:
                    with suppress(KeyError):
                        del loop.__dict__["create_task"]

        def _step() -> None:
            if outer.done():
                return
            if loop.is_closed() or not _listener_open(listener):
                outer.cancel()
                return
            captured: list[socket.socket] = []
            try:
                inner = _call_raw(captured)
            except OSError as exc:
                _close_all(captured)
                if _listener_open(listener) and _transient_accept_error(exc):
                    loop.call_later(0.01, _step)
                    return
                if not outer.done():
                    outer.set_exception(exc)
                return

            def _cancel_inner(fut: asyncio.Future[Any]) -> None:
                if fut.cancelled() and not inner.done():
                    inner.cancel()

            outer.add_done_callback(_cancel_inner)

            def _done(fut: asyncio.Future[Any]) -> None:
                if fut.cancelled():
                    if not outer.done():
                        outer.cancel()
                    return
                exc = fut.exception()
                if exc is not None:
                    _close_all(captured)
                    if (
                        not outer.done()
                        and not loop.is_closed()
                        and _listener_open(listener)
                        and _transient_accept_error(exc)
                    ):
                        loop.call_soon(_step)
                        return
                    if not outer.done():
                        outer.set_exception(exc)
                    return
                conn, addr = fut.result()
                if outer.done():
                    with suppress(OSError):
                        conn.close()
                    return
                outer.set_result((conn, addr))

            inner.add_done_callback(_done)

        _step()
        return outer

    proactor.accept = _accept
