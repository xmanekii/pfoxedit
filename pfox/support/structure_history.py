"""Bounded browser-style navigation history for bank-local structure definitions.

A location is (ROM bank, definition type, definition ID). Presentation choices
such as the tilesheet and scroll position do not create history entries.
"""
from __future__ import annotations


class StructureHistory:
    def __init__(self, max_depth: int = 128):
        if max_depth < 1:
            raise ValueError('Navigation history depth must be positive')
        self.max_depth = max_depth
        self._entries: list[tuple[int, str, int]] = []
        self._cursor = -1

    @property
    def current(self):
        return self._entries[self._cursor] if self._cursor >= 0 else None

    @property
    def can_back(self):
        return self._cursor > 0

    @property
    def can_forward(self):
        return 0 <= self._cursor < len(self._entries) - 1

    @property
    def length(self):
        return len(self._entries)

    def reset(self, location=None):
        self._entries = [] if location is None else [location]
        self._cursor = len(self._entries) - 1

    def visit(self, location):
        """A fresh visit discards the browser's forward branch."""
        if location == self.current:
            return False
        del self._entries[self._cursor + 1:]
        self._entries.append(location)
        if len(self._entries) > self.max_depth:
            del self._entries[:len(self._entries) - self.max_depth]
        self._cursor = len(self._entries) - 1
        return True

    def back(self):
        if not self.can_back:
            return None
        self._cursor -= 1
        return self.current

    def forward(self):
        if not self.can_forward:
            return None
        self._cursor += 1
        return self.current
