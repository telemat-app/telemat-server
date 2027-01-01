"""Draws Telemat's chat backgrounds: ornaments of different cultures, each one seamless tile, light and dark, as SVG."""
import math, os, sys

OUT = sys.argv[1] if len(sys.argv) > 1 else "out"


def f(n):
    return f"{n:.2f}".rstrip("0").rstrip(".")


def pts(ps):
    return " ".join(f"{f(x)},{f(y)}" for x, y in ps)


def poly(ps, fill="none", stroke=None, w=1):
    s = f' stroke="{stroke}" stroke-width="{f(w)}" stroke-linejoin="round"' if stroke else ""
    return f'<polygon points="{pts(ps)}" fill="{fill}"{s}/>'


def circle(x, y, r, fill="none", stroke=None, w=1):
    s = f' stroke="{stroke}" stroke-width="{f(w)}"' if stroke else ""
    return f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r)}" fill="{fill}"{s}/>'


def rect(x, y, w, h, fill):
    return f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}" fill="{fill}"/>'


def path(d, fill="none", stroke=None, w=1, extra=""):
    s = f' stroke="{stroke}" stroke-width="{f(w)}" stroke-linecap="round" stroke-linejoin="round"' if stroke else ""
    return f'<path d="{d}" fill="{fill}"{s}{extra}/>'


def at(x, y, body, angle=0, scale=1):
    t = f"translate({f(x)} {f(y)})" + (f" rotate({f(angle)})" if angle else "") + (f" scale({f(scale)})" if scale != 1 else "")
    return f'<g transform="{t}">{body}</g>'


def around(n, body, start=0):
    return "".join(f'<g transform="rotate({f(start + 360 * i / n)})">{body}</g>' for i in range(n))


def star(n, r1, r2, start=-90):
    return [
        ((r1 if i % 2 == 0 else r2) * math.cos(math.radians(start + 180 * i / n)),
         (r1 if i % 2 == 0 else r2) * math.sin(math.radians(start + 180 * i / n)))
        for i in range(2 * n)
    ]


def wrapped(size, x, y, body, r):
    """The body at a place, and again past the opposite edges it crosses, for the tile to be seamless."""
    out = []
    for dx in (-size, 0, size):
        for dy in (-size, 0, size):
            if -r < x + dx < size + r and -r < y + dy < size + r:
                out.append(at(x + dx, y + dy, body))
    return "".join(out)


def pixels(rows, cell, colors, cross=False):
    out = []
    for y, row in enumerate(rows):
        x = 0
        while x < len(row):
            c = row[x]
            n = 1
            if not cross:
                while x + n < len(row) and row[x + n] == c:
                    n += 1
            if c in colors:
                if cross:
                    g = cell * 0.14
                    a, b, p, q = x * cell + g, (x + 1) * cell - g, y * cell + g, (y + 1) * cell - g
                    out.append((colors[c], f"M{f(a)} {f(p)}L{f(b)} {f(q)}M{f(b)} {f(p)}L{f(a)} {f(q)}"))
                else:
                    out.append((colors[c], f"M{f(x * cell)} {f(y * cell)}h{f(n * cell)}v{f(cell)}h-{f(n * cell)}z"))
            x += n
    by = {}
    for c, d in out:
        by[c] = by.get(c, "") + d
    return "".join(path(d, stroke=c, w=cell * 0.3) if cross else path(d, fill=c) for c, d in by.items())


# --- The ornaments. Each takes its colours: the ground first, then from the strongest.


def kilim(g, a, b, c, d):
    """Anatolian kilim: stepped medallions with ram's horns, between running zigzags."""
    n, rows = 32, []
    for y in range(40):
        row = ""
        for x in range(n):
            if y < 32:
                dx, dy = abs(x - 15.5), abs(y - 15.5)
                k = math.floor((dx + dy) / 2)
                ch = {0: "c", 1: "c", 2: ".", 3: "a", 4: "a", 5: "d", 6: "b", 7: "b", 8: "."}.get(k, None)
                if ch is None:
                    ex, ey = int(15.5 - dx), int(15.5 - dy)
                    # A ram's horn, mirrored in every corner.
                    horn = ("a......", "aaa.aa.", "..a..a.", "..aaaa.", ".......")
                    ch = horn[ey][ex] if ey < len(horn) and ex < len(horn[0]) else "."
            else:
                t = (x + 4) % 8
                z = t if t < 4 else 7 - t
                v = y - 32
                ch = "b" if v in (0, 7) else "a" if v - 2 == z else "c" if v - 1 == z else "."
            row += ch
        rows.append(row)
    return 160, 200, g, pixels(rows, 5, {"a": a, "b": b, "c": c, "d": d})


def persian(g, a, b, c, d):
    """Persian carpet: palmettes in a lattice of vines, with boteh, the curved leaf."""
    s = 200
    vine = "".join(
        path(p, stroke=c, w=2.2)
        for p in (
            "M0 0C40 10 60 40 100 100", "M200 0C160 10 140 40 100 100", "M0 200C40 190 60 160 100 100", "M200 200C160 190 140 160 100 100",
        )
    )
    petal = path("M0 -9C7 -16 8 -25 0 -33C-8 -25 -7 -16 0 -9Z", fill=a)
    inner = path("M0 -6C4 -10 4 -16 0 -20C-4 -16 -4 -10 0 -6Z", fill=d)
    big = around(8, petal) + around(8, inner, 22.5) + circle(0, 0, 7, b) + circle(0, 0, 3, g)
    small = around(6, path("M0 -5C5 -10 5 -17 0 -22C-5 -17 -5 -10 0 -5Z", fill=b)) + circle(0, 0, 5, a) + circle(0, 0, 2, g)
    boteh = (
        path("M0 24C-17 24 -20 4 -8 -8C0 -16 4 -22 -4 -30C14 -28 20 -10 17 6C15 18 9 24 0 24Z", fill=b)
        + path("M0 17C-10 17 -12 5 -5 -3C2 -10 6 -14 5 -20C13 -12 13 0 10 8C8 14 5 17 0 17Z", fill=g)
        + around(5, path("M0 -1C2 -3 2 -6 0 -8C-2 -6 -2 -3 0 -1Z", fill=a)).join(('<g transform="translate(1 7)">', "</g>"))
    )
    leaf = path("M0 0C5 -5 12 -6 18 -2C13 4 6 5 0 0Z", fill=c)
    leaves = "".join(
        at(x, y, leaf, r)
        for x, y, r in ((42, 20, 60), (62, 42, -20), (158, 20, 120), (138, 42, 200), (42, 180, -60), (62, 158, 20), (158, 180, 240), (138, 158, 160))
    )
    return s, s, g, (
        vine + leaves + at(100, 100, big) + wrapped(s, 0, 0, small, 30)
        + wrapped(s, 100, 0, boteh, 34) + wrapped(s, 0, 100, f'<g transform="scale(-1 1)">{boteh}</g>', 34)
    )


def bukhara(g, a, b, c, d):
    """Turkmen carpet of Bukhara: rows of quartered guls, the octagons of the tribes, and small crosses between."""
    n, m = 48, 32
    grid = [["."] * n for _ in range(m)]
    for y in range(m):
        for x in range(n):
            dx, dy = abs(x - 23.5), abs(y - 15.5)
            # An octagon, wider than it's tall.
            k = max(dx / 15, dy / 11, (dx + dy) / 20)
            if k <= 1.02:
                quarter = (x < 23.5) == (y < 15.5)
                ch = "a" if k > 0.9 else "." if k > 0.8 else ("b" if quarter else "d")
                if k <= 0.8:
                    # Three clover leaves in each quarter.
                    for lx, ly in ((9.5, 2.5), (5.5, 6.5), (9.5, 6.5)):
                        if abs(dx - lx) + abs(dy - ly) <= 1.5:
                            ch = "."
                    if dx + dy <= 5.5:
                        ch = "." if dx + dy > 4.5 else "a" if dx + dy > 2.5 else "c"
                    elif min(dx, dy) < 0.6:
                        ch = "a"
            else:
                # The corners make a small gul of their own.
                ex, ey = 23.5 - dx, 15.5 - dy
                t = ex + ey
                ch = "c" if t <= 1 else "a" if 3 <= t <= 4 else "b" if t == 6 and min(ex, ey) > 0 else "."
                if min(ex, ey) < 1 and 5 <= t <= 8:
                    ch = "a"
            grid[y][x] = ch
    return 216, 144, g, pixels(["".join(r) for r in grid], 4.5, {"a": a, "b": b, "c": c, "d": d})


def zellige(g, a, b, c, d):
    """Moroccan zellige: eight-pointed stars and the crosses between them, with a line of grout."""
    s = 160
    h = s / 2
    R = h / 2 * 1.0824 * 0.94
    r = R * math.cos(math.radians(45)) / math.cos(math.radians(22.5))
    out = [rect(0, 0, s, s, g)]
    tile = lambda col, core: poly(star(8, R, r, -67.5 - 22.5), col) + poly(star(8, R * 0.66, r * 0.66), g) + poly(star(8, R * 0.52, r * 0.52), core) + circle(0, 0, 4, g)
    for i in range(2):
        for j in range(2):
            col, core = ((a, c), (b, d))[(i + j) % 2]
            out.append(at(h / 2 + i * h, h / 2 + j * h, tile(col, core)))
    q = 15
    cross = poly([(0, -q * 1.35), (q * 0.42, -q * 0.42), (q * 1.35, 0), (q * 0.42, q * 0.42), (0, q * 1.35), (-q * 0.42, q * 0.42), (-q * 1.35, 0), (-q * 0.42, -q * 0.42)], c)
    for i in range(2):
        for j in range(2):
            out.append(wrapped(s, i * h, j * h, cross, 24))
    return s, s, g, "".join(out)


