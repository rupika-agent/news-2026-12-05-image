#!/usr/bin/env python3
"""World News in One Image -- 5 December 2026.

Draws a 1024x1024 newspaper front page summarising the day's world
news in a single image. Pure Python standard library only: no network,
no external files, no Pillow. The PNG is encoded by hand (IHDR / IDAT /
IEND chunks, zlib compression) and the output is fully deterministic --
running the script twice produces byte-identical files.

Usage:
    python3 main.py
    MAKEFUN_OUTPUT_DIR=/some/dir python3 main.py   # writes entry.png there
"""

import math
import os
import struct
import zlib

# ---------------------------------------------------------------- canvas size
W, H = 1024, 1024
MARGIN = 36
LEFT = MARGIN
RIGHT = W - MARGIN
CONTENT_W = RIGHT - LEFT

# ------------------------------------------------------------------- colours
PAPER = (247, 243, 232)      # newspaper off-white
INK = (18, 18, 18)           # body black
RED = (178, 34, 28)          # masthead rule / kicker chip
NAVY = (20, 49, 92)          # masthead title
STORY_BLUE = (29, 78, 137)   # story headlines
GREEN = (28, 120, 66)        # market gains
GRAY = (96, 94, 86)          # secondary text
WHITE = (255, 255, 255)      # panels
RULE = (214, 208, 192)       # hairline separators
PANEL_GRAY = (232, 230, 222)  # "also today" box

# ------------------------------------------------------- 5x7 bitmap font
# Each glyph is 7 rows of 5 characters; '#' is a filled pixel.
# Designed from scratch for this page: A-Z, 0-9 and common punctuation.
FONT = {
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".####", "#....", "#....", "#....", "#....", "#....", ".####"),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": (".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "...#.", "..#..", "..#..", "..#.."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
    ".": (".....", ".....", ".....", ".....", ".....", ".##..", ".##.."),
    ",": (".....", ".....", ".....", ".....", ".....", ".##..", ".#..."),
    ":": (".....", ".##..", ".##..", ".....", ".##..", ".##..", "....."),
    ";": (".....", ".##..", ".##..", ".....", ".##..", ".##..", ".#..."),
    "'": ("..#..", "..#..", ".#...", ".....", ".....", ".....", "....."),
    '"': (".#.#.", ".#.#.", ".#.#.", ".....", ".....", ".....", "....."),
    "-": (".....", ".....", ".....", ".###.", ".....", ".....", "....."),
    "/": ("....#", "....#", "...#.", "...#.", "..#..", ".#...", "#...."),
    "(": ("...##", "..#..", ".#...", ".#...", ".#...", "..#..", "...##"),
    ")": ("##...", "..#..", "...#.", "...#.", "...#.", "..#..", "##..."),
    "%": ("#...#", "#..#.", "...#.", "..#..", ".#...", "#..#.", "#...#"),
    "$": ("..#..", ".####", "#.#..", ".###.", "..#.#", "####.", "..#.."),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "=": (".....", ".....", "#####", ".....", "#####", ".....", "....."),
    "!": ("..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."),
    "?": (".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."),
    "&": (".##..", "#..#.", "#..#.", ".#...", "#.#.#", "#..#.", ".##.#"),
}


# ------------------------------------------------------------ PNG encoding
def _chunk(kind, data):
    body = kind + data
    return (struct.pack(">I", len(data)) + body +
            struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))


