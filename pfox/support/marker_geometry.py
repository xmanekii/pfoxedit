"""Atlas-space geometry shared by read-only, symbolic object placeholders.

Their decoded (X,Y) coordinate is the TOP-LEFT of a 16x16 image,
not the centre. Manually composed enemy sprites use their own anchors.
Void-entrance outlines cover the real 32x16 footprint independently.
"""
PLACEHOLDER_SIZE=16


def placeholder_box(x: float, y: float, zoom: float) -> tuple[float,float,float,float]:
    return (x*zoom, y*zoom,
            (x+PLACEHOLDER_SIZE)*zoom, (y+PLACEHOLDER_SIZE)*zoom)


def placeholder_center(x: float, y: float, zoom: float) -> tuple[float,float]:
    return ((x+PLACEHOLDER_SIZE/2)*zoom,
            (y+PLACEHOLDER_SIZE/2)*zoom)
