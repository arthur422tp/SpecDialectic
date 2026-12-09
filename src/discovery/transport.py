"""Bound upstream HTTP operations by the current discovery turn's deadline."""

from contextlib import contextmanager
from contextvars import ContextVar
from math import isfinite
from os import dup, getenv
from socket import SHUT_RDWR, socket
from threading import Event, Thread, Timer
from time import monotonic

_deadline = ContextVar("discovery_deadline", default=None)
# Set on the worker that is streaming a turn. JSON turns leave it unset.
turn_cancel = ContextVar("discovery_turn_cancel", default=None)

TURN_TIMEOUT_MESSAGE = "這一步逾時，請再試一次。"


class TurnCancellation:
    """Cooperative cancel flag shared by the ASGI request and the turn worker."""

    def __init__(self):
        self._event = Event()
        self.reason = None

    def set(self, reason):
        if self.reason is None:
            self.reason = reason
        self._event.set()

    def is_set(self):
        return self._event.is_set()

    def wait(self, timeout=None):
        return self._event.wait(timeout)


class TurnCancelled(Exception):
    """The client disconnected or the streaming turn deadline fired."""


@contextmanager
def turn_deadline():
    seconds = float(getenv("DISCOVERY_TURN_TIMEOUT_SECONDS", "60"))
    if not isfinite(seconds) or seconds <= 0:
        raise ValueError("DISCOVERY_TURN_TIMEOUT_SECONDS must be positive")
    token = _deadline.set(monotonic() + seconds)
    cancel = turn_cancel.get()
    timer = None
    if cancel is not None:
        timer = Timer(seconds, lambda: cancel.set("deadline"))
        timer.daemon = True
        timer.start()
    try:
        yield
    finally:
        if timer is not None:
            timer.cancel()
        _deadline.reset(token)


def _streaming_deadline(turn_end):
    cancel = turn_cancel.get()
    if cancel is None or turn_end is None or monotonic() < turn_end:
        return
    cancel.set("deadline")
    raise TurnCancelled()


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
    _streaming_deadline(turn_end)
    end = min(turn_end, monotonic() + timeout)
    remaining = end - monotonic()
    if remaining <= 0:
        _streaming_deadline(turn_end)
        raise TimeoutError("Discovery turn deadline exceeded")
    connection = connection_type(host, port, timeout=remaining)
    try:
        connection.connect()
        remaining = end - monotonic()
        if remaining <= 0:
            _streaming_deadline(turn_end)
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
            cancel = turn_cancel.get()
            stop = Event()

            def watch_cancel():
                while not stop.is_set():
                    if cancel.is_set():
                        interrupt()
                        return
                    if stop.wait(0.05):
                        return

            watcher = None
            if cancel is not None:
                watcher = Thread(target=watch_cancel, daemon=True)
                watcher.start()
            try:
                yield connection
            except TurnCancelled:
                raise
            except Exception as error:
                active = turn_cancel.get()
                if active is not None and active.is_set():
                    raise TurnCancelled() from error
                _streaming_deadline(turn_end)
                if monotonic() >= end:
                    raise TimeoutError("Upstream request deadline exceeded") from error
                raise
            finally:
                timer.cancel()
                stop.set()
                if watcher is not None:
                    watcher.join(timeout=1)
            active = turn_cancel.get()
            if active is not None and active.is_set():
                raise TurnCancelled()
            _streaming_deadline(turn_end)
            if monotonic() >= end:
                raise TimeoutError("Upstream request deadline exceeded")
    finally:
        connection.close()
