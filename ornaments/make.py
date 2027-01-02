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


# --- Simple: quiet drawings in a tone or two.


def cosy(g, a, b, c, d):
    """Small things of an evening at home, drawn in one line."""
    w = 2.6
    cup = path("M-15 -5H11V6C11 15 5 18 -2 18C-9 18 -15 15 -15 6Z", d, a, w) + line("M11 -1C21 -3 21 11 10 9M-8 -11C-12 -16 -4 -18 -8 -24M2 -11C-2 -16 6 -18 2 -24", a, w)
    letter = path("M-19 -13H19V13H-19Z", d, a, w) + line("M-19 -12L0 3L19 -12", a, w) + path("M0 12C-8 6 -5 1 0 5C5 1 8 6 0 12Z", b)
    moon = path("M7 -18C-10 -18 -18 -4 -12 8C-6 19 10 20 17 9C4 11 -5 -4 7 -18Z", d, a, w) + at(13, -7, poly(star(4, 7, 2.4), b))
    sprig = line("M0 22C2 8 0 -4 -2 -20", a, w) + "".join(at(x, y, path("M0 0C4 -6 11 -8 17 -6C14 1 7 4 0 0Z", d, a, 2.2), r) for x, y, r in ((1, 12, -12), (1, 10, -148), (0, -1, -16), (0, -3, -146))) + at(-2, -18, path("M0 0C-5 -5 -4 -9 0 -13C4 -9 5 -5 0 0Z", b))
    house = path("M-15 -2V18H15V-2", d, a, w) + line("M-20 2L0 -18L20 2M9 -11V-19H14V-5", a, w) + path("M-4 18V9C-4 4 4 4 4 9V18Z", b)
    yarn = circle(0, 2, 15, d, a, w) + line("M-13 -5C-4 -6 6 1 10 13M-7 -11C3 -10 12 -3 15 6M-14 7C-8 7 -2 11 1 17M15 4C23 8 17 16 24 19", a, 2.2)
    bird = path("M-18 2C-10 2 -8 -12 4 -12C13 -12 14 -4 12 2C9 11 -4 14 -18 2Z", d, a, w) + line("M13 -5L19 -3L13 0M-1 11V18M5 10V17M-7 2C-2 5 4 3 5 -3", a, 2.2) + circle(6, -6, 1.8, a)
    plane = path("M-20 1L20 -15L8 15L-3 6Z", d, a, w) + line("M20 -15L-3 6L-4 16L2 10", a, 2.2)
    motifs = (cup, letter, moon, sprig, house, yarn, bird, plane)
    out = []
    for i in range(4):
        for j in range(4):
            x, y = 32 + 64 * i, 32 + 64 * j + (32 if i % 2 else 0)
            out.append((x, y, motifs[(i + 4 * (j % 2) + (2 if j > 1 else 0)) % 8], (-8, 7, 5, -6)[(i + j) % 4], 1))
            out.append((x + 32, y + (16 if i % 2 else -16) + 16, (circle(0, 0, 2.2, a), poly(star(4, 5, 1.8), b))[(i + j) % 2], 0, 1))
    return 256, 256, g, place(256, *out)


def leaves(g, a, b, c, d):
    """Climbing stems, each leaf on its own side."""
    leaf = path("M0 0C7 -13 20 -17 34 -13C28 1 13 8 0 0Z", b) + line("M0 0C10 -5 18 -9 27 -11", g, 1.8)
    def stem(x, off):
        out = []
        for i in range(-1, 5):
            y, k = i * 60 + off, 1 if i % 2 else -1
            out.append(line(f"M{x} {y}C{x + 12 * k} {y + 20} {x + 12 * k} {y + 40} {x} {y + 60}", a, 2.4))
            out.append(at(x + 9 * k, y + 32, f'<g transform="scale({k} 1)">{leaf}</g>'))
            out.append(at(x + 2 * k, y + 52, f'<g transform="scale({-k * .6} .6)">{leaf}</g>') + circle(x - 15 * k, y + 20, 3, c))
        return "".join(out)
    return 180, 120, g, stem(45, 0) + stem(135, 30)


def dunes(g, a, b, c, d):
    """Lines the wind leaves in sand."""
    w, h, n = 240, 160, 10
    out = []
    for i in range(-3, n + 3):
        ps = []
        for k in range(49):
            x = k * 5
            t = 2 * math.pi * x / w
            s = 2 * math.pi * i / n
            ps.append((x, i * h / n + 11 * math.sin(t + s) + 5 * math.sin(2 * t - s)))
        out.append(path("M" + "L".join(f"{f(x)} {f(y)}" for x, y in ps), stroke=(a, b, c, b, c)[i % 5], w=2.4))
    return w, h, g, "".join(out)


# --- More carpets


def shyrdak(g, a, b, c, d):
    """Kyrgyz felt carpet: ram's horns cut of two felts at once, so that each is the other's ground."""
    curl = "M0 -4V-27C0 -45 27 -46 27 -28C27 -16 11 -17 13 -28"
    horn = lambda col: path(curl, stroke=col, w=7) + f'<g transform="scale(-1 1)">{path(curl, stroke=col, w=7)}</g>'
    motif = lambda col, core: around(4, horn(col)) + poly([(0, -12), (12, 0), (0, 12), (-12, 0)], col) + poly([(0, -6), (6, 0), (0, 6), (-6, 0)], core)
    cells = [(0, 0, None, a, c), (1, 0, b, g, a), (1, 1, None, a, c), (0, 1, b, g, a)]
    out = "".join((rect(104 * i, 104 * j, 104, 104, ground) if ground else "") + at(104 * i + 52, 104 * j + 52, motif(col, core)) for i, j, ground, col, core in cells)
    seams = path("M0 104H208M104 0V208M0 0H208M0 0V208M208 0V208M0 208H208", stroke=d, w=4)
    return 208, 208, g, out + seams


