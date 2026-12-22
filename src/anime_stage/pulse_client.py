"""Client for Pulse, the local event bus (https://github.com/cubewin07/pulse).

    import pulse_client

    pulse = pulse_client.Client(client="my-app/1.0")
    pulse.publish("dev/test/fail", {"repo": "me/project"})

    for event in pulse.subscribe("dev/#", "state/#"):
        print(event.topic, event.data)

One file, standard library only, Python 3.9 or later. The protocol is
described in docs/spec.md of the Pulse repository.
"""

from __future__ import annotations

import collections
import json
import os
import socket as _socket
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Deque, Dict, Iterator, List, Optional, Tuple

__all__ = ["Client", "Event", "PulseError", "Subscription", "Unavailable", "socket_path"]

PROTOCOL = 1
MAX_DATA = 8 * 1024
_MAX_LINE = 1024 * 1024  # the daemon stays below 32 KiB; this only bounds memory

_PUBLISH_TIMEOUT = 0.05
_REQUEST_TIMEOUT = 2.0
_BACKOFF = (0.5, 10.0)  # first and longest pause between connection attempts


class PulseError(Exception):
    """The daemon rejected a request, for example because of an invalid topic."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


class Unavailable(ConnectionError):
    """The daemon is not running or did not answer."""


@dataclass(frozen=True)
class Event:
    """What a subscription yields. ``kind`` is one of:

    - ``"event"``: something was published. If ``replay`` is set, this is the
      current value from before the subscription: update displays, but do not
      react as if it had just happened.
    - ``"reset"``: events were lost or the daemon went away. Forget all state
      collected so far; the current values follow as soon as they are known.
    - ``"ready"``: all current values have been delivered.

    Only ``"event"`` has a topic, so code that compares topics can ignore the
    other two.
    """

    topic: str = ""
    data: Dict[str, Any] = field(default_factory=dict)
    id: str = ""
    ts: str = ""
    src: str = ""
    sens: str = "normal"
    retain: bool = False
    ttl: int = 0
    replay: Optional[str] = None
    kind: str = "event"

    @property
    def cleared(self) -> bool:
        """Whether this event removes the topic's current value."""
        return self.kind == "event" and self.retain and self._no_data

    # An empty object is a value, so data == {} alone does not mean "cleared".
    _no_data: bool = field(default=False, repr=False)


def _parse_event(frame: Dict[str, Any]) -> Event:
    e = frame.get("event") or {}
    data = e.get("data")
    return Event(
        topic=e.get("topic", ""),
        data=data if isinstance(data, dict) else {},
        id=e.get("id", ""),
        ts=e.get("ts", ""),
        src=e.get("src", ""),
        sens=e.get("sens", "normal"),
        retain=bool(e.get("retain", False)),
        ttl=e.get("ttl", 0),
        replay=frame.get("replay"),
        _no_data=data is None,
    )


def socket_path() -> str:
    """Return the daemon's socket path, by the same rules as the pulse command."""
    env = os.environ.get
    if env("PULSED_SOCKET"):
        return os.path.abspath(env("PULSED_SOCKET", ""))
    if env("PULSED_STATE_DIR"):
        return os.path.join(os.path.abspath(env("PULSED_STATE_DIR", "")), "pulsed.sock")
    if sys.platform != "darwin":
        runtime = env("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
        if env("XDG_RUNTIME_DIR") or os.path.isdir(runtime):
            return os.path.join(runtime, "pulsed", "pulsed.sock")
    return os.path.expanduser("~/.local/state/pulsed/pulsed.sock")


class Client:
    """Talks to the Pulse daemon. Safe to share between threads.

    ``client`` identifies the program as ``"name/version"``. ``socket``
    overrides the path of the daemon's socket.
    """

    def __init__(self, socket: Optional[str] = None, client: str = "python/0") -> None:
        self._path = socket
        self._client = client
        host = _socket.gethostname().split(".")[0].lower() or "unknown"
        self._src = f"{client.split('/')[0]}@{host}"

    def publish(
        self,
        topic: str,
        data: Optional[Dict[str, Any]] = None,
        retain: bool = False,
        ttl: int = 0,
        sens: Optional[str] = None,
    ) -> bool:
        """Send an event without waiting for an answer.

        Takes at most 50 ms and returns False if the daemon is unavailable. An
        event that the daemon rejects still returns True: try it once with
        ``pulse emit --strict``. Two quick events may arrive
        swapped. Raises ValueError or TypeError if ``data`` is too large or no
        JSON object.

        ``retain`` makes the event the topic's current value for ``ttl``
        seconds (0: until replaced). Retaining without data clears the value.
        """
        event: Dict[str, Any] = {"topic": topic, "ts": _now(), "src": self._src}
        if data is not None:
            if not isinstance(data, dict):
                raise TypeError("data must be a dict")
            if len(_encode(data)) > MAX_DATA:
                raise ValueError(f"data is larger than {MAX_DATA} bytes")
            event["data"] = data
        if retain:
            event["retain"] = True
        if ttl:
            event["ttl"] = ttl
        if sens is not None:
            event["sens"] = sens
        # One write: the daemon handles all of it even after we hang up.
        lines = _line(self._hello()) + _line({"op": "pub", "event": event})

        deadline = time.monotonic() + _PUBLISH_TIMEOUT
        try:
            with _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM) as s:
                s.settimeout(_PUBLISH_TIMEOUT)
                s.connect(self._path or socket_path())
                s.settimeout(max(deadline - time.monotonic(), 0.001))
                s.sendall(lines)
            return True
        except OSError:
            return False

    def get(self, pattern: str = "state/#") -> List[Event]:
        """Return the current values whose topic matches, oldest first.

        Raises Unavailable without a daemon.
        """
        try:
            conn = _Connection(self._path or socket_path(), self._hello())
        except OSError as e:
            raise Unavailable(str(e)) from e
        values = []
        try:
            conn.send({"op": "get", "topic": pattern, "ref": "get"})
            while True:
                frame = conn.read()
                if frame["op"] == "ok" and frame.get("ref") == "get":
                    return values
                if frame["op"] == "event":
                    values.append(_parse_event(frame))
        except OSError as e:
            raise Unavailable(str(e)) from e
        finally:
            conn.close()

    def subscribe(self, *filters: str, state: bool = True) -> "Subscription":
        """Return an endless iterator over matching events.

        Filters may contain ``+`` (one level) and a final ``#`` (the rest).
        With ``state``, the current values come first. The iterator waits for
        a missing daemon and reconnects by itself. See Event for what to do
        about "reset". Iterating raises PulseError if a filter is invalid.
        """
        if not filters:
            raise ValueError("subscribe needs at least one filter")
        return Subscription(self._path, self._hello(), list(filters), state)

    def _hello(self) -> Dict[str, Any]:
        return {"op": "hello", "proto": PROTOCOL, "client": self._client}


