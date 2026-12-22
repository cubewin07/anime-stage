"""Small bounded LRU cache for finished sprite frames."""

from __future__ import annotations

from collections import OrderedDict
from typing import Callable, Generic, Hashable, Optional, TypeVar

V = TypeVar("V")


class LRUCache(Generic[V]):
    """Least-recently-used cache bounded by entry count and, optionally, by total bytes.

    Sprites are rasterised at whatever height the layout asks for, so a frame can be a few
    kilobytes or a few hundred; `max_bytes` keeps a character's memory flat either way.
    """

    def __init__(self, maxsize: int = 512, max_bytes: Optional[int] = None) -> None:
        self.maxsize = max(1, maxsize)
        self.max_bytes = max_bytes
        self.nbytes = 0
        self._data: "OrderedDict[Hashable, V]" = OrderedDict()
        self.hits = 0
        self.misses = 0

    def __len__(self) -> int:
        return len(self._data)

    def __contains__(self, key: Hashable) -> bool:
        return key in self._data

    @staticmethod
    def _weight(value: object) -> int:
        return int(getattr(value, "nbytes", 0))

    def get_or_build(self, key: Hashable, build: Callable[[], V]) -> V:
        try:
            value = self._data[key]
        except KeyError:
            self.misses += 1
            value = build()
            self._data[key] = value
            self.nbytes += self._weight(value)
            while len(self._data) > 1 and (
                len(self._data) > self.maxsize or (self.max_bytes is not None and self.nbytes > self.max_bytes)
            ):
                _, old = self._data.popitem(last=False)
                self.nbytes -= self._weight(old)
            return value
        self.hits += 1
        self._data.move_to_end(key)
        return value

    def clear(self) -> None:
        self._data.clear()
        self.nbytes = 0
        self.hits = self.misses = 0