def encode_png(width, height, raw_rgb):
    """Hand-rolled PNG: signature, IHDR, one IDAT, IEND."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    out = bytearray(b"\x89PNG\r\n\x1a\n")
    out += _chunk(b"IHDR", ihdr)
    out += _chunk(b"IDAT", zlib.compress(raw_rgb, 9))
    out += _chunk(b"IEND", b"")
    return bytes(out)


def _scanlines(width, height, px):
    """Raw RGB scanlines, one filter-type-0 byte ahead of each row."""
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)  # filter type 0 (None) for every scanline
        raw += px[y * stride:(y + 1) * stride]
    return bytes(raw)


# ------------------------------------------------------------------- canvas
class Canvas:
    """A plain RGB pixel buffer with tiny drawing primitives."""

    def __init__(self, width, height, bg):
        self.w = width
        self.h = height
        self.px = bytearray(width * height * 3)
        self.rect(0, 0, width, height, bg)

    def put(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i], self.px[i + 1], self.px[i + 2] = color

    def rect(self, x, y, w, h, color):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        r, g, b = color
        for yy in range(y0, y1):
            base = (yy * self.w + x0) * 3
            for xx in range(x0, x1):
                i = base + (xx - x0) * 3
                self.px[i], self.px[i + 1], self.px[i + 2] = r, g, b

    def line(self, x0, y0, x1, y1, color):
        """Bresenham line."""
        dx = abs(x1 - x0)
        sx = 1 if x0 < x1 else -1
        dy = -abs(y1 - y0)
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.put(x0, y0, color)
            if x0 == x1 and y0 == y1:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def circle(self, cx, cy, r, color):
        """Midpoint circle outline."""
        x = 0
        y = r
        d = 1 - r
        while x <= y:
            for sx, sy in ((x, y), (y, x), (-x, y), (-y, x),
                           (x, -y), (y, -x), (-x, -y), (-y, -x)):
                self.put(cx + sx, cy + sy, color)
            if d < 0:
                d += 2 * x + 3
            else:
                d += 2 * (x - y) + 5
                y -= 1
            x += 1

    def ellipse(self, cx, cy, rx, ry, color):
        """Outline of an axis-aligned ellipse, drawn as short chords."""
        prev = None
        for deg in range(0, 361, 3):
            a = math.radians(deg)
            pt = (round(cx + rx * math.cos(a)), round(cy + ry * math.sin(a)))
            if prev is not None:
                self.line(prev[0], prev[1], pt[0], pt[1], color)
            prev = pt

    # ------------------------------------------------------------ text
    def text_width(self, s, scale):
        if not s:
            return 0
        return (len(s) * 6 - 1) * scale

    def text(self, x, y, s, scale, color):
        """Draw text; raises if any part would leave the canvas."""
        w = self.text_width(s, scale)
        h = 7 * scale
        if x < 0 or y < 0 or x + w > self.w or y + h > self.h:
            raise ValueError(
                "text %r at (%d,%d) scale %d overflows canvas" % (s, x, y, scale))
        for i, ch in enumerate(s):
            glyph = FONT.get(ch, FONT["?"])
            ox = x + i * 6 * scale
            for row in range(7):
                bits = glyph[row]
                for col in range(5):
                    if bits[col] == "#":
                        self.rect(ox + col * scale, y + row * scale,
                                  scale, scale, color)

    def text_center(self, cx, y, s, scale, color):
        self.text(cx - self.text_width(s, scale) // 2, y, s, scale, color)

    def text_right(self, x_right, y, s, scale, color):
        self.text(x_right - self.text_width(s, scale), y, s, scale, color)

    def chip(self, x, y, s, scale, bg, fg):
        """Coloured label chip; returns its width."""
        pad = 12
        w = self.text_width(s, scale) + pad * 2
        h = 7 * scale + 10
        self.rect(x, y, w, h, bg)
        self.text(x + pad, y + 5, s, scale, fg)
        return w

    # ------------------------------------------------------------ PNG out
    def to_png_bytes(self):
        return encode_png(self.w, self.h,
                          _scanlines(self.w, self.h, self.px))


# ------------------------------------------------------------------- helpers
def wrap(text, max_chars):
    """Greedy word wrap; returns a list of lines, each <= max_chars."""
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            if not cur:
                cur = word
            elif len(cur) + 1 + len(word) <= max_chars:
                cur += " " + word
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
    return lines


def draw_story(c, x, y, width, headline, body):
    """One column story: blue headline (scale 3) + body (scale 2)."""
    for line in wrap(headline, width // 18):
        c.text(x, y, line, 3, STORY_BLUE)
        y += 25
    y += 6
    for line in wrap(body, width // 12):
        c.text(x, y, line, 2, INK)
        y += 18
    return y


def draw_wireframe_globe(c, cx, cy, r):
    """Small wireframe globe for the masthead, top right."""
    c.circle(cx, cy, r, NAVY)
    c.ellipse(cx, cy, 12, r, NAVY)
    c.ellipse(cx, cy, r, 12, NAVY)
    c.line(cx - r, cy, cx + r, cy, NAVY)


def draw_markets_panel(c, y):
    """White markets panel: Friday closes + cyber-stocks note.

    Returns the y just below the panel (8 px gap included).
    """
    panel_y = y
    inner_x = LEFT + 12
    inner_w = CONTENT_W - 24
    header_y = panel_y + 10
    rows_y0 = header_y + 22
    note_y = rows_y0 + 3 * 22 + 8
    panel_h = note_y + 14 + 10 - panel_y
    c.rect(LEFT, panel_y, CONTENT_W, panel_h, WHITE)
    c.rect(LEFT, panel_y, CONTENT_W, 1, RULE)
    c.rect(LEFT, panel_y + panel_h - 1, CONTENT_W, 1, RULE)
    c.rect(LEFT, panel_y, 1, panel_h, RULE)
    c.rect(RIGHT - 1, panel_y, 1, panel_h, RULE)
    c.text(inner_x, header_y, "MARKETS - FRIDAY CLOSE", 2, NAVY)
    col_step = inner_w // 3
    for r, row in enumerate(MARKETS):
        ry = rows_y0 + r * 22
        for k, (name, value, change) in enumerate(row):
            cx = inner_x + k * col_step
            label = "%s %s" % (name, value)
            c.text(cx, ry, label, 2, INK)
            c.text(cx + c.text_width(label, 2) + 6, ry, change, 2,
                   GREEN if change.startswith("+") else RED)
    c.rect(inner_x, note_y + 2, 10, 10, RED)
    c.text(inner_x + 16, note_y, MARKET_NOTE, 2, INK)
    return panel_y + panel_h + 8


# ------------------------------------------------------------------- content
HEADLINE = "BITCOIN CRASHES BELOW $42,000"
HEADLINE_BODY = (
    "BITCOIN FELL BELOW $42,000 FOR THE FIRST TIME IN NEARLY THREE YEARS, "
    "DROPPING 22% TO $41,985 AT ITS LOW. LIQUIDATIONS TOPPED $3.6-3.9 "
    "BILLION IN 24 HOURS. THE SELL-OFF FOLLOWED THE U.S. NATIONAL SECURITY "
    "AGENCY'S CALL ON 2 DECEMBER TO SPEED THE MOVE TO POST-QUANTUM "
    "CRYPTOGRAPHY, STOKING FEARS AI COULD BREAK ENCRYPTION. U.S. SPOT "
    "BITCOIN ETFS SAW $715.6 MILLION OF NET OUTFLOWS ON 3 DECEMBER. THE "
    "FEAR AND GREED INDEX FELL TO 8, EXTREME FEAR, AND BITCOIN'S MARKET "
    "VALUE SLIPPED BELOW $1 TRILLION."
)

LEFT_STORIES = [
    ("US JOBS UNEXPECTEDLY FALL",
     "U.S. NONFARM PAYROLLS FELL BY 6,000 IN NOVEMBER, FAR BELOW "
     "EXPECTATIONS OF A GAIN OF ABOUT 90,000. THE UNEMPLOYMENT RATE "
     "WAS 4.0%."),
    ("TRUCK FIRE IN FUJIAN TUNNEL KILLS 26",
     "A TRUCK CAUGHT FIRE IN A TUNNEL IN FUJIAN, CHINA, KILLING "
     "26 PEOPLE."),
]

RIGHT_STORIES = [
    ("BLAST AT SAROV NUCLEAR CENTRE KILLS 5",
     "AN EXPLOSION AT RUSSIA'S FEDERAL NUCLEAR CENTRE IN SAROV "
     "KILLED FIVE EMPLOYEES."),
    ("F-16 DOWN NEAR HORMUZ, PILOT RESCUED",
     "A U.S. F-16 CRASHED NEAR THE STRAIT OF HORMUZ AND ITS PILOT "
     "WAS RESCUED. FOR THE SECOND TIME IN A WEEK, U.S. FORCES DOWNED "
     "A SUSPECTED IRANIAN SEA DRONE BELIEVED TO BE LAYING MINES."),
]

# (name, value, change) -- Friday 5 December 2026 closes
MARKETS = [
    [("S&P 500", "7,297.07", "-1.47%"), ("NASDAQ", "24,186.78", "-2.37%"),
     ("NIKKEI", "59,944.73", "-2.70%")],
    [("DAX", "25,917.05", "+0.40%"), ("FTSE", "10,976.26", "+0.46%"),
     ("HANG SENG", "22,272.52", "-1.17%")],
    [("BRENT", "$91.63", "-1.41%"), ("GOLD", "$3,783.30", "+0.33%"),
     ("EUR/USD", "1.08", "-0.13%")],
]
MARKET_NOTE = "CYBER STOCKS JUMPED AS THE NSA WARNED AI WEAKENS ENCRYPTION."

STRIP_HEADLINE = "BOLTON SENTENCED TO SIX MONTHS"
STRIP_BODY = (
    "FORMER U.S. NATIONAL SECURITY ADVISER JOHN BOLTON WAS SENTENCED TO "
    "SIX MONTHS IN PRISON IN A CLASSIFIED DOCUMENTS CASE."
)

ALSO_TODAY = (
    "ALSO TODAY: INDONESIA PAPUA UNREST KILLS AT LEAST 62 - CHRISTINE "
    "LAGARDE ELECTED WORLD ECONOMIC FORUM CHAIR - OECD FORECASTS 3.2% "
    "GLOBAL GROWTH IN 2026 - EBOLA TOPS 12,500 CASES, 6,166 "
    "DEATHS - PUTIN TO SKIP G20 SUMMIT IN FLORIDA - "
    "TRUMP NAMES MIKE WALTZ WHITE HOUSE PRESS SECRETARY."
)


# ------------------------------------------------------------------- layout
def draw_page():
    c = Canvas(W, H, PAPER)
    y = MARGIN

    # -- red rule + masthead -------------------------------------------
    c.rect(LEFT, y, CONTENT_W, 6, RED)
    y += 6 + 8
    c.text(LEFT, y, "WORLD NEWS", 8, NAVY)
    # small wireframe globe, top right
    draw_wireframe_globe(c, 925, 78, 30)

    # -- date row -------------------------------------------------------
    y = 114
    c.rect(LEFT, y, CONTENT_W, 2, INK)
    y += 2 + 6
    c.text(LEFT, y, "SATURDAY, 5 DECEMBER 2026", 2, INK)
    c.text_right(RIGHT, y, "THE DAY IN SIX STORIES", 2, GRAY)
    y += 14 + 6
    c.rect(LEFT, y, CONTENT_W, 2, INK)
    y += 2 + 10

    # -- top story ------------------------------------------------------
    c.chip(LEFT, y, "TOP STORY", 2, RED, WHITE)
    y += 24 + 8
    c.text(LEFT, y, HEADLINE, 5, INK)
    y += 35 + 9
    for line in wrap(HEADLINE_BODY, CONTENT_W // 12):
        c.text(LEFT, y, line, 2, INK)
        y += 18
    y += 8
    c.rect(LEFT, y, CONTENT_W, 2, RULE)
    y += 2 + 10

    # -- two-column stories ---------------------------------------------
    col_top = y
    col_w = 460
    gap_x = 512  # vertical divider between the columns
    ly = col_top
    for head, body in LEFT_STORIES:
        ly = draw_story(c, LEFT, ly, col_w, head, body)
        ly += 16
    ry = col_top
    for head, body in RIGHT_STORIES:
        ry = draw_story(c, gap_x + 16, ry, col_w, head, body)
        ry += 16
    col_bottom = max(ly, ry) - 16
    c.rect(gap_x, col_top, 2, col_bottom - col_top, RULE)
    y = col_bottom + 8
    c.rect(LEFT, y, CONTENT_W, 2, RULE)
    y += 2 + 8

    # -- markets panel ----------------------------------------------------
    y = draw_markets_panel(c, y)
    c.rect(LEFT, y, CONTENT_W, 2, RULE)
    y += 2 + 8

    # -- strip story ------------------------------------------------------
    for line in wrap(STRIP_HEADLINE, CONTENT_W // 18):
        c.text(LEFT, y, line, 3, STORY_BLUE)
        y += 25
    y += 6
    for line in wrap(STRIP_BODY, CONTENT_W // 12):
        c.text(LEFT, y, line, 2, INK)
        y += 18
    y += 7

    # -- also today -------------------------------------------------------
    box_y = y
    pad = 10
    lines = wrap(ALSO_TODAY, (CONTENT_W - pad * 2) // 12)
    box_h = pad + len(lines) * 18 + pad
    c.rect(LEFT, box_y, CONTENT_W, box_h, PANEL_GRAY)
    label = "ALSO TODAY: "
    ty = box_y + pad
    for i, line in enumerate(lines):
        if i == 0:
            c.text(LEFT + pad, ty, label, 2, RED)
            rest = line[len(label):]
            c.text(LEFT + pad + c.text_width(label, 2), ty, rest, 2, GRAY)
        else:
            c.text(LEFT + pad, ty, line, 2, GRAY)
        ty += 18
    y = box_y + box_h

    if y > H - MARGIN:
        raise ValueError("page bottom y=%d exceeds margin" % y)
    return c, y


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    canvas, bottom_y = draw_page()
    data = canvas.to_png_bytes()
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    print("Wrote %s (%d bytes), page bottom y=%d" % (path, len(data), bottom_y))


if __name__ == "__main__":
    main()
