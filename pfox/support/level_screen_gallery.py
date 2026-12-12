"""Pure-Python screen-palette filtering; each stage can show all bank-local IDs."""
from __future__ import annotations
from collections import Counter

def present_screen_counts(sections,guard_start):
    """Count the three screen IDs in each ordinary plus END section."""
    return Counter(s for section in sections[:guard_start] for s in section)

def screen_palette_ids(capacity,present_ids=(),query='',only_present=False):
    if capacity<0:raise ValueError('Negative screen table capacity')
    prefix=query.strip().upper().removeprefix('$').removeprefix('0X')
    if any(c not in '0123456789ABCDEF' for c in prefix):
        return []
    allowed=set(present_ids) if only_present else None
    digits=max(2,len(f'{max(capacity-1,0):X}'))
    return [i for i in range(capacity)
            if (allowed is None or i in allowed)
            and (not prefix or f'{i:0{digits}X}'.startswith(prefix))]
