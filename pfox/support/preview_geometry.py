"""Aspect-preserving fit for the structure preview.

Use the available viewport space up to the requested zoom limit. Qt renders with nearest-neighbour interpolation, including
at fractional magnifications. The user's preferred zoom remains the ceiling.
"""
from __future__ import annotations


def auto_fit_zoom(image_size, viewport_size, preferred=2.0, margin=8) -> float:
    iw, ih = map(int, image_size)
    vw, vh = map(int, viewport_size)
    if min(iw, ih, vw, vh) <= 0 or preferred <= 0:
        raise ValueError('Image, viewport and zoom must be positive')
    available_w = max(1, vw - max(0, margin))
    available_h = max(1, vh - max(0, margin))
    return min(float(preferred), available_w / iw, available_h / ih)
