"""Small original bitmap alphabet for native-resolution void labels."""

# Five rows, variable glyph widths; no external font or antialiasing.
GLYPHS = {
    '0': ('111','101','101','101','111'),
    '1': ('010','110','010','010','111'),
    '2': ('111','001','111','100','111'),
    '3': ('111','001','111','001','111'),
    '4': ('101','101','111','001','001'),
    '5': ('111','100','111','001','111'),
    '6': ('111','100','111','101','111'),
    '7': ('111','001','010','010','010'),
    '8': ('111','101','111','101','111'),
    '9': ('111','101','111','001','111'),
    '-': ('000','000','111','000','000'),
    'W': ('10001','10001','10101','10101','01010'),
    'a': ('000','110','001','111','111'),
    'r': ('000','101','110','100','100'),
    'p': ('000','110','101','110','100'),
    ' ': ('00',)*5,
    '?': ('111','001','011','000','010'),
}


def draw_void_destination(draw, x, y, text, color, width):
    """Centre a crisp label above a 32px pair, with a one-pixel dark halo."""
    glyphs=[GLYPHS[c] for c in text]
    text_width=sum(len(g[0])+1 for g in glyphs)-1
    left=max(1,min(x+(32-text_width)//2,width-text_width-1))
    # At the top image edge, place the label just inside the entrance.
    top=y-7 if y>=8 else y+2
    points=set()
    for glyph in glyphs:
        points.update((left+col,top+row) for row,line in enumerate(glyph)
                      for col,bit in enumerate(line) if bit=='1')
        left+=len(glyph[0])+1
    halo={(px+dx,py+dy) for px,py in points for dx in (-1,0,1)
          for dy in (-1,0,1)}-points
    draw.point(list(halo),fill=(18,8,28))
    draw.point(list(points),fill=color)
