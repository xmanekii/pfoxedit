"""Per-structure-type presentation settings, shared across terrain banks.

The values are UI-only: none of them influence ROM data or artwork. Splitter
positions are stored proportionally so they remain usable after resizing the
main window or switching to a bank with a differently sized page.
"""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class StructureViewPreferences:
    definition_zoom: int = 100
    child_zoom: int = 100
    preview_zoom: float | None = None
    horizontal: tuple[float, float, float] | None = None
    vertical: tuple[float, float] | None = None

    def remember_split(self, which: str, sizes) -> None:
        expected = 3 if which == 'horizontal' else 2 if which == 'vertical' else 0
        if not expected:
            raise ValueError(f'Unknown splitter: {which}')
        if len(sizes) != expected or any(s < 0 for s in sizes):
            return
        total = sum(sizes)
        if total <= 0 or any(s == 0 for s in sizes):
            return  # Ignore uninitialised/collapsed widget geometry.
        setattr(self, which, tuple(s / total for s in sizes))

    def split_sizes(self, which: str, total: int) -> list[int] | None:
        if which not in ('horizontal', 'vertical'):
            raise ValueError(f'Unknown splitter: {which}')
        proportions = getattr(self, which)
        if proportions is None or total <= 0:
            return None
        return [max(1, round(p * total)) for p in proportions]
