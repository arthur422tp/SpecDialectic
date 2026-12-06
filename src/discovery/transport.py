"""Bound upstream HTTP operations by the current discovery turn's deadline."""

from contextlib import contextmanager
from contextvars import ContextVar
from math import isfinite
from os import dup, getenv
from socket import SHUT_RDWR, socket
from threading import Timer
from time import monotonic


_deadline = ContextVar("discovery_deadline", default=None)


@contextmanager
def turn_deadline():
    seconds = float(getenv("DISCOVERY_TURN_TIMEOUT_SECONDS", "60"))
    if not isfinite(seconds) or seconds <= 0:
        raise ValueError("DISCOVERY_TURN_TIMEOUT_SECONDS must be positive")
    token = _deadline.set(monotonic() + seconds)
    try:
        yield
    finally:
        _deadline.reset(token)


@contextmanager
def upstream_connection(connection_type, host, port, timeout):
    turn_end = _deadline.get()
    if turn_end is None:
        connection = connection_type(host, port, timeout=timeout)
        try:
            yield connection
        finally:
            connection.close()
        return
    end = min(turn_end, monotonic() + timeout)
    remaining = end - monotonic()
    if remaining <= 0:
        raise TimeoutError("Discovery turn deadline exceeded")
    connection = connection_type(host, port, timeout=remaining)
    try:
        connection.connect()
        remaining = end - monotonic()
        if remaining <= 0:
            raise TimeoutError("Upstream request deadline exceeded")
        connection.sock.settimeout(remaining)
        # HTTPConnection may transfer ownership to HTTPResponse after reading headers.
        sock = connection.sock
        with socket(sock.family, sock.type, sock.proto, fileno=dup(sock.fileno())) as watchdog:
            def interrupt():
                try:
                    watchdog.shutdown(SHUT_RDWR)
                except OSError:
                    pass

            timer = Timer(remaining, interrupt)
            timer.daemon = True
            timer.start()
            try:
                yield connection
            except Exception as error:
                if monotonic() >= end:
                    raise TimeoutError("Upstream request deadline exceeded") from error
                raise
            finally:
                timer.cancel()
            if monotonic() >= end:
                raise TimeoutError("Upstream request deadline exceeded")
    finally:
        connection.close()