class Subscription(Iterator[Event]):
    """The iterator returned by Client.subscribe.

    ``close()`` may be called from any thread and ends the iteration. Leaving
    a ``with`` block does the same.
    """

    def __init__(self, path: Optional[str], hello: Dict[str, Any], filters: List[str], state: bool) -> None:
        self._path = path
        self._hello = hello
        self._subscribe = {"op": "sub", "topics": filters, "state": state, "ref": "sub"}
        self._conn: Optional[_Connection] = None
        self._lock = threading.Lock()  # guards _conn against close()
        self._closed = threading.Event()
        self._queue: Deque[Event] = collections.deque()
        self._refreshing = False  # waiting for the snapshot that repairs a gap

    def __iter__(self) -> "Subscription":
        return self

    def __next__(self) -> Event:
        backoff = _BACKOFF[0]
        while not self._closed.is_set():
            if self._queue:
                return self._queue.popleft()
            try:
                if self._conn is None:
                    self._connect()
                self._handle(self._conn.read())  # type: ignore[union-attr]
                backoff = _BACKOFF[0]
            except PulseError:
                self.close()  # asking again would not help
                raise
            except OSError:
                if self._conn is not None:
                    self._disconnect()
                    self._refreshing = False
                    self._queue.append(Event(kind="reset"))
                    continue  # tell the caller first, then reconnect
                self._closed.wait(backoff)
                backoff = min(2 * backoff, _BACKOFF[1])
        raise StopIteration

    def _connect(self) -> None:
        conn = _Connection(self._path or socket_path(), self._hello)
        try:
            conn.send(self._subscribe)
            conn.wait_forever()
        except OSError:
            conn.close()
            raise
        with self._lock:
            if self._closed.is_set():
                conn.close()
                raise ConnectionAbortedError("closed")
            self._conn = conn

    def _handle(self, frame: Dict[str, Any]) -> None:
        op = frame["op"]
        if op == "dropped":
            # Ask for the current values. Until they arrive, live events go on.
            if not self._refreshing:
                self._refreshing = True
                self._conn.send(self._subscribe)  # type: ignore[union-attr]
        elif op == "ok" or op == "event" and "replay" in frame:
            if self._refreshing:
                self._refreshing = False
                self._queue.append(Event(kind="reset"))
            self._queue.append(Event(kind="ready") if op == "ok" else _parse_event(frame))
        elif op == "event":
            self._queue.append(_parse_event(frame))

    def _disconnect(self) -> None:
        with self._lock:
            conn, self._conn = self._conn, None
        if conn is not None:
            conn.close()

    def close(self) -> None:
        """End the iteration and close the connection."""
        self._closed.set()
        with self._lock:
            if self._conn is not None:
                self._conn.interrupt()

    def __enter__(self) -> "Subscription":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
        self._disconnect()

    def __del__(self) -> None:
        if getattr(self, "_conn", None) is not None:
            self._conn.close()  # type: ignore[union-attr]


class _Connection:
    """A connection after the handshake. Every failure is an OSError."""

    def __init__(self, path: str, hello: Dict[str, Any]) -> None:
        self._sock = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
        self._sock.settimeout(_REQUEST_TIMEOUT)
        self._file = self._sock.makefile("rb")
        try:
            self._sock.connect(path)
            self.send(hello)
            self.read()
        except BaseException:
            self.close()
            raise

    def wait_forever(self) -> None:
        self._sock.settimeout(None)

    def send(self, frame: Dict[str, Any]) -> None:
        self._sock.sendall(_line(frame))

    def read(self) -> Dict[str, Any]:
        """Return the next frame. Raises PulseError for an err frame."""
        line = self._file.readline(_MAX_LINE)
        if not line.endswith(b"\n"):
            raise ConnectionResetError("the daemon closed the connection")
        try:
            frame = json.loads(line)
            op = frame["op"]
        except (ValueError, KeyError, TypeError) as e:
            raise ConnectionAbortedError("the daemon sent an invalid line") from e
        if op == "err":
            raise PulseError(frame.get("code", ""), frame.get("msg", ""))
        return frame

    def interrupt(self) -> None:
        """Wake up a thread that is blocked in read."""
        try:
            self._sock.shutdown(_socket.SHUT_RDWR)
        except OSError:
            pass  # not connected any more

    def close(self) -> None:
        self._file.close()
        self._sock.close()


def _encode(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def _line(frame: Dict[str, Any]) -> bytes:
    return _encode(frame) + b"\n"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