def suzani(g, a, b, c, d):
    """Uzbek suzani: embroidered suns and pomegranates on curling stems."""
    s = 220
    ray = path("M0 -25C6 -30 7 -38 0 -46C-7 -38 -6 -30 0 -25Z", fill=b)
    sun = circle(0, 0, 50, stroke=c, w=2) + around(16, ray) + circle(0, 0, 22, a) + around(10, circle(0, -16, 2.2, g)) + circle(0, 0, 10, d) + circle(0, 0, 4, a)
    pome = (
        path("M0 -18C16 -18 22 -4 18 8C14 19 6 22 0 22C-6 22 -14 19 -18 8C-22 -4 -16 -18 0 -18Z", fill=a)
        + path("M-7 -17L-10 -28L-3 -22L0 -30L3 -22L10 -28L7 -17Z", fill=b)
        + path("M0 -9C8 -9 11 -2 9 5C7 11 3 14 0 14C-3 14 -7 11 -9 5C-11 -2 -8 -9 0 -9Z", fill=g)
        + "".join(circle(x, y, 2, a) for x, y in ((0, -4), (-4, 2), (4, 2), (0, 8)))
    )
    leaf = path("M0 0C6 -9 18 -11 28 -4C20 5 8 7 0 0Z", fill=c)
    # From each small sun to the pomegranates beside it.
    branch = path("M0 0C30 34 80 34 110 0", stroke=c, w=2.4) + at(36, 23, leaf, 62) + at(74, 23, leaf, 62, 0.8) + at(52, 26, leaf, -28, 0.7)
    stem = branch + at(s, 0, branch, 90) + at(s, s, branch, 180) + at(0, s, branch, 270)
    leaves = ""
    return s, s, g, stem + leaves + at(110, 110, sun) + wrapped(s, 0, 0, f'<g transform="scale(.62)">{sun}</g>', 34) + wrapped(s, 110, 0, pome, 32) + wrapped(s, 0, 110, pome, 32)


def vyshyvanka(g, a, b, c, d):
    """Ukrainian embroidery: the eight-pointed rose in a lattice, in cross-stitch."""
    n = 36
    quarter = [
        "..........aa......",
        ".........aaa......",
        "........aaaa......",
        ".......aaaba......",
        "......aaabba......",
        "..aaaaaabbba......",
        "..aabbbaabba......",
        "...aabbbaaba......",
        "....aaabbaaa......",
        ".....aaaaaa.......",
    ]
    grid = [["."] * n for _ in range(n)]
    m = n / 2 - 0.5
    for y in range(n):
        for x in range(n):
            dx, dy = abs(x - m), abs(y - m)
            k = dx + dy
            if k in (17, 18):
                grid[y][x] = "b"
            elif k == 20:
                grid[y][x] = "c"
            # The rose: eight rhombs around the middle.
            p, q = max(dx, dy), min(dx, dy)
            if 0.5 <= q and p <= 10 and p - q >= 0:
                if abs(q - p / 2) <= (2.5 if 3 <= p <= 8 else 1.2) and q <= p - 1.0 and k < 15:
                    grid[y][x] = "a"
            if k <= 2:
                grid[y][x] = "b"
            ex, ey = m - dx, m - dy
            if ex + ey <= 5:
                grid[y][x] = "a" if ex + ey in (0, 1, 4) else "b" if ex + ey == 2 else "."
    return 180, 180, g, pixels(["".join(r) for r in grid], 5, {"a": a, "b": b, "c": c, "d": d}, cross=True)


def seigaiha(g, a, b, c, d):
    """Japanese seigaiha: waves upon waves of the calm sea."""
    r, out = 40, []
    w, h = 4 * r, 4 * r / 2
    for row in range(-1, 7):
        y = row * r / 2 + r / 2
        for i in range(-1, 4):
            x = i * 2 * r + (r if row % 2 else 0)
            kind = ((i % 2) * 2 + row % 4) % 4
            k = {0: (a, b), 1: (c, d), 2: (b, d), 3: (c, b)}[kind]
            out.append(circle(x, y, r, g) + circle(x, y, r - 1.6, stroke=k[0], w=3) + circle(x, y, r * 0.72, stroke=k[1], w=3) + circle(x, y, r * 0.47, stroke=k[0], w=3) + circle(x, y, r * 0.2, k[1]))
    return w, h, g, "".join(out)


def jali(g, a, b, c, d):
    """Mughal jali: the pierced stone screen of six-pointed stars, with lotus flowers in it."""
    u = 46
    w, h = u * math.sqrt(3) * 2, u * 6 / 2
    w = u * 2 * math.sqrt(3)
    h = u * 6
    out = []
    lotus = around(6, path("M0 -3C5 -8 5 -15 0 -20C-5 -15 -5 -8 0 -3Z", fill=b)) + around(6, path("M0 -2C3 -5 3 -9 0 -12C-3 -9 -3 -5 0 -2Z", fill=d), 30) + circle(0, 0, 3, a)
    hexa = [(u * 0.98 * math.cos(math.radians(60 * i + 30)), u * 0.98 * math.sin(math.radians(60 * i + 30))) for i in range(6)]
    st = star(6, u * 0.98, u * 0.98 / math.sqrt(3), -90)
    cell = poly(hexa, stroke=c, w=3.4) + poly(st, stroke=a, w=2.4) + lotus
    bud = circle(0, 0, 4, d)
    for row in range(-1, 6):
        for i in range(-1, 4):
            x = i * u * math.sqrt(3) + (u * math.sqrt(3) / 2 if row % 2 else 0)
            y = row * u * 1.5
            out.append(at(x, y, cell))
            out.append(at(x, y - u, bud))
    return w, h, g, "".join(out)