def beniourain(g, a, b, c, d):
    """Beni Ourain rug of the Atlas mountains: diamonds knotted by eye in undyed wool."""
    w, h = 200, 240
    wob = (0, 3, -2, 2, -3, 1, 2, -1)
    zig = lambda x0, side, col, t: path("M" + "L".join(f"{f(x0 + side * (50 - abs(k % 8 - 4) * 25) + wob[k % 8] * 0.8)} {f(k * h / 8)}" for k in range(9)), stroke=col, w=t)
    out = []
    for x0 in (-100, 0, 100, 200, 300):
        k = 1 if (x0 // 100) % 2 == 0 else -1
        out.append(zig(x0, k, a, 4))
        out.append(zig(x0 + 9 * k, k, b, 2.4))
    mark = line("M-9 -9L9 9M9 -9L-9 9", a, 3.4) + "".join(circle(x, y, 2.2, b) for x, y in ((0, -13), (13, 0), (0, 13), (-13, 0)))
    dia = poly([(0, -20), (13, 1), (1, 20), (-13, -1)], stroke=b, w=3) + poly([(0, -8), (5, 0), (0, 8), (-5, 0)], c)
    return w, h, g, "".join(out) + "".join(at(x + dx, y + dy, body) for x, y, body in ((50, 60, dia), (150, 60, mark), (50, 180, mark), (150, 180, dia)) for dx in (-w, 0, w) for dy in (-h, 0, h) if -30 < x + dx < w + 30 and -30 < y + dy < h + 30)


# --- Asia


def borjgali(g, a, b, c, d):
    """Georgian borjgali, the sun with seven turning wings, among grapevine."""
    wing = path("M0 -9C15 -14 24 -27 17 -44C10 -34 -2 -30 -6 -16C-6 -12 -4 -9 0 -9Z", a) + line("M3 -15C9 -20 13 -26 14 -33", g, 1.8)
    sun = around(7, wing) + circle(0, 0, 11, b) + circle(0, 0, 5, g) + circle(0, 0, 55, stroke=b, w=2.2)
    grapes = "".join(circle(x, y, 4.8, d) for x, y in ((-10, -2), (0, -2), (10, -2), (-5, 7), (5, 7), (0, 16))) + line("M0 -8C0 -16 5 -20 11 -21", c, 2.4)
    leaf = path("M0 14C-3 6 -12 12 -18 6C-12 2 -20 -5 -15 -11C-9 -8 -7 -17 0 -21C7 -17 9 -8 15 -11C20 -5 12 2 18 6C12 12 3 6 0 14Z", c) + line("M0 12V-13M0 3L-9 -3M0 3L9 -3", g, 1.6)
    return 200, 200, g, place(200, (50, 50, sun, 0, 0.78), (150, 150, sun, 0, 0.78), (150, 42, leaf, -12, 1.05), (50, 142, leaf, 12, 1.05), (128, 70, grapes, 16, 0.85), (172, 72, grapes, -16, 0.85), (28, 170, grapes, 16, 0.85), (72, 172, grapes, -16, 0.85), (100, 100, poly(star(4, 9, 3), b), 0, 1), (0, 0, poly(star(4, 9, 3), b), 0, 1), (100, 0, circle(0, 0, 3, a), 0, 1), (0, 100, circle(0, 0, 3, a), 0, 1))


def asanoha(g, a, b, c, d):
    """Japanese asanoha: hemp leaves, sewn on children's clothes for them to grow as fast."""
    u = 52
    v = u * math.sqrt(3) / 2
    w, h = 3 * u, 2 * v
    tint, edges, spokes = [], [], []
    node = lambda i, j: (i * u + (u / 2 if j % 2 else 0), j * v)
    for j in range(-2, 5):
        for i in range(-2, 6):
            x, y = node(i, j)
            corner = [(x + u * math.cos(math.radians(60 * k)), y + u * math.sin(math.radians(60 * k))) for k in range(6)]
            mid = [((x + corner[k][0] + corner[(k + 1) % 6][0]) / 3, (y + corner[k][1] + corner[(k + 1) % 6][1]) / 3) for k in range(6)]
            # Every third leaf is a coloured one.
            kind = round((x - (u / 2 if j % 2 else 0)) / u) + (2 if j % 2 else 0)
            if kind % 3 == 0:
                tint += [poly([(x, y), mid[k - 1], corner[k], mid[k]], c if k % 2 else d) for k in range(6)]
            edges += [f"M{f(x)} {f(y)}L{f(p)} {f(q)}" for p, q in corner[:3]]
            spokes += [f"M{f(x)} {f(y)}L{f(p)} {f(q)}" for p, q in mid]
    return w, h, g, "".join(tint) + path("".join(spokes), stroke=b, w=2.2) + path("".join(edges), stroke=a, w=2.2)


def kawung(g, a, b, c, d):
    """Javanese batik kawung: the fruit of the sugar palm, cut across."""
    s = 130
    q = s / 4
    seed = path("M0 -20C12 -13 12 13 0 20C-12 13 -12 -13 0 -20Z", a) + path("M0 -13C5 -8 5 8 0 13C-5 8 -5 -8 0 -13Z", g) + line("M0 -8V8", c, 2)
    out = [at(q + 2 * q * i, q + 2 * q * j, seed, 45 if (i + j) % 2 else -45) for i in range(2) for j in range(2)]
    cross = poly(star(4, 9, 3, -90), b)
    gap = poly(star(8, 7, 3.4), d) + circle(0, 0, 1.8, g) + around(4, circle(0, -13, 1.8, b))
    return s, s, g, "".join(out) + "".join(wrapped(s, x, y, body, 16) for x, y, body in ((0, 0, cross), (2 * q, 2 * q, cross), (2 * q, 0, gap), (0, 2 * q, gap)))


def clouds(g, a, b, c, d):
    """Chinese clouds of good fortune, rolled like the head of a ruyi."""
    head = (
        path("M-34 12C-50 12 -50 -9 -33 -9C-36 -28 -9 -34 0 -18C9 -34 36 -28 33 -9C50 -9 50 12 34 12Z", d, a, 3)
        + line("M-33 3C-41 3 -41 -2 -33 -2C-24 -2 -24 -12 -18 -16C-10 -20 -4 -10 -11 -6C-15 -4 -19 -8 -15 -11", a, 2.4)
        + line("M33 3C41 3 41 -2 33 -2C24 -2 24 -12 18 -16C10 -20 4 -10 11 -6C15 -4 19 -8 15 -11", a, 2.4)
        + line("M-16 4C-8 4 -6 -2 0 -6C6 -2 8 4 16 4", b, 2.4)
    )
    tail = line("M-22 12C-14 22 4 20 16 20H46C54 20 54 29 46 29H36M0 27H22", b, 2.6)
    cloud = head + tail
    crane = line("M-12 4H12M-6 -2H18", c, 2.4)
    return 220, 180, g, "".join(at(x + dx, y + dy, body) for x, y, body in ((56, 44, cloud), (166, 134, f'<g transform="scale(-1 1)">{cloud}</g>'), (162, 42, crane), (52, 132, f'<g transform="scale(-1 1)">{crane}</g>')) for dx in (-220, 0, 220) for dy in (-180, 0, 180) if -60 < x + dx < 280 and -50 < y + dy < 230)


def bojagi(g, a, b, c, d):
    """Korean bojagi: a cloth to wrap gifts in, pieced of leftovers of silk."""
    e = g
    cells = [
        (0, 0, 70, 50, a), (70, 0, 40, 90, e), (110, 0, 80, 34, c), (190, 0, 50, 70, b),
        (0, 50, 30, 70, d), (30, 50, 40, 40, b), (110, 34, 50, 56, d), (160, 34, 30, 36, e), (160, 70, 80, 20, a),
        (30, 90, 90, 30, c), (120, 90, 46, 60, a), (166, 90, 74, 40, e),
        (0, 120, 54, 56, e), (54, 120, 66, 30, d), (166, 130, 30, 66, b), (196, 130, 44, 40, c),
        (54, 150, 42, 46, b), (96, 150, 70, 26, e), (0, 176, 54, 64, c), (54, 196, 62, 44, a), (96, 176, 20, 20, c), (116, 176, 50, 64, d),
        (166, 196, 40, 44, e), (196, 170, 44, 26, d), (206, 196, 34, 44, a),
    ]
    out = "".join(rect(x, y, w, h, col) for x, y, w, h, col in cells)
    # Each seam is folded twice, and shows as two lines.
    seam = "".join(f"M{x} {y}H{x + w}M{x} {y}V{y + h}" for x, y, w, h, _ in cells) + "M0 240H240M240 0V240"
    return 240, 240, g, out + path(seam, stroke=a, w=5) + path(seam, stroke=g, w=2.6)


def blockprint(g, a, b, c, d):
    """Jaipur block print: the buti, one small flower stamped over and over."""
    flower = around(8, path("M0 -4C7 -8 7 -16 0 -19C-7 -16 -7 -8 0 -4Z", a)) + around(8, line("M0 -8V-14", g, 1.6)) + circle(0, 0, 5, b) + circle(0, 0, 2, g)
    leaf = path("M0 0C5 -9 15 -13 24 -11C22 -2 11 5 0 0Z", c) + line("M3 -1L17 -8", g, 1.5)
    bud = path("M0 0C-7 -4 -6 -11 0 -16C6 -11 7 -4 0 0Z", b)
    buti = line("M0 -8C2 12 -4 24 2 44M0 20C-10 16 -16 8 -18 0M0 26C10 22 16 14 18 6", c, 2.2) + at(0, -18, flower) + at(-18, 0, bud, -18) + at(18, 6, bud, 18) + at(0, 36, leaf, 10) + at(0, 36, f'<g transform="scale(-1 1)">{leaf}</g>', -10)
    dots = circle(0, 0, 3, d) + around(4, circle(0, -8, 1.8, d))
    return 130, 160, g, "".join(at(x + dx, y + dy, body) for x, y, body in ((32, 38, buti), (97, 118, buti), (97, 34, dots), (32, 114, dots)) for dx in (-130, 0, 130) for dy in (-160, 0, 160) if -35 < x + dx < 165 and -50 < y + dy < 205)


def iznik(g, a, b, c, d):
    """Iznik tiles of Ottoman mosques: tulips, carnations and the long saz leaf."""
    tulip = line("M0 6C6 22 -4 36 2 54", c, 2.6) + path("M0 8C-16 6 -15 -14 -11 -28C-6 -22 -3 -18 0 -30C3 -18 6 -22 11 -28C15 -14 16 6 0 8Z", a) + path("M0 4C-6 0 -6 -12 0 -22C6 -12 6 0 0 4Z", g) + path("M0 1C-3 -2 -3 -10 0 -15C3 -10 3 -2 0 1Z", a) + at(1, 44, petal(36, 5, c), 36) + at(0, 40, petal(30, 4.5, c), -38)
    fan = "M0 4L-22 -12L-17 -14L-19 -21L-12 -20L-11 -27L-5 -23L0 -30L5 -23L11 -27L12 -20L19 -21L17 -14L22 -12Z"
    carn = line("M0 8C-6 24 4 34 0 52", c, 2.6) + path(fan, d) + line("M0 -2L-12 -12M0 -2L-5 -17M0 -2L5 -17M0 -2L12 -12", g, 1.8) + path("M-6 2C-6 12 6 12 6 2Z", c) + at(-1, 36, petal(22, 3.5, c), 44) + at(-1, 40, petal(22, 3.5, c), -44)
    saz = path("M-4 46C-24 20 -14 -20 16 -44C14 -32 22 -28 16 -20C20 -14 16 -8 12 -4C16 2 10 8 6 12C8 20 2 24 0 28C2 36 0 42 -4 46Z", b) + line("M-3 38C-10 16 -4 -10 11 -32", g, 2) + "".join(circle(x, y, 2.2, d) for x, y in ((-5, 20), (-4, 8), (-1, -4), (4, -15)))
    rose = around(6, circle(0, -8, 5.6, a)) + circle(0, 0, 6, g) + circle(0, 0, 3.6, d)
    return 220, 220, g, place(220, (50, 50, tulip, -6, 1), (160, 160, tulip, 6, 1), (160, 48, carn, 8, 1), (50, 158, carn, -8, 1), (105, 106, saz, 12, 0.95), (215, 216, saz, 12, 0.95), (106, 12, rose, 0, 1), (216, 122, rose, 0, 1))


def dongson(g, a, b, c, d):
    """Vietnamese Dong Son drum: the sun of the bronze drums, with herons flying around it."""
    heron = path("M-20 2C-10 -6 2 -6 10 -1L26 -4L12 3C4 8 -8 8 -20 2Z", b) + path("M-4 -3L-14 -18L4 -4Z", b) + line("M-20 2L-32 6M-19 4L-30 11", b, 2.2) + circle(11, 0, 1.5, g)
    dots = around(28, circle(0, -35, 1.9, c))
    combs = around(48, line("M0 -72V-78", d, 1.8))
    rings = circle(0, 0, 30, stroke=a, w=2) + circle(0, 0, 40, stroke=a, w=2) + circle(0, 0, 69, stroke=a, w=2) + circle(0, 0, 81, stroke=a, w=2)
    sun = poly(star(14, 27, 11), a) + circle(0, 0, 5, g)
    drum = sun + rings + dots + combs + around(5, f'<g transform="translate(0 -54)">{heron}</g>')
    small = poly(star(8, 15, 6), c) + circle(0, 0, 3, g) + circle(0, 0, 20, stroke=d, w=2)
    return 180, 180, g, place(180, (90, 90, drum, 0, 1), (0, 0, small, 0, 1))


def ikat(g, a, b, c, d):
    """Uzbek ikat, the cloth of clouds: threads dyed before they're woven, so that every edge is feathered."""
    w, h, step = 150, 200, 3
    out = []
    jag = lambda i: 5 * math.sin(i * 2.4) + 3 * math.sin(i * 5.1)
    def almond(cx, cy, rx, ry, col):
        for i in range(-int(rx // step), int(rx // step) + 1):
            x = i * step
            half = ry * (1 - (abs(x) / (rx + step)) ** 1.4)
            if half > 2:
                out.append((col, cx + x, cy - half - jag(i) * 0.7, cy + half + jag(i + 3) * 0.7))
    for cx, cy in ((37.5, 50), (112.5, 150)):
        for dy in (-h, 0, h):
            almond(cx, cy + dy, 31.5, 74, a)
            almond(cx, cy + dy, 21, 52, g)
            almond(cx, cy + dy, 15, 38, b)
            almond(cx, cy + dy, 6, 18, d)
    for cx, cy in ((37.5, 150), (112.5, 50)):
        for dy in (-h, 0, h):
            almond(cx, cy + dy, 9, 22, c)
    by = {}
    order = []
    for col, x, y1, y2 in out:
        if not order or order[-1][0] != col:
            order.append([col, ""])
        order[-1][1] += f"M{f(x)} {f(y1)}V{f(y2)}"
    return w, h, g, "".join(path(p, stroke=col, w=step + 0.15) for col, p in order)


# --- Europe


def celtic(g, a, b, c, d):
    """Celtic knotwork: rings that pass over and under each other, with triskeles in them."""
    s, n, r = 176, 2, 52
    u = s / n
    t = math.degrees(math.acos(u / 2 / r))
    ring = lambda x, y, col: circle(x, y, r, stroke=g, w=14) + circle(x, y, r, stroke=col, w=8.5) + circle(x, y, r, stroke=g, w=1.6)
    def arc(x, y, mid, col):
        p, q = [(x + r * math.cos(math.radians(mid + e)), y + r * math.sin(math.radians(mid + e))) for e in (-10.5, 10.5)]
        dd = f"M{f(p[0])} {f(p[1])}A{r} {r} 0 0 1 {f(q[0])} {f(q[1])}"
        cut = lambda col, w: f'<path d="{dd}" fill="none" stroke="{col}" stroke-width="{w}"/>'
        return cut(g, 14) + cut(col, 8.5) + cut(g, 1.6)
    spots = [(u / 2 + u * i, u / 2 + u * j, (a, b)[(i + j) % 2]) for i in range(-1, n + 1) for j in range(-1, n + 1)]
    out = "".join(ring(*p) for p in spots)
    # Around each ring, it goes over every second one it meets.
    out += "".join(arc(x, y, m, col) for x, y, col in spots for m in (t, 90 + t, 180 + t, 270 + t))
    tri = around(3, line("M0 0C-2 -9 5 -17 12 -12C17 -7 10 -1 7 -6", c, 3)) + circle(0, 0, 2.6, c)
    return s, s, g, out + "".join(at(x, y, tri) for x, y, _ in spots) + "".join(wrapped(s, u * i, u * j, poly(star(4, 9, 3.4), d), 12) for i in range(n) for j in range(n))


def meander(g, a, b, c, d):
    """Greek pottery: the key, running waves and laurel."""
    w, out = 192, []
    for i in range(7):
        out.append(line(f"M{32 * i - 32} 38V12H{32 * i - 8}V30H{32 * i - 22}V21H{32 * i - 16}", a, 4) + line(f"M{32 * i - 32} 38H{32 * i}", a, 4))
    out.append(rect(0, 0, w, 3.4, b) + rect(0, 47, w, 3.4, b))
    for i in range(-1, 9):
        out.append(at(24 * i, 92, path("M0 0C0 -14 8 -22 17 -20C25 -18 25 -7 17 -7C13 -7 12 -12 15 -13C8 -14 10 0 24 0Z", d)))
    out.append(rect(0, 92, w, 3.4, d))
    out.append(line(f"M0 126H{w}", c, 2.4))
    for i in range(9):
        out.append(at(24 * i, 126, petal(22, 5, c), 58) + at(24 * i, 126, petal(22, 5, c), 122) + circle(24 * i - 6, 126 + (9 if i % 2 else -9), 2.6, b))
    out.append(rect(0, 155, w, 3.4, b))
    return w, 168, g, "".join(out)


def selburose(g, a, b, c, d):
    """Norwegian knitting of Selbu: the eight-petalled rose, and rows of small stitches."""
    n, rows = 48, []
    for y in range(36):
        row = ""
        for x in range(n):
            if y < 25:
                dx, dy = abs(x % 24 - 12), abs(y - 12)
                p, q = max(dx, dy), min(dx, dy)
                ch = "a" if x < 24 else "b"
                if x >= 24 and p <= 12:
                    dx = abs(x - 36)
                    p, q = max(dx, dy), min(dx, dy)
                on = 1 <= q < p and q <= 5 and q >= p - 5
                ch = ch if on else "c" if dx + dy >= 20 and (dx + dy) % 2 == 0 else "d" if p == 0 or (q == 0 and p in (8, 10)) else "."
            else:
                v = y - 25
                ch = "a" if v in (1, 9) else "b" if v in (3, 4, 5, 6, 7) and abs((x + 3) % 6 - 3) == abs(v - 5) else "c" if v == 5 and (x + 3) % 6 == 0 else "."
            row += ch
        rows.append(row)
    # A stitch is a V.
    by = {}
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                by[ch] = by.get(ch, "") + f"M{x * 5 + 0.9} {y * 5 + 0.6}L{x * 5 + 2.5} {y * 5 + 3.9}L{x * 5 + 4.1} {y * 5 + 0.6}"
    return 240, 180, g, "".join(path(p, stroke={"a": a, "b": b, "c": c, "d": d}[k], w=2.1) for k, p in by.items())


# --- Africa, the Americas and the Pacific


def bogolan(g, a, b, c, d):
    """Malian bogolan: signs painted on cotton with river mud."""
    u = 60
    zig = "".join(line(f"M4 {y}L17 {y - 10}L30 {y}L43 {y - 10}L56 {y}", a, 4) for y in (18, 32, 46, 58))
    eye = poly([(30, 5), (55, 30), (30, 55), (5, 30)], stroke=a, w=4) + poly([(30, 18), (42, 30), (30, 42), (18, 30)], b) + circle(30, 30, 3.6, g)
    cross = "".join(line(f"M{x - 6} {y}H{x + 6}M{x} {y - 6}V{y + 6}", b, 3.6) for x, y in ((15, 15), (45, 15), (30, 30), (15, 45), (45, 45)))
    dots = "".join(circle(12 + 12 * i, 12 + 12 * j, 3, c if (i + j) % 2 else a) for i in range(4) for j in range(4))
    comb = line("M8 12H52M8 48H52", a, 4) + "".join(line(f"M{x} 18V42", b, 4) for x in (12, 21, 30, 39, 48))
    plan = ((zig, dots, eye, cross), (eye, comb, dots, zig), (cross, eye, zig, comb), (dots, zig, cross, eye))
    out = "".join(at(64 * i + 2, 64 * j + 2, plan[j][i]) for i in range(4) for j in range(4))
    return 256, 256, g, out + path("".join(f"M0 {64 * i}H256M{64 * i} 0V256" for i in range(5)), stroke=d, w=3)


def ndebele(g, a, b, c, d):
    """Ndebele house painting of South Africa: bold steps in symmetry, each with an outline."""
    e = "#8b8894" if g == "#f7f3ea" else "#75727f"
    def half(k):
        q = lambda ps, col: poly([(k * x, y) for x, y in ps], col, e, 2.6)
        return (
            q([(0, 8), (22, 8), (22, 26), (44, 26), (44, 44), (66, 44), (66, 62), (0, 62)], a)
            + q([(0, 24), (10, 24), (10, 42), (28, 42), (28, 62), (0, 62)], g) + q([(0, 42), (13, 62), (0, 62)], b)
            + q([(34, 8), (92, 8), (92, 62), (76, 62), (76, 34), (54, 34), (54, 18), (34, 18)], c)
            + q([(0, 72), (92, 72), (92, 88), (0, 88)], g) + q([(6, 72), (22, 72), (14, 88)], d) + q([(30, 72), (46, 72), (38, 88)], a) + q([(54, 72), (70, 72), (62, 88)], b) + q([(78, 72), (92, 72), (92, 79), (85.5, 88)], c)
            + q([(0, 98), (40, 98), (62, 125), (40, 152), (0, 152)], d) + q([(0, 110), (30, 110), (42, 125), (30, 140), (0, 140)], g) + q([(0, 117), (20, 125), (0, 133)], a)
            + q([(56, 98), (92, 98), (92, 125), (78, 125)], b) + q([(56, 152), (92, 152), (92, 125), (78, 125)], a)
        )
    return 184, 160, g, at(92, 0, half(1) + half(-1))


def otomi(g, a, b, c, d):
    """Otomi embroidery of Tenango, Mexico: animals and flowers, each of one thread."""
    hatch = lambda ps: line("".join(f"M{x} {y}l{u} {v}" for x, y, u, v in ps), g, 1.8)
    bird = (
        path("M-10 12C-26 8 -24 -12 -10 -14C-8 -28 8 -34 16 -24L26 -22L17 -17C18 -2 12 14 -10 12Z", a) + circle(9, -22, 2.4, g)
        + "".join(path(p, a) for p in ("M-18 4C-32 0 -46 6 -52 16C-38 18 -26 16 -14 10Z", "M-20 -2C-30 -12 -44 -14 -54 -8C-44 2 -32 4 -20 4Z", "M-18 -8C-22 -20 -34 -28 -46 -28C-42 -16 -32 -8 -18 -2Z"))
        + hatch(((-4, -10, 3, 9), (-10, -8, 3, 9), (2, -11, 3, 9), (8, -12, 2, 8), (-24, -6, -10, -7), (-26, 0, -12, -5), (-24, 9, -12, 3))) + line("M-6 12V22L-12 24M2 11V22L8 24", a, 2.6)
    )
    rabbit = (
        path("M-26 14C-32 -4 -14 -18 2 -12C2 -18 6 -22 10 -23C2 -32 0 -42 6 -46C14 -42 14 -32 14 -24C18 -34 24 -40 30 -38C32 -30 24 -24 20 -20C28 -16 32 -10 28 -4C22 0 16 0 14 2C14 8 18 10 20 16H4C4 12 2 8 -4 8C-8 8 -8 14 -4 16H-20Z", d)
        + circle(20, -12, 2.4, g) + circle(-29, 6, 5.4, d) + hatch(((-20, -4, 5, 8), (-13, -8, 5, 9), (-5, -9, 4, 8), (3, -9, 3, 8), (10, -14, 2, 7), (-22, 6, 4, 6)))
    )
    flower = line("M0 6C4 18 -4 28 0 42", c, 2.6) + around(6, petal(17, 6, b, 4)) + around(6, line("M0 -9V-15", g, 1.6)) + circle(0, 0, 4.4, b) + at(0, 32, petal(20, 5.5, c), 52) + at(0, 36, petal(20, 5.5, c), -52)
    berry = line("M0 18C-4 6 4 -4 0 -16M0 6L10 -2M0 0L-10 -7", b, 2.2) + "".join(circle(x, y, 4, b) for x, y in ((0, -18), (11, -4), (-11, -9)))
    return 240, 220, g, "".join(at(x + dx, y + dy, body) for x, y, body in ((66, 54, bird), (182, 168, f'<g transform="scale(-1 1)">{bird}</g>'), (176, 62, rabbit), (64, 176, f'<g transform="scale(-1 1)">{rabbit}</g>'), (120, 92, flower), (0, 92, flower), (122, 206, flower), (2, 206, flower), (118, 26, berry), (238, 30, berry), (116, 160, berry), (238, 158, berry)) for dx in (-240, 0, 240) for dy in (-220, 0, 220) if -60 < x + dx < 300 and -55 < y + dy < 275)


def siapo(g, a, b, c, d):
    """Samoan siapo: bark cloth painted with breadfruit leaves, nets and trochus shells."""
    u = 84
    leaf = around(4, path("M0 -4C17 -13 17 -33 0 -48C-17 -33 -17 -13 0 -4Z", a), 45) + around(4, line("M0 -10V-40M0 -18L-7 -25M0 -18L7 -25M0 -28L-6 -34M0 -28L6 -34", g, 1.8), 45) + around(4, petal(20, 4, b, 6)) + circle(0, 0, 4, b)
    tri = []
    for i in range(6):
        for j in range(6):
            x, y = -42 + 14 * i, -42 + 14 * j
            tri.append(poly([(x + 1, y + 13), (x + 7, y + 1), (x + 13, y + 13)], (c, d)[(i + j) % 2]))
    net = "".join(tri)
    frame = path(f"M0 0H{2 * u}M0 {u}H{2 * u}M0 0V{2 * u}M{u} 0V{2 * u}M{2 * u} 0V{2 * u}M0 {2 * u}H{2 * u}", stroke=b, w=3)
    return 2 * u, 2 * u, g, at(42, 42, leaf) + at(126, 126, leaf) + at(126, 42, net) + at(42, 126, net) + frame


# The size they're shown in, of the one they're drawn in: smaller for those of big blocks.
SCALE = 0.6
SMALLER = {name: 0.48 for name in ("andes", "kilim", "kente", "bukhara", "vyshyvanka", "zellige", "azulejo", "seigaiha", "shyrdak", "ndebele", "robots", "jali")}

# name: (drawing, light colours, dark colours)
ORNAMENTS = {
    "cosy": (cosy, ("#f4f2ee", "#cdc6ba", "#e3c3a6", "#cdc6ba", "#faf9f6"), ("#17191c", "#3c4149", "#5a4636", "#3c4149", "#1c1f23")),
    "leaves": (leaves, ("#f1f4ef", "#bccbb9", "#cbd8c6", "#dcc9a8", "#cbd8c6"), ("#151a18", "#31423a", "#2a3a32", "#4d432e", "#2a3a32")),
    "dunes": (dunes, ("#f4f2f0", "#d8cbbb", "#e2d9cc", "#cfd5da", "#e2d9cc"), ("#17181b", "#40382e", "#302d2b", "#2b343c", "#302d2b")),
    "shyrdak": (shyrdak, ("#f8eee2", "#dd9a8c", "#dd9a8c", "#ecc98c", "#a9b8c9"), ("#211a1a", "#74332f", "#74332f", "#6f5426", "#33455a")),
    "beniourain": (beniourain, ("#f6f2ea", "#b9b0a4", "#d2c8ba", "#dfae97", "#d2c8ba"), ("#1b1a19", "#4f4a43", "#39352f", "#6b3f2e", "#39352f")),
    "borjgali": (borjgali, ("#f6efe7", "#dd9f8d", "#ebc88c", "#abc5a0", "#c3a8cd"), ("#1e191b", "#76382e", "#70561f", "#33523a", "#4d3560")),
    "asanoha": (asanoha, ("#eff2f4", "#a9bed4", "#c5d3e0", "#dfe7ee", "#e8dfe6"), ("#13191f", "#2f4d6b", "#25394e", "#1b2a39", "#2a2433")),
    "kawung": (kawung, ("#f6eee2", "#d6ab86", "#b9a594", "#a9b6cb", "#e6c893"), ("#1f1a16", "#68452a", "#4b3e33", "#34445e", "#6b5224")),
    "clouds": (clouds, ("#eef3f4", "#a5c3cc", "#c3d5da", "#e5b8a5", "#f6f9f9"), ("#131b1f", "#2d5260", "#233c46", "#643c30", "#172227")),
    "bojagi": (bojagi, ("#f8f5f1", "#eecfcb", "#cfdcec", "#f2e2bd", "#d2e4d6"), ("#1a1a1d", "#4a2c33", "#26364d", "#453a22", "#243a31")),
    "blockprint": (blockprint, ("#faf3ea", "#df9a97", "#edc485", "#a5c3b0", "#aebcdd"), ("#1e1a1b", "#7a3138", "#70531f", "#2a5140", "#2f4272")),
    "iznik": (iznik, ("#f2f5f7", "#9db8e0", "#9ccdc9", "#a9cbb0", "#eaa394"), ("#121a25", "#2d4f8c", "#1e5655", "#28523a", "#7f362a")),
    "dongson": (dongson, ("#f4f1e6", "#c9ad7c", "#a7bda6", "#dcaf90", "#d9c9a4"), ("#1a1a15", "#63502a", "#34503f", "#68402a", "#443a24")),
    "ikat": (ikat, ("#f8efe8", "#dd96a2", "#a3b9dc", "#ecc687", "#eaaa8a"), ("#1f181c", "#7c2f45", "#2d4775", "#70551f", "#7a3b26")),
    "celtic": (celtic, ("#f1f4ec", "#a4c6a8", "#e4cb94", "#a9bcd8", "#dfab98"), ("#151c18", "#2a5439", "#69541f", "#2b4268", "#68382a")),
    "meander": (meander, ("#f8f0e6", "#dca38a", "#b6b3b8", "#b5c5a0", "#a6bdd4"), ("#1f1a18", "#78412c", "#4a484e", "#3c4f30", "#2c4964")),
    "selburose": (selburose, ("#f3f3f3", "#dd9d9f", "#a3b6d0", "#b9bdc6", "#ebc98f"), ("#191a1e", "#7a3038", "#2f4a70", "#4a4e59", "#705522")),
    "bogolan": (bogolan, ("#f5eddf", "#bda48b", "#d7ad83", "#dcc6a6", "#e6d7c0"), ("#1d1915", "#57452f", "#714924", "#3f3425", "#30281e")),
    "ndebele": (ndebele, ("#f7f3ea", "#a9c4e6", "#eda99a", "#f2d389", "#abd0b0"), ("#1a1a1e", "#2b4b80", "#7c3a30", "#735a1e", "#2a5738")),
    "otomi": (otomi, ("#fbf5ee", "#e99cae", "#f0be7d", "#a2cbb0", "#a3bbe5"), ("#1e191d", "#85304f", "#7c561d", "#265641", "#2d4a88")),
    "siapo": (siapo, ("#f6ece0", "#cf9f83", "#b7a392", "#e2c8ab", "#dab592"), ("#1f1916", "#6d402b", "#52443a", "#3a2e25", "#4d3626")),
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


# The colours the apps stand on. An ornament is only a pattern on them: its tile has no ground of its own, and what
# seems cut out of a shape has the colour of the app.
CANVAS = ("#ffffff", "#101317")


def svg(name, dark):
    draw, *colors = ORNAMENTS[name]
    w, h, _, body = draw(CANVAS[dark], *colors[dark][1:])
    k = SMALLER.get(name, SCALE)
    return (w, h), (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{round(w * k)}" height="{round(h * k)}" viewBox="0 0 {f(w)} {f(h)}" preserveAspectRatio="none">'
        f'{body}</svg>'
    )


# What the apps offer, in this order: (group, [(name, title, where it comes from)]).
CATALOGUE = [
    ("Carpets", [
        ("persian", "Persian garden", "Palmettes, vines and the curved leaf, boteh"),
        ("bukhara", "Bukhara", "The octagons of a Turkmen carpet"),
        ("kilim", "Kilim", "Anatolian medallions with ram's horns"),
        ("suzani", "Suzani", "Embroidered suns and pomegranates of Uzbekistan"),
        ("shyrdak", "Shyrdak", "Ram's horns on Kyrgyz felt"),
        ("beniourain", "Beni Ourain", "Diamonds of undyed wool from the Atlas mountains"),
    ]),
    ("Simple", [
        ("cosy", "Cosy evening", "Tea, letters, yarn and the moon"),
        ("leaves", "Leaves", "Climbing stems"),
        ("dunes", "Dunes", "Lines the wind leaves in sand"),
    ]),
    ("Asia", [
        ("seigaiha", "Seigaiha", "The waves of a calm sea, Japan"),
        ("asanoha", "Asanoha", "Hemp leaves of Japan, for children to grow as fast"),
        ("clouds", "Lucky clouds", "Clouds of good fortune, China"),
        ("bojagi", "Bojagi", "A gift cloth pieced of silk, Korea"),
        ("jali", "Jali", "A pierced stone screen of Mughal India"),
        ("blockprint", "Block print", "Small flowers stamped by hand in Jaipur, India"),
        ("dongson", "Đông Sơn", "The sun and the herons of Vietnam's bronze drums"),
        ("ikat", "Ikat", "The cloth of clouds, Uzbekistan"),
        ("kawung", "Kawung", "Palm fruit in the batik of Java"),
        ("iznik", "Iznik", "Tulips and carnations on Ottoman tiles"),
        ("borjgali", "Borjgali", "The turning sun of Georgia, and grapevine"),
    ]),
    ("Europe", [
        ("azulejo", "Azulejo", "Painted tiles of Portugal"),
        ("celtic", "Celtic knots", "Rings woven over and under, and triskeles"),
        ("meander", "Meander", "The key, waves and laurel of Greek pottery"),
        ("selburose", "Selburose", "The knitted rose of Selbu, Norway"),
    ]),
    ("Africa", [
        ("zellige", "Zellige", "Moroccan stars of cut tiles"),
        ("kente", "Kente", "Woven strips of Ghana"),
        ("bogolan", "Bogolan", "Signs painted with river mud, Mali"),
        ("ndebele", "Ndebele", "Painted houses of South Africa"),
    ]),
    ("The Americas and the Pacific", [
        ("andes", "Andes", "The stepped cross of Andean weaving"),
        ("otomi", "Otomi", "Embroidered animals of Tenango, Mexico"),
        ("siapo", "Siapo", "Bark cloth of Samoa, with breadfruit leaves"),
    ]),
    ("Ukraine", [
        ("petrykivka", "Petrykivka", "Flowers of brush strokes, from the village of Petrykivka"),
        ("pryimachenko", "Pryimachenko", "A beast and a bird in the spirit of Maria Pryimachenko"),
        ("vyshyvanka", "Vyshyvanka", "The embroidered shirt, in cross-stitch"),
        ("rushnyk", "Rushnyk", "The tree of life with two birds, on an embroidered cloth"),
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
    import hashlib, json

    os.makedirs(OUT, exist_ok=True)
    assert sorted(n for _, items in CATALOGUE for n, *_ in items) == sorted(ORNAMENTS)
    # What tells the apps that a drawing has changed.
    versions = {name: hashlib.sha256((svg(name, 0)[1] + svg(name, 1)[1]).encode()).hexdigest()[:8] for name in ORNAMENTS}
    for name in ORNAMENTS:
        for dark in (0, 1):
            size, text = svg(name, dark)
            open(f"{OUT}/{name}-{'dark' if dark else 'light'}.svg", "w").write(text)
    # Versions of the Android app before this one draw the "ground" themselves.
    catalogue = [
        {"group": group, "ornaments": [{"id": n, "title": t, "about": about, "ground": list(CANVAS), "version": versions[n]} for n, t, about in items]}
        for group, items in CATALOGUE
    ]
    json.dump(catalogue, open(f"{OUT}/catalogue.json", "w"), ensure_ascii=False, indent=4)

    # The list built into the Android app, for when it can't get the one on the web.
    kotlin = "".join(
        f'    OrnamentGroup(\n        title = "{group}",\n        ornaments = listOf(\n'
        + "".join(
            f'            Ornament("{n}", "{t}", "{about}", R.drawable.ornament_{n}_light, R.drawable.ornament_{n}_dark, '
            f'"{versions[n]}"),\n'
            for n, t, about in items
        )
        + "        ),\n    ),\n"
        for group, items in CATALOGUE
    )
    open(f"{OUT}/catalogue.kt", "w").write(kotlin)