def kente(g, a, b, c, d):
    """Ghanaian kente: strips woven of blocks, each strip half a block off the one before."""
    u, out = 60, []
    def bars(x, y, p, q):
        return "".join(rect(x, y + i * 10 + 2, u, 6, p if i % 2 == 0 else q) for i in range(6))
    def steps(x, y, p, q):
        o = rect(x, y, u, u, p)
        for i in range(3):
            o += rect(x + 10 * i, y + 10 * i, u - 20 * i, 5, q) + rect(x + 10 * i, y + u - 10 * i - 5, u - 20 * i, 5, q)
        return o + poly([(x + 30, y + 21), (x + 39, y + 30), (x + 30, y + 39), (x + 21, y + 30)], g)
    def zig(x, y, p, q):
        o = ""
        for i in range(4):
            yy = y + i * 15 + 4
            o += path(f"M{x} {yy + 6}" + "".join(f"L{x + 7.5 * (k + 1)} {yy + (0 if k % 2 == 0 else 6)}" for k in range(8)), stroke=p if i % 2 == 0 else q, w=4)
        return o
    blocks = [(bars, a, b), (steps, b, d), (zig, a, c), (steps, c, a), (bars, b, c), (steps, a, d), (zig, b, d), (steps, d, b)]
    n = 4
    for s in range(4):
        for r in range(-1, n + 1):
            fn, p, q = blocks[((r % n) * 2 + s * 3 + (s // 2)) % 8]
            y = r * u + (u / 2 if s % 2 else 0)
            out.append(fn(s * (u + 6) + 3, y, p, q))
    return 4 * (u + 6), n * u, g, "".join(out)


def azulejo(g, a, b, c, d):
    """Portuguese azulejo: four painted tiles make one flower."""
    s = 150
    h = s / 2
    fleur = (
        path("M0 0C14 -14 14 -34 0 -50C-14 -34 -14 -14 0 0Z", fill=a)
        + path("M0 -10C7 -18 7 -30 0 -39C-7 -30 -7 -18 0 -10Z", fill=g)
        + path("M0 -15C3.500 -20 3.500 -27 0 -32C-3.500 -27 -3.500 -20 0 -15Z", fill=c)
    )
    scroll = path("M0 -14C10 -24 26 -22 28 -10C29 -2 20 2 16 -4", stroke=b, w=3.2)
    mid = around(4, fleur) + around(4, scroll, 45) + around(4, f'<g transform="scale(-1 1)">{scroll}</g>', 45) + circle(0, 0, 9, g) + circle(0, 0, 6, c)
    corner = circle(0, 0, 27, stroke=b, w=4) + circle(0, 0, 20, stroke=a, w=2) + around(8, path("M0 -4C4 -7 4 -12 0 -16C-4 -12 -4 -7 0 -4Z", fill=a)) + circle(0, 0, 3.5, c)
    grout = path(f"M0 0H{s}M0 {h}H{s}M0 0V{s}M{h} 0V{s}", stroke=d, w=1.2)
    return s, s, g, grout + at(h, h, mid) + wrapped(s, 0, 0, corner, 32) + wrapped(s, h, 0, poly([(0, -9), (9, 0), (0, 9), (-9, 0)], c), 10) + wrapped(s, 0, h, poly([(0, -9), (9, 0), (0, 9), (-9, 0)], c), 10)


def andes(g, a, b, c, d):
    """Andean weaving: the stepped cross, the chakana, and the wave that climbs in steps."""
    n, rows = 32, []
    wave = ["aaaaaaaa", "a......a", "a.aaaa.a", "a.a..a.a", "a.a.aa.a", "a.a....a", "a.aaaaaa", "a......."]
    for y in range(40):
        row = ""
        for x in range(n):
            if y < 28:
                dx, dy = abs(x - 15.5), abs(y - 13.5)
                def chak(s):
                    return (dx < s * 3 and dy < s) or (dx < s * 2 and dy < s * 2) or (dx < s and dy < s * 3)
                if chak(1):
                    ch = "c"
                elif chak(2):
                    ch = "."
                elif chak(3):
                    ch = "a"
                elif chak(4):
                    ch = "d"
                else:
                    ex, ey = 15.5 - dx, 13.5 - dy
                    ch = "b" if ex + ey in (0, 1, 2, 5) else "c" if ex + ey == 4 else "."
            elif y in (28, 39):
                ch = "b"
            elif y in (29, 38):
                ch = "."
            else:
                ch = wave[y - 30][x % 8].replace("a", "c" if (x // 8) % 2 else "a")
            row += ch
        rows.append(row)
    return 160, 200, g, pixels(rows, 5, {"a": a, "b": b, "c": c, "d": d})


def place(size, *items):
    """Motifs on a tile: (x, y, body, angle, scale), each also past the edges it crosses."""
    return "".join(wrapped(size, x, y, f'<g transform="rotate({f(r)}) scale({f(k)})">{body}</g>', 90 * k) for x, y, body, r, k in items)


def petal(length, width, col, off=0):
    return path(f"M0 {f(-off)}C{f(width)} {f(-off - length * 0.3)} {f(width * 0.8)} {f(-off - length * 0.8)} 0 {f(-off - length)}C{f(-width * 0.8)} {f(-off - length * 0.8)} {f(-width)} {f(-off - length * 0.3)} 0 {f(-off)}Z", fill=col)


def stroke_leaf(col, length=26):
    """A brush stroke: round where the brush was pressed, thin where it left."""
    k = length / 26
    return path(f"M0 0C{f(-5 * k)} {f(-5 * k)} {f(-7 * k)} {f(-18 * k)} {f(3 * k)} {f(-26 * k)}C{f(7 * k)} {f(-17 * k)} {f(6 * k)} {f(-7 * k)} 0 0Z", fill=col)


def line(d, col, w=2):
    return path(d, stroke=col, w=w)


def mirrored(half, cell, colors, cross=False):
    return pixels([row + row[::-1] for row in half], cell, colors, cross)


# --- Ukraine


def petrykivka(g, a, b, c, d):
    """Petrykivka painting: flowers of brush strokes, with viburnum berries."""
    flower = around(12, petal(30, 7, a, 12)) + around(12, petal(17, 3.5, b, 12), 15) + circle(0, 0, 13, b) + around(9, circle(0, -8.5, 1.8, a)) + circle(0, 0, 4, a)
    blue = around(7, petal(20, 7, d, 5)) + around(7, petal(10, 2.6, g, 9)) + circle(0, 0, 6, b) + circle(0, 0, 2.4, a)
    berries = line("M0 20C0 8 0 0 0 -6M0 4L-11 -6M0 4L11 -6", c, 2) + "".join(circle(x, y, 5, a) + circle(x - 1.5, y - 1.5, 1.2, g) for x, y in ((-12, -8), (-4, -13), (5, -13), (13, -8), (0, -4), (-8, -1), (8, -1)))
    sprig = line("M0 0C10 -18 8 -40 -6 -58", c, 2.4) + "".join(at(x, y, stroke_leaf(c, n), r) for x, y, r, n in ((4, -10, 50, 24), (5, -14, -60, 22), (7, -28, 35, 22), (6, -32, -70, 20), (2, -44, 25, 18), (0, -48, -75, 16)))
    return 240, 240, g, place(240, (62, 50, sprig, 130, 1), (178, 50, sprig, -130, 1), (62, 190, sprig, 50, 1), (178, 190, sprig, -50, 1),
        (120, 120, flower, 0, 1.15), (0, 0, flower, 0, 0.85), (0, 120, blue, 0, 1.1), (120, 0, berries, 0, 1.15), (62, 62, circle(0, 0, 3, b), 0, 1), (178, 178, circle(0, 0, 3, b), 0, 1))


def pryimachenko(g, a, b, c, d, e, k):
    """In the spirit of Maria Pryimachenko: a kind beast in flowers and dots that never was, and its bird."""
    bloom = lambda p, q, r: around(8, circle(0, -13, 6.5, p)) + around(8, circle(0, -13, 2.4, q)) + circle(0, 0, 8.5, q) + circle(0, 0, 4, r)
    eye = circle(0, 0, 10.5, g) + circle(0, 0, 8, b) + circle(0, 0, 5, k) + circle(-1.6, -1.8, 1.6, g) + around(5, line("M0 -12L0 -17", k, 2), -60)
    dots = "".join(circle(-34 + 11 * i, 2 + 7 * math.sin(i * 1.05) , 3.6, (b, g)[i % 2]) for i in range(7))
    dots += "".join(circle(-28 + 11 * i, -13 + 3 * math.cos(i), 2.2, (g, e)[i % 2]) for i in range(6)) + "".join(circle(-28 + 11 * i, 17, 2.2, (e, g)[i % 2]) for i in range(6))
    leg = lambda x: path(f"M{x} 18h13v26c0 5 -13 5 -13 0Z", fill=d) + "".join(rect(x, 25 + 6 * i, 13, 2.6, b) for i in range(3)) + path(f"M{x} 43h13v4c0 4 -13 4 -13 0Z", fill=k)
    beast = (
        path("M-44 4C-66 6 -74 -14 -60 -26C-50 -34 -42 -24 -50 -18", stroke=c, w=8) + path("M-44 4C-66 6 -74 -14 -60 -26C-50 -34 -42 -24 -50 -18", stroke=b, w=2.4, extra=' stroke-dasharray="1 7"')
        + leg(-36) + leg(-16) + leg(8) + leg(27)
        + path("M-46 6C-52 -24 -18 -34 12 -30C34 -28 50 -14 48 6C46 30 -40 34 -46 6Z", fill=a) + dots
        + path("M30 -42C26 -56 30 -62 36 -64C40 -58 42 -52 42 -46ZM62 -46C62 -56 68 -62 74 -62C76 -54 72 -46 68 -40Z", fill=e)
        + path("M26 -24C24 -44 40 -52 54 -50C74 -48 84 -34 80 -20C76 -6 62 -4 52 -6C36 -8 28 -12 26 -24Z", fill=c)
        + at(47, -30, eye) + at(67, -31, f'<g transform="scale(.72)">{eye}</g>')
        + path("M40 -14C50 -8 66 -8 76 -16", stroke=k, w=2.2) + path("M46 -11L49 -6L52 -10L55 -5L58 -9L61 -5L64 -10L67 -6L70 -12", stroke=g, w=2.2)
        + circle(36, -17, 3.4, a)
    )
    feather = lambda p, q: petal(46, 10, p, 0) + circle(0, -33, 6, q) + circle(0, -33, 2.6, k) + "".join(circle(0, -8 - 6 * i, 1.6, g) for i in range(3))
    bird = (
        at(-10, 4, feather(e, b), -62) + at(-10, 4, feather(a, d), -92) + at(-10, 4, feather(c, b), -122)
        + path("M-14 2C-10 -14 10 -16 20 -6C26 0 18 16 2 15C-8 14 -14 10 -14 2Z", fill=d) + "".join(circle(-4 + 7 * i, 4 + (i % 2) * 4, 2, b) for i in range(3))
        + circle(20, -14, 10, d) + circle(22, -16, 5, g) + circle(23, -16, 2.6, k) + path("M29 -16L40 -12L29 -9Z", fill=b)
        + line("M16 -24L13 -32M21 -25L21 -34M26 -24L30 -31", e, 2) + "".join(circle(x, y, 2, a) for x, y in ((13, -33), (21, -35), (30, -32))) + line("M0 15L-2 24M8 15L9 24", k, 2)
    )
    stalk = line("M0 0C6 -14 -4 -26 2 -40", c, 2.6) + at(1, -12, petal(16, 5, c), 55) + at(0, -22, petal(16, 5, c), -55)
    return 300, 280, g, "".join(
        at(x + dx, y + dy, body, r, z)
        for x, y, body, r, z in (
            (88, 90, beast, 0, 1.05), (232, 222, bird, 0, 1.15), (225, 88, stalk, 0, 1.2), (226, 36, bloom(e, b, a), 0, 1.25), (262, 120, bloom(b, a, d), 0, 0.8),
            (70, 240, stalk, 0, 1.2), (72, 190, bloom(a, b, c), 0, 1.25), (118, 222, bloom(d, e, b), 0, 0.85), (22, 214, bloom(b, e, a), 0, 0.85), (150, 165, circle(0, 0, 4, e), 0, 1), (186, 140, circle(0, 0, 4, d), 0, 1), (185, 20, circle(0, 0, 4, a), 0, 1), (290, 170, circle(0, 0, 4, c), 0, 1),
        )
        for dx in (-300, 0, 300) for dy in (-280, 0, 280) if -95 < x + dx < 395 and -95 < y + dy < 375
    )


def rushnyk(g, a, b, c, d):
    """A rushnyk, the embroidered cloth: the tree of life with two birds."""
    half = [
        "..................aa", ".................aab", "................aaba", ".............a..aaab", "............aaa..aaa", ".............a....aa", "..........b....a...a", ".........bab..aaa..a",
        "..........b..aabaa.a", "...aa.....b...aaa..a", "..aaaa....bb...a...a", ".baaaa......b..b...a", "bb.aaaaa.....b.b..ba", "....aaaaaa....bb.b.a", ".....aaaaaaa...bb..a", "......aaaaaaaa..b..a",
        ".......aaaa.aaa.b.ba", "........aa...a..bb.a", "........b.b......b.a", ".......bb.bb......ba", "..a...............ba", ".aaa..a...a........a", "aabaaaaa.aaa....aaaa", ".aaa..aabaa....abbbb",
        "..a....aaa....aabaab", "........a......abbbb", "................aaaa", "....................", "bbbbbbbbbbbbbbbbbbbb", "....................", "a..aa..aa..aa..aa..a", ".aa..aa..aa..aa..aa.", "a..aa..aa..aa..aa..a", "....................", "bbbbbbbbbbbbbbbbbbbb", "....................",
    ]
    return 200, 180, g, mirrored(half, 5, {"a": a, "b": b}, cross=True)


# --- Nature


def meadow(g, a, b, c, d):
    """A summer meadow: poppies, cornflowers, camomile and ears of wheat."""
    poppy = line("M0 8C4 24 -2 34 2 52", c, 2.4) + at(1, 34, petal(20, 5, c), 60) + at(1, 42, petal(18, 5, c), -60) + "".join(at(0, 0, path("M0 0C16 -4 20 -20 8 -26C0 -30 -8 -30 -12 -24C-18 -14 -12 -2 0 0Z", fill=a), r) for r in (0, 90, 180, 270)) + circle(0, 0, 6, c) + around(10, circle(0, -9, 1.4, c))
    corn = line("M0 6C-4 20 4 30 0 50", c, 2.2) + at(0, 30, petal(22, 3.5, c), 40) + at(0, 38, petal(22, 3.5, c), -40) + around(9, path("M0 -4L-6 -20L-3 -17L0 -22L3 -17L6 -20Z", fill=d)) + circle(0, 0, 5, b)
    cam = around(12, petal(15, 3.6, d, 6)) + circle(0, 0, 7, b)
    ear = line("M0 56C2 30 0 10 0 -6", b, 2) + "".join(at(0, 20 - 8 * i, petal(13, 4, b), r) for i in range(5) for r in (-32, 32)) + at(0, -14, petal(13, 4, b)) + line("M0 -26V-38M-8 -18L-14 -32M8 -18L14 -32", b, 1.2)
    return 240, 240, g, place(240, (60, 50, poppy, -6, 1), (180, 170, poppy, 8, 1), (180, 44, corn, 8, 1), (60, 164, corn, -6, 1), (120, 96, ear, 4, 0.9), (0, 210, ear, -4, 0.9), (118, 196, cam, 0, 1), (2, 88, cam, 0, 1), (120, 20, circle(0, 0, 2.6, a), 0, 1), (28, 126, circle(0, 0, 2.6, d), 0, 1), (216, 120, circle(0, 0, 2.6, b), 0, 1))


def forest(g, a, b, c, d):
    """A Carpathian forest: spruces carved like Hutsul wood, mushrooms, ferns and acorns."""
    spruce = rect(-3, 34, 6, 14, b) + "".join(poly([(0, -44 + 18 * i), (14 + 6 * i, -14 + 18 * i), (-14 - 6 * i, -14 + 18 * i)], c if i % 2 == 0 else d) + line(f"M{-8 - 5 * i} {-18 + 18 * i}L{-4 - 2.5 * i} {-23 + 18 * i}L0 {-18 + 18 * i}L{4 + 2.5 * i} {-23 + 18 * i}L{8 + 5 * i} {-18 + 18 * i}", g, 1.8) for i in (2, 1, 0))
    mush = path("M-7 2C-6 14 -9 22 -10 26H10C9 22 6 14 7 2Z", fill=g) + line("M-7 2C-6 14 -9 22 -10 26H10C9 22 6 14 7 2Z", b, 2) + path("M-24 4C-22 -18 22 -18 24 4C14 8 -14 8 -24 4Z", fill=a) + "".join(circle(x, y, r, g) for x, y, r in ((-12, -3, 3), (0, -8, 3.4), (12, -3, 3), (-4, 2, 2), (6, 2, 2)))
    fern = line("M0 40C4 10 2 -14 -6 -36", c, 2.2) + "".join(at(3 - 0.045 * (i * 8 + 4) * i * 0.35, 30 - 9 * i, petal(19 - 1.9 * i, 3.6, c), r) for i in range(7) for r in (-62, 62)) + at(-6, -34, petal(9, 3, c), -14)
    acorn = path("M-8 -2C-9 12 -2 18 0 21C2 18 9 12 8 -2Z", fill=b) + path("M-11 -2C-11 -11 11 -11 11 -2Z", fill=a) + line("M0 -9C0 -13 3 -15 5 -15", a, 2.4) + line("M-6 -5L-2 -8M0 -4L4 -8", g, 1.4)
    return 240, 240, g, place(240, (60, 60, spruce, 0, 1), (180, 180, spruce, 0, 1), (180, 62, fern, 8, 1), (60, 182, fern, -172, 1), (122, 112, mush, 0, 1), (2, 232, mush, 0, 1), (120, 232, acorn, 20, 1), (0, 112, acorn, -20, 1))


def sea(g, a, b, c, d):
    """Under the sea: patterned fish, shells and seaweed."""
    def fish(p, q):
        return path("M-30 0C-16 -20 14 -20 30 0C14 20 -16 20 -30 0Z", fill=p) + path("M-26 0L-46 -14C-42 -4 -42 4 -46 14Z", fill=q) + path("M-6 -15C0 -24 12 -24 16 -13Z", fill=q) + circle(18, -3, 4, g) + circle(19, -3, 1.9, a) + line("M8 -12C2 -5 2 5 8 12M-2 -14C-8 -5 -8 5 -2 14M-12 -11C-17 -4 -17 4 -12 11", g, 2)
    shell = "".join(line(f"M0 16L{f(20 * math.sin(math.radians(t)))} {f(16 - 32 * math.cos(math.radians(t)))}", b, 5) for t in (-50, -30, -10, 10, 30, 50)) + path("M-7 16H7L4 22H-4Z", fill=a)
    weed = line("M0 42C-12 28 12 18 0 4C-12 -10 12 -20 0 -36", c, 3) + "".join(at(x, y, petal(13, 4, c), r) for x, y, r in ((-4, 28, -70), (5, 14, 70), (-5, -8, -70), (5, -24, 70)))
    bubble = circle(0, 0, 6, stroke=d, w=2) + circle(-12, 12, 3.4, stroke=d, w=2)
    return 240, 200, g, "".join(at(x + dx, y + dy, body, r) for x, y, body, r in ((70, 52, fish(a, b), -6), (186, 150, f'<g transform="scale(-1 1)">{fish(d, c)}</g>', 6), (180, 46, shell, 12), (64, 152, shell, -14), (124, 98, weed, 0), (4, 2, weed, 0), (118, 14, bubble, 0), (12, 104, bubble, 0), (132, 178, bubble, 0)) for dx in (-240, 0, 240) for dy in (-200, 0, 200) if -60 < x + dx < 300 and -60 < y + dy < 260)


# --- Technology, woven the same way


def circuit(g, a, b, c, d):
    """A circuit board laid out like a carpet: a chip for a medallion, traces for vines."""
    s = 220
    quarter = (
        line("M30 -18H52L74 -40V-74M30 -8H62L92 -38V-66", a, 2.6) + line("M18 -30V-52L40 -74V-96M8 -30V-62L26 -80", c, 2.6) + line("M30 6H78L94 -10", b, 2.6)
        + "".join(circle(x, y, 5, g, col, 2.6) for x, y, col in ((74, -78, a), (92, -70, a), (40, -100, c), (28, -83, c), (97, -13, b)))
    )
    chip = poly(star(4, 44, 31.1, -90), g) + rect(-27, -27, 54, 54, d) + rect(-21, -21, 42, 42, g) + "".join(rect(-24 + 9.2 * i, -33, 4, 6, a) + rect(-24 + 9.2 * i, 27, 4, 6, a) + rect(-33, -24 + 9.2 * i, 6, 4, a) + rect(27, -24 + 9.2 * i, 6, 4, a) for i in range(6)) + poly(star(8, 17, 9), b) + circle(0, 0, 4, g)
    node = poly([(0, -17), (17, 0), (0, 17), (-17, 0)], stroke=d, w=3) + poly([(0, -9), (9, 0), (0, 9), (-9, 0)], a)
    return s, s, g, place(s, (110, 110, around(4, quarter) + chip, 0, 1), (0, 0, node, 0, 1), (110, 0, circle(0, 0, 3.4, c), 0, 1), (0, 110, circle(0, 0, 3.4, c), 0, 1))


def robots(g, a, b, c, d):
    """A kilim of robots, with a border of gears and bolts."""
    bot = [
        "........a", ".......aa", "........b", "...bbbbbb", "...b.....", ".a.b..cc.", "aa.b..cc.", ".a.b.....", "...b..aaa", "...b.....", "...bbbbbb", ".......bb", ".aaaaaaaa", ".a..a....", ".a..a.ccc",
        "aa..a.c.c", "a...a.ccc", "a...a....", "bb..aaaaa", "b.b..a...", ".....a...", "....aaa..", "....bbb..", ".........",
    ]
    one = mirrored(bot, 5, {"a": a, "b": b, "c": c})
    two = mirrored(bot, 5, {"a": d, "b": c, "c": a})
    strip = "".join(rect(10 * i, 0, 10, 4, b if i % 2 else a) + rect(10 * i, 14, 10, 4, a if i % 2 else b) + rect(10 * i + 2.5, 6.5, 5, 5, c) for i in range(22))
    return 220, 170, g, at(10, 6, one) + at(120, 6, two) + at(0, 142, strip)


def orbits(g, a, b, c, d):
    """Space as an ornament: planets, their orbits and stars like snowflakes."""
    sun = circle(0, 0, 64, stroke=d, w=1.6) + circle(0, 0, 44, stroke=d, w=1.6) + around(12, petal(13, 3.4, b, 15)) + circle(0, 0, 13, b) + circle(0, 0, 6, a) + at(44, 0, circle(0, 0, 6, c)) + at(-45, 45, circle(0, 0, 9, a) + line("M-8 -2H8M-8 3H8", g, 1.8)) + at(-22, -38, circle(0, 0, 4, d))
    saturn = circle(0, 0, 17, c) + line("M-15 -6C-5 -2 5 -2 15 -6M-16 4C-5 8 5 8 16 4", g, 2) + path("M-15 7C-34 18 -30 4 -16 -3M16 -6C36 -14 32 4 14 9", stroke=a, w=3)
    flake = around(6, line("M0 0V-15M0 -9L-4 -13M0 -9L4 -13", b, 1.8))
    rocket = path("M0 -30C12 -18 12 0 9 14H-9C-12 0 -12 -18 0 -30Z", fill=d) + circle(0, -9, 5, g) + circle(0, -9, 2.6, a) + path("M-9 4L-18 18L-8 14ZM9 4L18 18L8 14Z", fill=a) + path("M-5 16L0 30L5 16Z", fill=b)
    return 240, 240, g, place(240, (120, 120, sun, 0, 1), (0, 0, saturn, -14, 1.1), (120, 4, flake, 0, 1), (4, 120, rocket, 35, 1), (56, 40, circle(0, 0, 2, a), 0, 1), (200, 206, circle(0, 0, 2.4, c), 0, 1), (204, 44, flake, 15, 0.6), (40, 204, flake, 15, 0.6))


# --- For fun


def cats(g, a, b, c, d):
    """Carpet cats: they sleep, they look, and they own the ornament."""
    def face(p, q):
        return path("M-26 -8L-24 -32L-9 -22C-3 -24 3 -24 9 -22L24 -32L26 -8C30 14 16 24 0 24C-16 24 -30 14 -26 -8Z", fill=p) + path("M-20 -20L-19 -27L-13 -22ZM20 -20L19 -27L13 -22Z", fill=q) + line("M-5 -21V-13M0 -22V-11M5 -21V-13", q, 2.6) + line("M-16 -1C-14 -5 -8 -5 -6 -1M6 -1C8 -5 14 -5 16 -1", g, 2.6) + path("M-3 6H3L0 9Z", fill=g) + line("M0 9C-1 13 -6 13 -7 11M0 9C1 13 6 13 7 11", g, 2) + line("M-18 7L-32 4M-18 11L-31 13M18 7L32 4M18 11L31 13", q, 1.6)
    loaf = path("M-40 20C-46 -8 -20 -16 2 -14C10 -14 14 -24 14 -32L24 -24C29 -26 34 -26 38 -24L46 -32C50 -14 48 0 40 8C42 14 40 20 36 20Z", fill=b) + line("M-26 -6V4M-16 -10V2M-6 -12V0", c, 3) + line("M20 -12C22 -9 26 -9 27 -12M34 -12C36 -9 40 -9 41 -12", g, 2.2) + path("M29 -7H33L31 -4Z", fill=g) + path("M-40 18C-58 18 -58 2 -48 2", stroke=b, w=6)
    yarn = circle(0, 0, 13, c) + line("M-10 -7C-2 -4 6 -4 11 -7M-13 0C-4 4 5 4 13 0M-10 7C-3 11 4 11 10 7", g, 1.8) + line("M12 5C22 12 26 2 34 8", c, 2.4)
    paw = circle(0, 4, 6, d) + "".join(circle(x, y, 2.8, d) for x, y in ((-8, -2), (-3, -7), (3, -7), (8, -2)))
    return 240, 220, g, "".join(at(x + dx, y + dy, body, r) for x, y, body, r in ((58, 56, face(a, c), 0), (178, 166, face(d, a), 0), (176, 60, loaf, 0), (62, 172, yarn, 0), (118, 112, paw, 20), (2, 2, paw, -15), (118, 4, paw, 10), (236, 112, paw, -20)) for dx in (-240, 0, 240) for dy in (-220, 0, 220) if -70 < x + dx < 310 and -70 < y + dy < 290)


def varenyky(g, a, b, c, d):
    """Varenyky with characters, cherries and a sunflower for the oil."""
    def varenyk(p, mood):
        crimps = "".join(circle(34 * math.cos(math.radians(t)), 4 - 27 * math.sin(math.radians(t)), 5.4, p) for t in range(0, 181, 15))
        return crimps + path("M-34 4C-34 -32 34 -32 34 4C34 12 -34 12 -34 4Z", fill=p) + line("M-27 1C-25 -22 25 -22 27 1", g, 1.8) + circle(-9, -5, 2.4, g) + circle(9, -5, 2.4, g) + line(mood, g, 2.2) + circle(-15, 1, 3, a) + circle(15, 1, 3, a)
    cherry = line("M-8 8C-8 -8 0 -16 8 -20C8 -8 10 0 10 8", c, 2.2) + at(8, -19, petal(16, 5, c), 70) + circle(-9, 11, 7.5, a) + circle(10, 11, 7.5, a) + circle(-11, 8, 2, g) + circle(8, 8, 2, g)
    sun = around(14, petal(12, 4, b, 9)) + circle(0, 0, 10, d) + around(6, circle(0, -5, 1.3, g))
    return 220, 200, g, "".join(at(x + dx, y + dy, body, r) for x, y, body, r in ((56, 54, varenyk(b, "M-5 1C-2 5 2 5 5 1"), -8), (166, 152, varenyk(d, "M-4 3C-2 0 2 0 4 3"), 7), (164, 52, cherry, 8), (54, 152, cherry, -10), (110, 102, sun, 0), (0, 2, sun, 0), (110, 6, circle(0, 0, 3, a), 0), (0, 102, circle(0, 0, 3, c), 0)) for dx in (-220, 0, 220) for dy in (-200, 0, 200) if -60 < x + dx < 280 and -60 < y + dy < 260)


# --- Celebrations, by traditions few know


def malanka(g, a, b, c, d):
    """New Year: Malanka, when a masked goat walks from house to house; with a bell and a star on a pole."""
    goat = (
        path("M-14 -26C-22 -44 -38 -46 -42 -34C-36 -36 -28 -32 -24 -20ZM14 -26C22 -44 38 -46 42 -34C36 -36 28 -32 24 -20Z", fill=b) + line("M-34 -40L-30 -34M-26 -38L-23 -31M34 -40L30 -34M26 -38L23 -31", g, 2)
        + path("M-20 -18L-40 -10L-22 -6ZM20 -18L40 -10L22 -6Z", fill=c) + path("M-20 -22C-12 -32 12 -32 20 -22C24 -4 14 18 9 24H-9C-14 18 -24 -4 -20 -22Z", fill=a)
        + "".join(circle(x, -8, 6, g) + circle(x, -8, 3, d) for x in (-9, 9)) + path("M-7 12H7L0 18Z", fill=g) + "".join(at(x, 24, petal(-16, 3, b)) for x in (-6, 0, 6)) + poly([(0, -26), (4, -20), (0, -14), (-4, -20)], b) + line("M-14 2L-10 6L-14 10M14 2L10 6L14 10", b, 2)
    )
    bell = path("M-3 -16C-3 -20 3 -20 3 -16C14 -12 10 6 17 11H-17C-10 6 -14 -12 -3 -16Z", fill=b) + line("M-11 2H11", a, 2.4) + circle(0, 14, 4, a)
    starry = poly(star(8, 24, 10), c) + poly(star(8, 14, 6), b) + circle(0, 0, 4, a) + around(8, circle(0, -28, 2.4, a))
    snow = around(6, line("M0 0V-11M0 -7L-3 -10M0 -7L3 -10", d, 1.6))
    return 220, 220, g, place(220, (110, 112, goat, 0, 1), (0, 0, starry, 0, 1), (110, 4, bell, 0, 1), (2, 112, bell, 0, 1), (56, 54, snow, 0, 1), (166, 166, snow, 0, 1), (166, 54, snow, 15, 1), (54, 168, snow, 15, 1))


def pavuk(g, a, b, c, d):
    """Christmas: the pavuk of straw, and the spider who covered a poor widow's tree with webs that turned to silver and gold."""
    web = around(8, line("M0 0V-62", d, 1.4)) + "".join(path("".join(("M" if i == 0 else "Q" + f"{f(r * 0.8 * math.sin(math.radians(45 * i - 22.5)))} {f(-r * 0.8 * math.cos(math.radians(45 * i - 22.5)))} ") + f"{f(r * math.sin(math.radians(45 * i)))} {f(-r * math.cos(math.radians(45 * i)))}" for i in range(9)), stroke=d, w=1.4) for r in (16, 31, 46, 60))
    spider = line("M-5 -2C-14 -10 -16 -2 -20 4M5 -2C14 -10 16 -2 20 4M-5 2C-12 0 -15 8 -16 14M5 2C12 0 15 8 16 14M-5 -5C-10 -14 -16 -12 -20 -9M5 -5C10 -14 16 -12 20 -9", a, 2) + circle(0, 4, 9, a) + circle(0, -7, 5.4, a) + poly([(0, -1), (4, 4), (0, 10), (-4, 4)], b) + circle(-2, -8, 1.2, g) + circle(2, -8, 1.2, g)
    octa = poly([(0, -24), (14, 0), (0, 24), (-14, 0)], stroke=b, w=2.6) + line("M-14 0L0 5L14 0M0 -24L0 5L0 24", b, 2) + circle(0, 30, 4, a) + circle(-16, 0, 3, c) + circle(16, 0, 3, c)
    straw = line("M0 -40V-26", b, 1.6) + octa + at(-17, 12, f'<g transform="scale(.45)">{octa}</g>') + at(17, 12, f'<g transform="scale(.45)">{octa}</g>')
    return 220, 240, g, "".join(at(x + dx, y + dy, body) for x, y, body in ((110, 120, web + spider), (0, 4, straw), (110, 14, poly(star(8, 9, 3.6), c)), (0, 120, poly(star(8, 11, 4), b))) for dx in (-220, 0, 220) for dy in (-240, 0, 240) if -64 < x + dx < 284 and -64 < y + dy < 304)


def pysanka(g, a, b, c, d):
    """Easter: pysanky, eggs written with wax, each with its own signs: the deer, the sun, the endless wave."""
    shape = "M0 -40C18 -40 30 -12 30 6C30 26 16 38 0 38C-16 38 -30 26 -30 6C-30 -12 -18 -40 0 -40Z"
    def egg(p, inside):
        return path(shape, fill=p) + inside + path(shape, stroke=p, w=2.4)
    tri = lambda y, n, w, h, col, up=1: "".join(poly([(x * w, y), (x * w + w / 2, y - h * up), (x * w + w, y)], col) for x in [i - n / 2 for i in range(n)])
    one = egg(a, rect(-28, -11, 56, 2.4, g) + rect(-30, 21, 60, 2.4, g) + tri(-12, 5, 8.6, 9, b) + tri(24, 5, 9, 8, b, -1) + poly(star(8, 14, 6), g) .join(('<g transform="translate(0 6)">', "</g>")) + at(0, 6, poly(star(8, 7, 3), a)) + "".join(circle(x, 6, 2.6, b) for x in (-21, 21)) + circle(0, -30, 2.6, g))
    two = egg(c, line("M-27 -6C-22 -16 -14 -16 -13.500 -6C-13 4 -5 4 0 -6C5 -16 13 -16 13.500 -6C14 4 22 4 27 -6", g, 3) + rect(-26, -19, 52, 2.2, b) + rect(-30, 9, 60, 2.2, b) + "".join(at(x, 22, petal(11, 3.4, b) + petal(-9, 3.4, b)) for x in (-18, -9, 0, 9, 18)) + tri(-21, 3, 9, 9, g) + circle(0, -31, 2, b))
    deer = line("M-13 12V2C-13 -3 9 -3 10 2V12M-8 12V4M5 12V4", g, 3) + line("M9 1L14 -9H18M14 -9L11 -17M14 -9L18 -17M11 -13L8 -15M17 -13L20 -15", g, 2.2)
    three = egg(d, rect(-27, -16, 54, 2.4, b) + rect(-29, 18, 58, 2.4, b) + deer + tri(-18, 4, 9, 9, a) + tri(21, 5, 9, 9, a, -1) + circle(0, -31, 2.4, b))
    four = egg(b, around(8, petal(20, 5, a, 6)).join(('<g transform="translate(0 2)">', "</g>")) + at(0, 2, circle(0, 0, 6, c) + circle(0, 0, 2.6, g)) + "".join(circle(20 * math.cos(math.radians(t)), 2 + 26 * math.sin(math.radians(t)), 1.9, c) for t in range(22, 360, 45)))
    willow = line("M0 30C4 10 -4 -10 2 -30", c, 2.2) + "".join(at(x, y, petal(11, 4.6, d), r) for x, y, r in ((2, 16, 50), (1, 8, -50), (-1, -2, 50), (-1, -10, -50), (1, -20, 40), (2, -28, -10)))
    return 240, 220, g, "".join(at(x + dx, y + dy, body, r, z) for x, y, body, r, z in ((60, 56, one, -10, 1), (180, 56, two, 10, 1), (60, 166, three, 8, 1), (180, 166, four, -8, 1), (120, 108, willow, 12, 0.9), (0, 2, willow, -14, 0.9), (120, 4, circle(0, 0, 3, a), 0, 1), (0, 110, circle(0, 0, 3, a), 0, 1)) for dx in (-240, 0, 240) for dy in (-220, 0, 220) if -50 < x + dx < 290 and -50 < y + dy < 270)


def kupala(g, a, b, c, d):
    """Ivana Kupala: wreaths with candles go down the river, a fire to jump over, and the fern that flowers for one night."""
    wreath = circle(0, 0, 24, stroke=c, w=5) + "".join(at(24 * math.sin(math.radians(t)), -24 * math.cos(math.radians(t)), petal(12, 4, c), t + 60) for t in range(20, 380, 40)) + "".join(at(24 * math.sin(math.radians(t)), -24 * math.cos(math.radians(t)), around(6, circle(0, -4.6, 3, a if t % 120 == 0 else d)) + circle(0, 0, 2.8, b)) for t in range(0, 360, 60)) + rect(-3.5, -6, 7, 13, b) + at(0, -6, petal(11, 4.4, a))
    ripple = line("M-34 0C-25 -7 -17 -7 -8 0C0 7 8 7 17 0C24 -6 30 -6 34 -3", d, 2.2)
    fire = path("M0 20C-20 20 -22 2 -12 -8C-12 0 -7 1 -6 -3C-8 -14 0 -24 4 -30C4 -18 20 -12 18 4C17 14 10 20 0 20Z", fill=a) + path("M1 18C-9 18 -10 8 -4 1C-3 6 1 5 1 0C6 4 11 8 9 13C8 16 5 18 1 18Z", fill=b) + line("M-20 26L20 18M-20 18L20 26", c, 4)
    frond = lambda: line("M0 0C2 -14 0 -26 -4 -36", c, 2) + "".join(at(1 - i * 0.6, -6 - 7 * i, petal(12 - 1.6 * i, 3, c), r) for i in range(5) for r in (-60, 60))
    fern = "".join(at(0, 18, frond(), r) for r in (-64, -30, 30, 64)) + at(0, -4, around(6, petal(13, 4.4, b, 2)) + circle(0, 0, 3.6, a) + around(6, line("M0 -18V-23", b, 1.8), 30))
    fly = circle(0, 0, 3, b) + circle(0, 0, 6.5, stroke=b, w=1)
    return 240, 240, g, place(240, (60, 62, wreath, 0, 1), (180, 180, wreath, 20, 1), (178, 64, fern, 0, 1), (60, 184, fire, 0, 1.15), (120, 122, ripple, 0, 1), (0, 122, ripple, 0, 1), (120, 2, ripple, 0, 1), (0, 2, ripple, 0, 1), (120, 62, fly, 0, 1), (118, 186, fly, 0, 1), (4, 62, fly, 0, 0.7), (236, 186, fly, 0, 0.7))


def nyva(g, a, b, c, d):
    """Ukraine's Independence Day: wheat under the sky, a stork on its way home, and swallows."""
    ear = line("M0 50C2 26 0 10 0 -4", b, 2.4) + "".join(at(0, 16 - 8 * i, petal(14, 4.6, b if i % 2 else d), r) for i in range(5) for r in (-32, 32)) + at(0, -18, petal(14, 4.6, b)) + line("M0 -30V-42M-9 -22L-15 -37M9 -22L15 -37", b, 1.3)
    sheaf = at(-9, 0, ear, -14) + at(9, 0, ear, 14) + ear + rect(-12, 25, 24, 6, a) + "".join(poly([(-9 + 6 * i, 25.5), (-6 + 6 * i, 28), (-9 + 6 * i, 30.5), (-12 + 6 * i, 28)], g) for i in range(4))
    stork = path("M-34 6C-20 -4 4 -6 18 0C30 -14 34 -26 30 -34C26 -40 18 -38 18 -32C18 -18 8 -12 -6 -12C-22 -12 -32 -4 -34 6Z", fill=c) + path("M-34 6C-26 0 -14 -2 -6 0C-10 8 -22 12 -34 6Z", fill=a) + path("M19 -36L-2 -30L19 -30Z", fill=d) + circle(23, -33, 1.8, g) + line("M6 0L2 26M12 0L14 26M2 26H-4M14 26H8", d, 2.4)
    swallow = path("M0 0C-10 -8 -22 -8 -30 -2C-18 -2 -10 2 -4 8L-10 20L0 11L10 20L4 8C10 2 18 -2 30 -2C22 -8 10 -8 0 0Z", fill=a)
    return 240, 240, g, place(240, (62, 66, sheaf, 0, 1), (182, 186, sheaf, 0, 1), (182, 72, stork, 0, 1.1), (64, 190, swallow, -14, 1), (122, 128, swallow, 16, 0.75), (2, 8, swallow, -8, 0.75), (124, 20, circle(0, 0, 3, b), 0, 1), (2, 128, circle(0, 0, 3, b), 0, 1))


def nowruz(g, a, b, c, d):
    """Nowruz, the new year of spring: a goldfish in its bowl, sprouted wheat tied with a ribbon, hyacinths."""
    fish = path("M-13 0C-5 -9 8 -9 14 0C8 9 -5 9 -13 0ZM-11 0L-22 -8C-20 -3 -20 3 -22 8Z", fill=a) + circle(8, -2, 1.6, g)
    bowl = path("M-22 -22C-38 -8 -34 24 -12 28H12C34 24 38 -8 22 -22Z", fill=d) + line("M-25 -22H25", c, 3) + line("M-29 -6C-20 -11 -12 -1 -2 -6C8 -11 18 -1 29 -6", g, 2) + at(0, 9, fish)
    sprouts = "".join(line(f"M{x} 6C{x + k} -8 {x + k} -18 {x + 2 * k} {-26 - (x * x) % 7}", c, 2.6) for x, k in zip(range(-20, 21, 4), (-3, -2, -2, -1, 0, 0, 1, 1, 2, 2, 3))) + path("M-26 6H26C24 20 16 24 0 24C-16 24 -24 20 -26 6Z", fill=b) + rect(-22, -4, 44, 5, a) + path("M0 -2L-11 -9V5ZM0 -2L11 -9V5Z", fill=a)
    hyac = line("M0 40C2 24 0 10 0 0", c, 2.6) + at(0, 38, petal(40, 6, c), -24) + at(0, 38, petal(36, 6, c), 24) + "".join(at(x, y, around(5, petal(7, 2.8, a if (x + y) % 2 else b)) + circle(0, 0, 1.6, g)) for x, y in ((-7, 4), (7, 3), (0, -4), (-8, -11), (8, -12), (0, -19), (-5, -26), (5, -27), (0, -34)))
    apple = circle(-5, 0, 10, a) + circle(5, 0, 10, a) + line("M0 -8C0 -14 3 -17 5 -18", c, 2.2) + at(3, -14, petal(11, 4, c), 80) + circle(-8, -3, 2.4, g)
    return 240, 240, g, place(240, (62, 62, bowl, 0, 1), (182, 182, bowl, 0, 1), (182, 58, sprouts, 0, 1), (60, 184, hyac, 0, 1), (122, 122, apple, 0, 1), (0, 2, apple, 0, 1), (122, 6, poly(star(8, 10, 4), b), 0, 1), (2, 122, poly(star(8, 10, 4), b), 0, 1))


def samhain(g, a, b, c, d):
    """Halloween as it began: Samhain, with lanterns carved of turnips, ravens, rowan and a Celtic knot."""
    turnip = path("M-27 -6C-26 -24 26 -24 27 -6C28 12 10 22 3 30L0 40L-3 30C-10 22 -28 12 -27 -6Z", fill=a) + path("M-27 -6C-26 -24 26 -24 27 -6C27 -2 26 1 25 4C14 -2 -14 -2 -25 4C-26 1 -27 -2 -27 -6Z", fill=d) + path("M-16 -4L-5 0L-15 5ZM16 -4L5 0L15 5Z", fill=b) + path("M-13 11L-8 14L-4 11L0 14L4 11L8 14L13 11C10 20 -10 20 -13 11Z", fill=b) + "".join(at(x, -18, petal(20, 4, c), r) for x, r in ((-4, -22), (0, 2), (4, 24)))
    raven = path("M-36 12C-20 8 -18 -12 0 -16C6 -24 18 -24 22 -16L34 -13L22 -10C22 6 6 16 -10 14L-20 22L-18 12Z", fill=d) + circle(17, -16, 2, b) + path("M-12 8C-8 -2 2 -8 10 -6C8 4 -2 10 -12 8Z", fill=g) + line("M-2 14V24M6 12V24", d, 2)
    knot = "".join(at(0, 0, path("M0 -4C-14 -12 -12 -28 0 -28C12 -28 14 -12 0 -4", stroke=c, w=4.5), r) for r in (0, 120, 240)) + circle(0, 0, 14, stroke=b, w=2.6)
    rowan = line("M0 -18C2 -8 0 0 0 4", c, 2) + "".join(circle(x, y, 4, b) + circle(x, y + 1, 1.1, a) for x, y in ((-7, 4), (0, 2), (7, 4), (-4, 11), (4, 11), (0, 18))) + at(0, -12, petal(14, 4, c), 70) + at(0, -12, petal(14, 4, c), -70)
    return 240, 240, g, place(240, (62, 60, turnip, -6, 1), (182, 180, turnip, 6, 1), (182, 62, raven, 0, 1.05), (60, 184, knot, 0, 1), (122, 122, rowan, 0, 1), (2, 2, rowan, 0, 1))


def papel(g, a, b, c, d):
    """Día de Muertos: papel picado, the cut paper over the streets, with marigolds to show the way home."""
    def flag(p, cut):
        edge = "M-44 -34H44V26" + "".join(f"L{44 - 11 * i - 5.5} 36L{44 - 11 * (i + 1)} 26" for i in range(8)) + "Z"
        return path(edge, fill=p) + cut + "".join(circle(-38.5 + 11 * i, -27, 2.4, g) for i in range(8)) + "".join(circle(-38.5 + 11 * i, 22, 2.4, g) for i in range(8))
    skull = path("M-17 -4C-17 -24 17 -24 17 -4C17 2 13 5 11 7V14H-11V7C-13 5 -17 2 -17 -4Z", fill=g)
    face = lambda p: skull + at(-7, -4, around(6, circle(0, -3.4, 2.2, p)) + circle(0, 0, 2, p)) + at(7, -4, around(6, circle(0, -3.4, 2.2, p)) + circle(0, 0, 2, p)) + path("M0 1L3 6H-3Z", fill=p) + line("M-7 10H7M-4 8V13M0 8V13M4 8V13", p, 1.4) + "".join(at(x, 0, petal(13, 3.6, g), r) for x, r in ((-28, 0), (28, 0), (-28, 180), (28, 180), (-28, 90), (28, 90), (-28, 270), (28, 270)))
    dove = path("M-20 4C-8 4 -6 -8 -12 -18C2 -14 6 -6 8 -4C14 -8 20 -6 22 -2L27 0L21 3C16 12 2 14 -6 10L-18 14Z", fill=g) + "".join(at(x, 0, around(4, petal(9, 3, g, 2), 45)) for x in (-32, 34))
    mari = around(12, petal(10, 4, b, 9)) + around(10, petal(8, 3.6, c if c != b else b, 4), 18) + circle(0, 0, 5, b)
    string = line("M0 26H220M0 136H220", d, 2)
    return 220, 220, g, string + "".join(at(x + dx, y + dy, body) for x, y, body in ((55, 60, flag(a, face(a))), (165, 60, flag(d, dove)), (0, 170, flag(c, dove)), (110, 170, flag(b, face(b))), (110, 104, mari), (0, 104, mari), (55, 214, mari), (165, 214, mari)) for dx in (-220, 0, 220) for dy in (-220, 0, 220) if -50 < x + dx < 270 and -50 < y + dy < 270)


def jianzhi(g, a, b, c, d):
    """Lunar New Year: jianzhi, flowers cut from paper for the windows, with fish for plenty."""
    bloom = circle(0, 0, 48, a) + circle(0, 0, 43, stroke=g, w=1.8) + around(8, petal(21, 7, g, 19) + petal(13, 3.4, a, 23)) + around(8, path("M0 -38L-4 -43H4Z", fill=g), 22.5) + around(8, petal(11, 3.2, g, 24), 22.5) + circle(0, 0, 15, g) + around(6, petal(11, 4, a, 2)) + circle(0, 0, 2.4, g)
    fish = path("M-26 2C-16 -18 14 -18 26 -2C14 16 -14 18 -26 2Z", fill=b) + path("M-24 2C-36 -14 -44 -10 -46 -16C-46 -2 -42 2 -46 20C-38 16 -32 12 -24 2Z", fill=b) + circle(17, -4, 3, g) + "".join(line(f"M{x} -9C{x - 6} -3 {x - 6} 5 {x} 10", g, 2) for x in (8, -1, -10)) + line("M-42 -8L-32 0M-42 12L-32 4", g, 1.8)
    plum = around(5, circle(0, -6, 5.4, c)) + circle(0, 0, 3.4, g) + around(5, circle(0, -5, 1, g), 36)
    knot = poly([(0, -14), (14, 0), (0, 14), (-14, 0)], stroke=a, w=3) + line("M-7 -7L7 7M7 -7L-7 7", a, 2.4) + line("M0 14V30M-3 20V32M3 20V32", b, 2) + line("M0 -14V-22", a, 2)
    return 220, 220, g, place(220, (110, 110, bloom, 0, 1), (0, 0, bloom, 22.5, 0.72), (110, 4, fish, 0, 0.9), (2, 110, knot, 0, 1.1), (58, 30, plum, 0, 1), (166, 190, plum, 20, 1), (164, 28, plum, 10, 0.8), (52, 192, plum, 30, 0.8))


def korovai(g, a, b, c, d):
    """Birthday: korovai, the festive bread with braids, birds and viburnum, and candles of beeswax."""
    bird = path("M-9 3C-3 5 4 4 7 -2L11 -4L7 -6C3 -9 -2 -5 -3 -1C-6 -2 -9 0 -9 3Z", fill=g)
    bread = (
        path("M-44 14C-46 -22 46 -22 44 14C44 24 -44 24 -44 14Z", fill=b) + "".join(path(f"M{x} 15C{x + 2} 7 {x + 9} 7 {x + 11} 15C{x + 9} 23 {x + 2} 23 {x} 15Z", fill=a if i % 2 else d) for i, x in enumerate(range(-44, 40, 11)))
        + at(-17, -2, bird) + at(17, -2, f'<g transform="scale(-1 1)">{bird}</g>') + around(7, petal(6, 2.6, a, 2)).join(('<g transform="translate(0 -4)">', "</g>")) + at(0, -4, circle(0, 0, 2.6, g))
        + "".join(at(x, -13, petal(15, 4.4, c), t) for x, t in ((-10, -38), (-4, -12), (4, 12), (10, 38))) + "".join(circle(x, y, 2.8, a) for x, y in ((-14, -25), (14, -25), (0, -29)))
    )
    candle = rect(-5, -8, 10, 30, d) + line("M-5 2L5 -3M-5 10L5 5M-5 18L5 13", g, 2) + at(0, -9, petal(16, 5.6, b)) + at(0, -10, petal(8, 2.6, a)) + around(5, line("M0 -28V-33", b, 1.8), -72)
    ribbon = line("M-22 0C-15 -12 -8 12 0 0C8 -12 15 12 22 0", a, 3)
    knot = around(4, petal(13, 5, c, 3)) + around(4, petal(7, 2, g, 6)) + circle(0, 0, 4, a)
    return 240, 220, g, "".join(at(x + dx, y + dy, body, r) for x, y, body, r in ((60, 60, bread, 0), (180, 170, bread, 0), (180, 58, candle, 0), (60, 168, candle, 0), (120, 112, ribbon, -20), (0, 112, ribbon, 20), (120, 4, knot, 0), (0, 2, knot, 45), (118, 62, circle(0, 0, 3, a), 0), (122, 170, circle(0, 0, 3, c), 0), (236, 60, circle(0, 0, 3, d), 0), (4, 168, circle(0, 0, 3, b), 0)) for dx in (-240, 0, 240) for dy in (-220, 0, 220) if -60 < x + dx < 300 and -60 < y + dy < 280)


def kolam(g, a, b, c, d):
    """Diwali: kolam, drawn with rice flour around dots in front of the door, and clay lamps."""
    s, out = 200, []
    u = 25
    for i in range(8):
        for j in range(8):
            out.append(circle(u / 2 + i * u, u / 2 + j * u, 2.2, d))
    loop = lambda col: "".join(path("M-25 -50C-50 -50 -50 -25 -25 -25C0 -25 0 -50 25 -50C50 -50 50 -25 25 -25C0 -25 0 -50 -25 -50Z", stroke=col, w=2.6) for _ in (0,))
    weave = around(4, loop(a)) + around(4, path("M0 -25C14 -12 14 12 0 25", stroke=c, w=2.6)) + circle(0, 0, 50 * 1.28, stroke=c, w=1.6)
    lotus = around(8, petal(20, 6, a, 6)) + around(8, petal(12, 2.6, g, 9)) + circle(0, 0, 5, b)
    lamp = path("M-20 -2C-18 14 18 14 20 -2C12 2 -12 2 -20 -2Z", fill=a) + line("M-13 4L-9 8L-5 4L0 8L5 4L9 8L13 4", g, 1.8) + at(0, -2, petal(17, 6, b)) + at(0, -3, petal(8, 2.8, a)) + around(5, line("M0 -23V-28", b, 2), -72)
    lamp = lamp
    return s, s, g, "".join(out) + place(s, (100, 100, weave, 0, 1), (100, 100, around(4, petal(10, 4, b, 2)), 45, 1), (0, 0, lotus, 0, 1.1), (100, 4, lamp, 0, 1), (0, 104, lamp, 0, 1))


# name: (drawing, light colours, dark colours)
ORNAMENTS = {
    "petrykivka": (petrykivka, ("#f8f2e6", "#e39a8f", "#efcd86", "#a9c7a3", "#a3bde0"), ("#1c1d1b", "#84323a", "#77591f", "#305238", "#2e4a78")),
    "pryimachenko": (pryimachenko, ("#f3f1e2", "#9fc0e6", "#f2cf7c", "#efa3b4", "#a9d0a4", "#f0b08a", "#8d93a8"), ("#16202a", "#2c5488", "#7d5e1e", "#85344f", "#2f5f3c", "#7d4526", "#8a90a3")),
    "rushnyk": (rushnyk, ("#faf6f0", "#dd8f8c", "#9da0a8", "#dd8f8c", "#dd8f8c"), ("#1d1b1e", "#7f2f35", "#55565f", "#7f2f35", "#7f2f35")),
    "meadow": (meadow, ("#f3f4e4", "#eba39a", "#edcf8b", "#a8c8a0", "#a9bfe6"), ("#161d18", "#80333a", "#73571f", "#2f553a", "#30487d")),
    "forest": (forest, ("#eff2e6", "#e2a48f", "#d9bd94", "#a3c4a5", "#bbd2ab"), ("#141c18", "#77382c", "#65502f", "#28503a", "#3b5a36")),
    "sea": (sea, ("#e8f3f3", "#eeae9b", "#edd09a", "#9fcdbd", "#a2c6e2"), ("#101c22", "#7c3f31", "#6b5426", "#1f5750", "#28527a")),
    "circuit": (circuit, ("#edf3ee", "#93c5b4", "#edc98c", "#a9bfe0", "#c3cfd6"), ("#101c1a", "#1f6152", "#6f5320", "#2c4678", "#35454d")),
    "robots": (robots, ("#f1f0ec", "#9fbede", "#a9afb9", "#efb98c", "#a8cdb4"), ("#17191d", "#2d5180", "#4a505c", "#7a4a22", "#2d5b45")),
    "orbits": (orbits, ("#efeef7", "#e5a3b4", "#eecb8a", "#a5bde6", "#bdb8dd"), ("#14142a", "#7d3350", "#735620", "#2d4a86", "#443f75")),
    "cats": (cats, ("#f7f0e6", "#e9b48f", "#b9bcc6", "#dda09f", "#a9c3cf"), ("#1d1a1c", "#74462a", "#4b4e5a", "#74353c", "#2f4f5e")),
    "varenyky": (varenyky, ("#f2f0e4", "#e39a98", "#eccf96", "#a9c8a0", "#c9bda6"), ("#1b1c18", "#7d3038", "#6e5526", "#30543a", "#514a3a")),
    "malanka": (malanka, ("#f4ecea", "#df9c92", "#ebc789", "#a9bfe0", "#b6cfd6"), ("#1c171d", "#7f3330", "#73571f", "#2d4779", "#37515c")),
    "pavuk": (pavuk, ("#eef1f4", "#c99a8f", "#e6c583", "#dd9f9f", "#c0cad6"), ("#141a24", "#7a4a3c", "#77591f", "#7a3238", "#3a4659")),
    "pysanka": (pysanka, ("#f6f1e4", "#e0968a", "#eecb80", "#9dc3a4", "#9fb8dc"), ("#1b1b1c", "#83332f", "#7a5a1c", "#2b573c", "#2d4a7c")),
    "kupala": (kupala, ("#ecf1ec", "#eda488", "#eecb7e", "#9dc4a4", "#a6c2e2"), ("#0f1a20", "#85401f", "#80601d", "#235340", "#294b7a")),
    "korovai": (korovai, ("#f8f1e6", "#e59a90", "#ecca86", "#a9c8a0", "#d9aebd"), ("#1d191a", "#83333a", "#77591f", "#30543a", "#643a52")),
    "nyva": (nyva, ("#edf3fa", "#9dbde8", "#f0cd72", "#c5cfdb", "#e6b384"), ("#111b2c", "#2c569c", "#85651a", "#46536b", "#7a4b22")),
    "nowruz": (nowruz, ("#f2f5ec", "#ec9f8e", "#efcb85", "#a2c99c", "#b3d2e0"), ("#141d1a", "#853a29", "#76591f", "#2c5a36", "#274d61")),
    "samhain": (samhain, ("#f3eeea", "#cdb0c9", "#eeb878", "#a9c19c", "#b3b0c2"), ("#17151d", "#583c60", "#85521a", "#34523a", "#423f58")),
    "papel": (papel, ("#faf0e8", "#eba0b8", "#f0bd78", "#a6d0bd", "#aebfe8"), ("#1f171e", "#85305a", "#80541a", "#22594c", "#34468a")),
    "jianzhi": (jianzhi, ("#f9ece6", "#e59c92", "#ecc887", "#edb5b5", "#e59c92"), ("#221516", "#8a2f30", "#7a5a20", "#743a40", "#8a2f30")),
    "kolam": (kolam, ("#f6efe9", "#e5a283", "#f0c676", "#c0aede", "#d5c5b8"), ("#1e161f", "#85432b", "#82601c", "#4b3a7a", "#54454c")),
    "bukhara": (bukhara, ("#f5e3dc", "#cf8f86", "#dfa79c", "#e8c592", "#a7b3c9"), ("#2a1517", "#7d3438", "#5f262b", "#7a5a2b", "#2e3d5a")),
    "persian": (persian, ("#f6ebe0", "#dfa59b", "#a9bcd0", "#c3cdb0", "#edcf9f"), ("#241a1b", "#6b3236", "#2f4560", "#3f4c38", "#6f5530")),
    "kilim": (kilim, ("#f7ecdd", "#e0a693", "#a8bfc4", "#e9c98f", "#c9b3c4"), ("#231b19", "#6d3a2e", "#2c4a50", "#6b5228", "#4d3b4c")),
    "zellige": (zellige, ("#f3f1e9", "#9ccbc6", "#a9bfe0", "#eccf97", "#dfa992"), ("#15201f", "#1f5552", "#2b426e", "#66511f", "#66392a")),
    "suzani": (suzani, ("#f8efe4", "#e39a93", "#efc08c", "#b2c8a8", "#d7a5c0"), ("#231a1c", "#78303a", "#714a25", "#36503a", "#5c3350")),
    "vyshyvanka": (vyshyvanka, ("#f9f5ee", "#dd8f8c", "#9da0a8", "#e7bcb6", "#dd8f8c"), ("#1d1b1e", "#7f2f35", "#55565f", "#4c2a2f", "#7f2f35")),
    "jali": (jali, ("#f6eee6", "#dcb49c", "#e8abae", "#e5cfbb", "#a9cabb"), ("#211c1a", "#5f4232", "#6a343d", "#43352c", "#2f5447")),
    "seigaiha": (seigaiha, ("#edf3f4", "#a3c4d6", "#bcd6de", "#c6d2e6", "#d9e6ea"), ("#121b23", "#28506a", "#1f3d50", "#2b3e5f", "#1a2f3d")),
    "azulejo": (azulejo, ("#f4f6f8", "#9fb9e0", "#b9cdea", "#f0d79c", "#dfe5ec"), ("#131a26", "#2f4f8a", "#27406c", "#6b5522", "#202a3b")),
    "kente": (kente, ("#f8f0dc", "#edc77c", "#e5a18d", "#a5c8a2", "#b9b2a6"), ("#1f1c14", "#6f5518", "#74321f", "#2b5132", "#3b382f")),
    "andes": (andes, ("#f6ede8", "#e29c9f", "#b3b2d8", "#eebf84", "#a4cdc4"), ("#211a20", "#77304a", "#3c3a70", "#74491d", "#1f5450")),
}


def svg(name, dark):
    draw, *colors = ORNAMENTS[name]
    w, h, ground, body = draw(*colors[dark])
    return (w, h), (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{f(w)}" height="{f(h)}" viewBox="0 0 {f(w)} {f(h)}">'
        f'<rect width="{f(w)}" height="{f(h)}" fill="{ground}"/>{body}</svg>'
    )


# What the apps offer, in this order: (group, [(name, title, where it comes from)]).
CATALOGUE = [
    ("Ukraine", [
        ("petrykivka", "Petrykivka", "Flowers of brush strokes, from the village of Petrykivka"),
        ("pryimachenko", "Pryimachenko", "A beast and a bird in the spirit of Maria Pryimachenko"),
        ("vyshyvanka", "Vyshyvanka", "The embroidered shirt, in cross-stitch"),
        ("rushnyk", "Rushnyk", "The tree of life with two birds, on an embroidered cloth"),
    ]),
    ("Carpets", [
        ("bukhara", "Bukhara", "The octagons of a Turkmen carpet"),
        ("persian", "Persian garden", "Palmettes, vines and the curved leaf, boteh"),
        ("kilim", "Kilim", "Anatolian medallions with ram's horns"),
        ("suzani", "Suzani", "Embroidered suns and pomegranates of Uzbekistan"),
    ]),
    ("Around the world", [
        ("zellige", "Zellige", "Moroccan stars of cut tiles"),
        ("jali", "Jali", "A pierced stone screen of Mughal India"),
        ("seigaiha", "Seigaiha", "The waves of a calm sea, Japan"),
        ("azulejo", "Azulejo", "Painted tiles of Portugal"),
        ("kente", "Kente", "Woven strips of Ghana"),
        ("andes", "Andes", "The stepped cross of Andean weaving"),
    ]),
    ("Nature", [
        ("meadow", "Meadow", "Poppies, cornflowers, camomile and wheat"),
        ("forest", "Forest", "Spruces, ferns, mushrooms and acorns"),
        ("sea", "Sea", "Fish, shells and seaweed"),
    ]),
    ("Technology", [
        ("circuit", "Circuit", "A circuit board laid out like a carpet"),
        ("robots", "Robots", "A woven row of robots"),
        ("orbits", "Orbits", "Planets, rockets and stars"),
    ]),
    ("For fun", [
        ("cats", "Cats", "They own the carpet"),
        ("varenyky", "Varenyky", "Dumplings with character, and cherries"),
    ]),
    ("Holidays", [
        ("korovai", "Korovai", "A birthday: the festive bread of Ukraine, and candles"),
        ("malanka", "Malanka", "New Year: the masked goat goes from house to house"),
        ("pavuk", "Christmas spider", "Christmas: the spider whose web turned to silver, and straw pavuky"),
        ("jianzhi", "Jianzhi", "Lunar New Year: flowers cut from paper for the windows"),
        ("nowruz", "Nowruz", "The new year of spring: goldfish, sprouts and hyacinths"),
        ("pysanka", "Pysanky", "Easter: eggs written with wax"),
        ("kupala", "Ivana Kupala", "Midsummer: wreaths on the river, a fire and the fern flower"),
        ("nyva", "Wheat and storks", "Ukraine's Independence Day"),
        ("kolam", "Kolam", "Diwali: rice flour drawings and clay lamps"),
        ("samhain", "Samhain", "Halloween as it began: lanterns carved of turnips"),
        ("papel", "Papel picado", "Día de Muertos: cut paper and marigolds"),
    ]),
]

if __name__ == "__main__":
    import json

    os.makedirs(OUT, exist_ok=True)
    assert sorted(n for _, items in CATALOGUE for n, *_ in items) == sorted(ORNAMENTS)
    for name in ORNAMENTS:
        for dark in (0, 1):
            size, text = svg(name, dark)
            open(f"{OUT}/{name}-{'dark' if dark else 'light'}.svg", "w").write(text)
    catalogue = [
        {"group": group, "ornaments": [{"id": n, "title": t, "about": about} for n, t, about in items]}
        for group, items in CATALOGUE
    ]
    json.dump(catalogue, open(f"{OUT}/catalogue.json", "w"), ensure_ascii=False, indent=4)
