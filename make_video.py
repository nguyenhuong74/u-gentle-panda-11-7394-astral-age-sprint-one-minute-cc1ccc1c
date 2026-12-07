#!/usr/bin/env python3
"""Astral Age — pilot for an 80s New Age space magic fantasy series.

Builds video.mp4 (1080x1920, 60s, H.264 + AAC) and audio.wav entirely from
scratch: every visual is drawn procedurally with PIL/numpy and every sound
is synthesized with numpy. No borrowed footage, art, music, logos or
characters; no real people. Original hooded-traveller character throughout.

Run:  python3 make_video.py   (writes frames/ + audio.wav, then video.mp4)
"""
import math, os, random, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 720, 1280          # render resolution; ffmpeg upscales to 1080x1920
FPS = 12                  # rendered fps; ffmpeg duplicates to 24
DUR = 60.0                # seconds
NFRAMES = int(DUR * FPS)  # 720
OUT = os.path.dirname(os.path.abspath(__file__))
FRAMES = os.path.join(OUT, "frames")

FONT_BIG = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
FONT_MED = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_SMALL = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

def font(path, size):
    return ImageFont.truetype(path, size)

# ---------------------------------------------------------------- helpers
def vgrad(w, h, stops):
    """Vertical gradient. stops: list of (pos0..1, (r,g,b))."""
    arr = np.zeros((h, w, 3), dtype=np.float32)
    ys = np.linspace(0, 1, h)
    for ch in range(3):
        vals = np.interp(ys, [s[0] for s in stops], [s[1][ch] for s in stops])
        arr[:, :, ch] = vals[:, None]
    return Image.fromarray(arr.astype(np.uint8), "RGB")

def glow_layer(size, items):
    """items: list of (x, y, r, (r,g,b), alpha). Returns RGBA glow image."""
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for (x, y, r, col, a) in items:
        d.ellipse([x - r, y - r, x + r, y + r], fill=col + (a,))
    return layer.filter(ImageFilter.GaussianBlur(28))

def starfield(rng, n, w, h, ymax=None, bright=255):
    ymax = ymax or h
    pts = []
    for _ in range(n):
        x = rng.uniform(0, w); y = rng.uniform(0, ymax)
        r = rng.choices([0.7, 1.0, 1.3, 1.8], weights=[0.45, 0.3, 0.18, 0.07])[0]
        b = int(rng.uniform(120, bright))
        tw = rng.uniform(0, 6.28)  # twinkle phase
        pts.append((x, y, r, b, tw))
    return pts

def draw_stars(img, pts, t, twinkle=True):
    d = ImageDraw.Draw(img, "RGBA")
    for (x, y, r, b, ph) in pts:
        a = b
        if twinkle:
            a = int(b * (0.55 + 0.45 * math.sin(t * 1.6 + ph)))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, a))
    return img

def nebula(base, rng, blobs):
    """blobs: list of (x, y, rx, ry, (r,g,b), alpha). Soft coloured clouds."""
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for (x, y, rx, ry, col, a) in blobs:
        d.ellipse([x - rx, y - ry, x + rx, y + ry], fill=col + (a,))
    layer = layer.filter(ImageFilter.GaussianBlur(60))
    base.alpha_composite(layer)
    return base

def draw_text_tracked(img, cx, y, text, fnt, fill, tracking=6, alpha=255):
    """Centered text with letter tracking."""
    widths = []
    total = 0
    for ch in text:
        wch = img_text_width(fnt, ch)
        widths.append(wch); total += wch
    total += tracking * (len(text) - 1)
    x = cx - total // 2
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for ch, wch in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill + (alpha,))
        x += wch + tracking
    img.alpha_composite(layer)

def img_text_width(fnt, ch):
    return int(fnt.getlength(ch))

def ridge(img, rng, ybase, amp, col, seed_phase=0.0):
    """Jagged mountain ridge silhouette across the bottom."""
    d = ImageDraw.Draw(img, "RGBA")
    pts = [(0, H)]
    x = 0
    while x < W:
        pts.append((x, ybase + rng.uniform(-amp, amp)))
        x += rng.uniform(30, 90)
    pts.append((W, H))
    d.polygon(pts, fill=col + (255,))

def draw_traveller(img, x, y, s, cloak=(24, 16, 44), rim=(255, 190, 120),
                   staff=True, orb_col=(140, 240, 255), facing=1):
    """Original hooded traveller, drawn as a silhouette. (x, y) = ground point."""
    d = ImageDraw.Draw(img, "RGBA")
    # cloak: flared robe from shoulders to hem
    sh_w, hem_w, hgt = 26 * s, 52 * s, 150 * s
    pts = [(x - sh_w, y - hgt + 18 * s), (x + sh_w, y - hgt + 18 * s),
           (x + hem_w, y), (x - hem_w, y)]
    d.polygon(pts, fill=cloak + (255,))
    # hood: rounded head + pointed hood tip
    d.ellipse([x - 20 * s, y - hgt - 22 * s, x + 20 * s, y - hgt + 22 * s],
              fill=cloak + (255,))
    d.polygon([(x - 18 * s, y - hgt - 8 * s), (x + 4 * s, y - hgt - 40 * s),
               (x + 20 * s, y - hgt - 4 * s)], fill=cloak + (255,))
    # face shadow with two faint glowing eyes
    d.ellipse([x - 11 * s, y - hgt - 12 * s, x + 11 * s, y - hgt + 10 * s],
              fill=(6, 4, 14, 255))
    d.ellipse([x - 7 * s, y - hgt - 4 * s, x - 2 * s, y - hgt + 1 * s],
              fill=(180, 240, 255, 220))
    d.ellipse([x + 2 * s, y - hgt - 4 * s, x + 7 * s, y - hgt + 1 * s],
              fill=(180, 240, 255, 220))
    # rim light on the cloak edge
    d.line([(x + sh_w, y - hgt + 18 * s), (x + hem_w, y)], fill=rim + (200,), width=3)
    d.arc([x - 20 * s, y - hgt - 22 * s, x + 20 * s, y - hgt + 22 * s],
          start=300, end=60, fill=rim + (200,), width=3)
    if staff:
        sx = x + 34 * s * facing
        d.line([(sx, y - 8 * s), (sx, y - hgt - 52 * s)], fill=(60, 40, 20, 255), width=5)
        d.ellipse([sx - 9 * s, y - hgt - 66 * s, sx + 9 * s, y - hgt - 48 * s],
                  fill=orb_col + (255,))
    return img

def planet(img, cx, cy, r, bands, ring=True, ring_col=(255, 210, 140, 160)):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=bands[0] + (255,))
    for i, (frac, col) in enumerate(bands[1:]):
        y0 = cy - r + (2 * r) * frac
        d.ellipse([cx - r, y0, cx + r, y0 + r * 0.16], fill=col + (200,))
    # terminator shadow
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ds = ImageDraw.Draw(sh)
    ds.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(4, 4, 18, 130))
    sh = sh.filter(ImageFilter.GaussianBlur(8))
    layer.alpha_composite(sh)
    if ring:
        d.ellipse([cx - r * 1.9, cy - r * 0.34, cx + r * 1.9, cy + r * 0.34],
                  outline=ring_col, width=7)
        d.ellipse([cx - r * 1.9, cy - r * 0.30, cx + r * 1.9, cy + r * 0.30],
                  outline=(255, 230, 170, 90), width=3)
    img.alpha_composite(layer)
    return img

# ---------------------------------------------------------------- scenes
# Each scene returns (base_image, stars, animate_fn) where animate_fn(img, lt, t)
# draws time-varying overlays; lt = local time 0..scene_len, t = global time.
SCENE_LEN = 7.5

def scene_opening(rng):
    base = vgrad(W, H, [(0, (8, 4, 26)), (0.55, (38, 14, 66)), (1, (90, 40, 90))]).convert("RGBA")
    base = nebula(base, rng, [(180, 300, 320, 180, (150, 60, 180), 70),
                              (560, 220, 280, 160, (60, 120, 220), 60),
                              (360, 640, 380, 220, (220, 90, 140), 55)])
    stars = starfield(rng, 260, W, H, ymax=1000)
    draw_stars(base, stars, 0, twinkle=False)
    planet(base, 560, 210, 62, [(210, 140, 90), (0.3, (160, 90, 120)), (0.6, (230, 180, 130))], ring=True)
    ridge(base, rng, 1080, 60, (10, 6, 24))
    ridge(base, rng, 1160, 40, (6, 4, 16))
    base.alpha_composite(glow_layer(base.size, [(360, 1080, 90, (255, 180, 110), 60)]))
    draw_traveller(base, 360, 1095, 1.15)
    def anim(img, lt, t):
        a = min(1.0, max(0.0, (lt - 1.6) / 1.6))
        if a > 0:
            draw_text_tracked(img, W // 2, 300, "ASTRAL AGE", font(FONT_BIG, 62),
                              (255, 226, 160), tracking=10, alpha=int(255 * a))
        a2 = min(1.0, max(0.0, (lt - 3.4) / 1.4))
        if a2 > 0:
            draw_text_tracked(img, W // 2, 400, "A NEW AGE SPACE FANTASY",
                              font(FONT_MED, 26), (200, 220, 255), tracking=6,
                              alpha=int(230 * a2))
        # staff orb pulses
        p = 0.5 + 0.5 * math.sin(t * 2.2)
        img.alpha_composite(glow_layer(img.size, [(399, 940, 26 + 14 * p, (140, 240, 255), 90)]))
    return base, stars, anim

def scene_nebula(rng):
    base = vgrad(W, H, [(0, (4, 2, 20)), (0.5, (26, 10, 60)), (1, (70, 20, 80))]).convert("RGBA")
    base = nebula(base, rng, [(200, 420, 420, 260, (200, 60, 140), 80),
                              (520, 700, 400, 280, (60, 140, 200), 75),
                              (360, 950, 380, 240, (150, 80, 200), 70),
                              (120, 900, 260, 180, (240, 120, 80), 50)])
    stars = starfield(rng, 220, W, H)
    draw_stars(base, stars, 0, twinkle=False)
    def anim(img, lt, t):
        # shooting star crossing the sky
        p = (lt % 7.5) / 7.5
        sx = int(-80 + p * (W + 300)); sy = int(180 + p * 420)
        d = ImageDraw.Draw(img, "RGBA")
        for k in range(12):
            f = k / 12
            d.ellipse([sx - f * 130 - 3, sy + f * 70 - 3, sx - f * 130 + 3, sy + f * 70 + 3],
                      fill=(255, 255, 255, int(220 * (1 - f))))
        d.ellipse([sx - 5, sy - 5, sx + 5, sy + 5], fill=(255, 255, 255, 255))
        img.alpha_composite(glow_layer(img.size, [(sx, sy, 40, (200, 220, 255), 120)]))
    return base, stars, anim

def scene_crystals(rng):
    base = vgrad(W, H, [(0, (10, 6, 34)), (0.5, (52, 22, 84)), (1, (120, 60, 90))]).convert("RGBA")
    base = nebula(base, rng, [(360, 300, 380, 200, (140, 70, 190), 60)])
    stars = starfield(rng, 200, W, H, ymax=700)
    draw_stars(base, stars, 0, twinkle=False)
    planet(base, 150, 190, 46, [(220, 200, 170), (0.4, (180, 150, 120))], ring=False)
    planet(base, 590, 150, 30, [(170, 200, 240), (0.5, (120, 150, 210))], ring=False)
    # crystal spires
    d = ImageDraw.Draw(base, "RGBA")
    crys = [(90, 1120, 70, 320, (150, 90, 220)), (210, 1150, 95, 460, (190, 120, 240)),
            (360, 1140, 80, 380, (120, 200, 240)), (500, 1150, 100, 520, (220, 140, 200)),
            (640, 1140, 70, 300, (160, 110, 230))]
    for (cx, gy, wdt, hgt, col) in crys:
        d.polygon([(cx - wdt // 2, gy), (cx, gy - hgt), (cx + wdt // 2, gy)], fill=col + (255,))
        d.polygon([(cx - wdt // 2, gy), (cx, gy - hgt), (cx, gy)], fill=(255, 255, 255, 60))
    base.alpha_composite(glow_layer(base.size,
        [(cx, gy - hgt, 60, col, 70) for (cx, gy, wdt, hgt, col) in crys]))
    ridge(base, rng, 1180, 30, (8, 5, 20))
    def anim(img, lt, t):
        # traveller walks slowly left -> right across the crystal floor
        p = lt / SCENE_LEN
        x = int(140 + p * 440)
        draw_traveller(img, x, 1150, 0.85, staff=True)
        img.alpha_composite(glow_layer(img.size, [(x + 29, 1150 - 150, 22, (140, 240, 255), 80)]))
    return base, stars, anim

def scene_portal(rng):
    base = vgrad(W, H, [(0, (6, 4, 24)), (0.5, (30, 12, 64)), (1, (80, 30, 80))]).convert("RGBA")
    base = nebula(base, rng, [(360, 640, 400, 260, (120, 60, 200), 65)])
    stars = starfield(rng, 180, W, H, ymax=800)
    draw_stars(base, stars, 0, twinkle=False)
    ridge(base, rng, 1150, 40, (8, 5, 20))
    def anim(img, lt, t):
        cx, cy, R = W // 2, 620, 250
        # rotating rune ring
        d = ImageDraw.Draw(img, "RGBA")
        for k in range(24):
            ang = t * 0.25 + k * math.pi / 12
            x1 = cx + int(math.cos(ang) * (R + 26)); y1 = cy + int(math.sin(ang) * (R + 26))
            x2 = cx + int(math.cos(ang) * (R + 44)); y2 = cy + int(math.sin(ang) * (R + 44))
            d.line([(x1, y1), (x2, y2)], fill=(200, 160, 255, 200), width=4)
        for rr, a in [(R, 210), (R - 34, 170), (R - 68, 130)]:
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(190, 140, 255, a), width=5)
        img.alpha_composite(glow_layer(img.size, [(cx, cy, R, (170, 110, 255), 70)]))
        # portal core
        core = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dc = ImageDraw.Draw(core)
        dc.ellipse([cx - 90, cy - 150, cx + 90, cy + 150], fill=(240, 220, 255, 235))
        core = core.filter(ImageFilter.GaussianBlur(18))
        img.alpha_composite(core)
        draw_traveller(img, 360, 1150, 1.0, staff=True)
    return base, stars, anim

def scene_constellation(rng):
    base = vgrad(W, H, [(0, (4, 3, 18)), (0.5, (18, 10, 48)), (1, (50, 22, 70))]).convert("RGBA")
    base = nebula(base, rng, [(360, 700, 420, 260, (90, 60, 170), 55)])
    stars = starfield(rng, 300, W, H)
    draw_stars(base, stars, 0, twinkle=False)
    # phoenix constellation nodes (original shape)
    nodes = [(180, 300), (260, 220), (360, 180), (470, 220), (560, 300),
             (500, 400), (430, 480), (360, 560), (300, 470), (250, 400),
             (330, 340), (420, 340)]
    edges = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7), (7, 8),
             (8, 9), (9, 0), (2, 10), (10, 11), (11, 3), (10, 7)]
    d = ImageDraw.Draw(base, "RGBA")
    for (a, b) in edges:
        d.line([nodes[a], nodes[b]], fill=(150, 180, 255, 110), width=2)
    for (x, y) in nodes:
        d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(255, 255, 255, 220))
    ridge(base, rng, 1160, 50, (8, 5, 20))
    def anim(img, lt, t):
        # constellation ignites node by node, then glows
        n = min(len(nodes), int(lt / SCENE_LEN * len(nodes)) + 1)
        d = ImageDraw.Draw(img, "RGBA")
        for (a, b) in edges:
            if a < n and b < n:
                d.line([nodes[a], nodes[b]], fill=(255, 200, 120, 200), width=3)
        for i in range(n):
            x, y = nodes[i]
            img.alpha_composite(glow_layer(img.size, [(x, y, 26, (255, 210, 130), 110)]))
            d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(255, 240, 200, 255))
        draw_traveller(img, 360, 1160, 1.0, staff=True)
        a = min(1.0, max(0.0, (lt - 5.5) / 1.2))
        if a > 0:
            draw_text_tracked(img, W // 2, 880, "THE STARS REMEMBER",
                              font(FONT_MED, 30), (255, 220, 150), tracking=8,
                              alpha=int(230 * a))
    return base, stars, anim

def scene_spell(rng):
    base = vgrad(W, H, [(0, (10, 5, 30)), (0.5, (44, 16, 78)), (1, (100, 44, 96))]).convert("RGBA")
    base = nebula(base, rng, [(360, 500, 380, 240, (170, 80, 200), 65)])
    stars = starfield(rng, 220, W, H, ymax=900)
    draw_stars(base, stars, 0, twinkle=False)
    ridge(base, rng, 1150, 45, (8, 5, 20))
    def anim(img, lt, t):
        x, y = 360, 1150
        draw_traveller(img, x, y, 1.1, staff=True)
        # rising orbs
        orbs = []
        for k in range(9):
            ph = (lt * 0.35 + k / 9) % 1.0
            ox = x + int(math.sin(k * 2.3 + t) * 160 * ph)
            oy = int(y - 180 - ph * 700)
            orbs.append((ox, oy, 14 + 10 * math.sin(k * 3.1), (150, 230, 255), 130))
        img.alpha_composite(glow_layer(img.size, orbs))
        # staff burst grows to a peak mid-scene, then settles
        burst = max(0.0, math.sin(math.pi * min(1.0, lt / SCENE_LEN)))
        if burst > 0.05:
            sx, sy = x + 37, y - 190
            d = ImageDraw.Draw(img, "RGBA")
            for k in range(16):
                ang = k * math.pi / 8 + t * 0.15
                L = 120 + 420 * burst
                d.line([(sx, sy), (sx + int(math.cos(ang) * L), sy + int(math.sin(ang) * L))],
                       fill=(200, 230, 255, int(120 * burst)), width=4)
            img.alpha_composite(glow_layer(img.size, [(sx, sy, int(60 + 160 * burst), (180, 220, 255), int(140 * burst))]))
        a = min(1.0, max(0.0, (lt - 5.8) / 1.0))
        if a > 0:
            draw_text_tracked(img, W // 2, 300, "STAR MAGIC",
                              font(FONT_BIG, 64), (220, 240, 255), tracking=12,
                              alpha=int(255 * a))
    return base, stars, anim

def scene_temple(rng):
    base = vgrad(W, H, [(0, (12, 8, 40)), (0.45, (60, 26, 96)), (1, (140, 70, 110))]).convert("RGBA")
    base = nebula(base, rng, [(360, 380, 400, 220, (160, 90, 200), 60)])
    stars = starfield(rng, 200, W, H, ymax=600)
    draw_stars(base, stars, 0, twinkle=False)
    planet(base, 560, 170, 52, [(230, 190, 130), (0.35, (180, 140, 110)), (0.65, (240, 210, 160))], ring=True)
    # sea of clouds
    clouds = Image.new("RGBA", base.size, (0, 0, 0, 0))
    dc = ImageDraw.Draw(clouds)
    for (cx, cy, rx, ry) in [(120, 980, 200, 60), (360, 1040, 260, 70), (600, 990, 220, 60),
                             (240, 1120, 240, 70), (520, 1130, 260, 70)]:
        dc.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(200, 170, 220, 90))
    base.alpha_composite(clouds.filter(ImageFilter.GaussianBlur(30)))
    # floating temple island
    d = ImageDraw.Draw(base, "RGBA")
    d.polygon([(180, 780), (540, 780), (470, 900), (250, 900)], fill=(52, 36, 72, 255))
    d.polygon([(250, 900), (470, 900), (360, 1010)], fill=(40, 26, 56, 255))
    for px in (230, 300, 370, 440):
        d.rectangle([px, 640, px + 26, 780], fill=(70, 50, 96, 255))
    d.polygon([(200, 640), (520, 640), (360, 540)], fill=(84, 60, 116, 255))
    d.ellipse([330, 520, 390, 580], fill=(255, 220, 150, 255))
    base.alpha_composite(glow_layer(base.size, [(360, 550, 90, (255, 210, 130), 90)]))
    def anim(img, lt, t):
        # gentle bob of the whole island is faked by a soft glow pulse + drifting cloud wisps
        p = 0.5 + 0.5 * math.sin(t * 0.8)
        img.alpha_composite(glow_layer(img.size, [(360, 550, 70 + 30 * p, (255, 210, 130), 70)]))
        draw_traveller(img, 360, 782, 0.8, staff=False)
    return base, stars, anim

def scene_finale(rng):
    base = vgrad(W, H, [(0, (14, 8, 40)), (0.5, (90, 40, 100)), (1, (220, 110, 90))]).convert("RGBA")
    base = nebula(base, rng, [(360, 420, 420, 240, (200, 100, 160), 60)])
    stars = starfield(rng, 200, W, H, ymax=700)
    draw_stars(base, stars, 0, twinkle=False)
    # big ringed planet rising over the horizon
    planet(base, 360, 980, 300, [(240, 180, 120), (0.3, (200, 130, 110)), (0.6, (250, 210, 150))], ring=True)
    ridge(base, rng, 1150, 50, (6, 4, 16))
    def anim(img, lt, t):
        draw_traveller(img, 360, 1155, 1.15, staff=True)
        p = 0.5 + 0.5 * math.sin(t * 2.0)
        img.alpha_composite(glow_layer(img.size, [(399, 1000, 24 + 12 * p, (140, 240, 255), 90)]))
        a = min(1.0, max(0.0, (lt - 1.2) / 1.6))
        if a > 0:
            draw_text_tracked(img, W // 2, 250, "ASTRAL AGE", font(FONT_BIG, 62),
                              (255, 228, 170), tracking=10, alpha=int(255 * a))
        a2 = min(1.0, max(0.0, (lt - 3.0) / 1.4))
        if a2 > 0:
            draw_text_tracked(img, W // 2, 370, "EPISODE ONE · STAR MAGIC",
                              font(FONT_MED, 26), (210, 225, 255), tracking=6,
                              alpha=int(235 * a2))
    return base, stars, anim

SCENES = [scene_opening, scene_nebula, scene_crystals, scene_portal,
          scene_constellation, scene_spell, scene_temple, scene_finale]

# ---------------------------------------------------------------- render
def render_frames():
    os.makedirs(FRAMES, exist_ok=True)
    rng = random.Random(19870823)
    built = [fn(rng) for fn in SCENES]
    for fi in range(NFRAMES):
        t = fi / FPS
        si = min(7, int(t // SCENE_LEN))
        lt = t - si * SCENE_LEN
        base, stars, anim = built[si]
        img = base.copy()
        # slow Ken Burns zoom (alternate in / out per scene)
        z = 1.0 + (0.07 if si % 2 == 0 else -0.07) * (lt / SCENE_LEN)
        if si % 2 == 1:
            z = 1.07 - 0.07 * (lt / SCENE_LEN)
        cw, ch = int(W / z), int(H / z)
        cx, cy = W // 2, H // 2
        img = img.crop((cx - cw // 2, cy - ch // 2, cx + cw // 2, cy + ch // 2)).resize((W, H), Image.LANCZOS)
        draw_stars(img, stars, t)
        anim(img, lt, t)
        # crossfade from previous scene over first 0.75s
        if lt < 0.75 and si > 0:
            prev_base, prev_stars, prev_anim = built[si - 1]
            pimg = prev_base.copy()
            pz = 1.07 if (si - 1) % 2 == 0 else 1.0
            pcw, pch = int(W / pz), int(H / pz)
            pimg = pimg.crop((W // 2 - pcw // 2, H // 2 - pch // 2,
                              W // 2 + pcw // 2, H // 2 + pch // 2)).resize((W, H), Image.LANCZOS)
            draw_stars(pimg, prev_stars, t)
            prev_anim(pimg, SCENE_LEN - 0.75 + lt, t)
            a = lt / 0.75
            img = Image.blend(pimg.convert("RGB"), img.convert("RGB"), a).convert("RGBA")
        img.convert("RGB").save(os.path.join(FRAMES, "%04d.png" % fi))
        if fi % 120 == 0:
            print("frame %d/%d" % (fi, NFRAMES), flush=True)

# ---------------------------------------------------------------- audio
def synth_audio():
    sr = 44100
    n = int(sr * DUR)
    t = np.arange(n) / sr
    out = np.zeros(n)
    # dreamy pad progression: Am9 - Fmaj7 - Cmaj7 - G6, 15s each
    chords = [[110.00, 164.81, 196.00, 246.94, 293.66],   # A2 C3 E3 G3 B3
              [87.31, 130.81, 174.61, 220.00, 329.63],   # F2 C3 F3 A3 E4
              [130.81, 164.81, 196.00, 246.94, 329.63],  # C3 E3 G3 B3 E4
              [98.00, 146.83, 196.00, 246.94, 329.63]]   # G2 D3 G3 B3 E4
    for ci, chord in enumerate(chords):
        s0, s1 = int(ci * 15 * sr), int(min((ci + 1) * 15, DUR) * sr)
        seg = np.arange(s1 - s0) / sr
        env = np.minimum(1.0, seg / 3.0) * np.minimum(1.0, (15 - seg) / 3.0 + 0.001)
        env = np.clip(env, 0, 1) ** 0.7
        for f in chord:
            out[s0:s1] += 0.05 * np.sin(2 * np.pi * f * seg) * env
            out[s0:s1] += 0.02 * np.sin(2 * np.pi * f * 2 * seg) * env
        # low drone root
        out[s0:s1] += 0.06 * np.sin(2 * np.pi * chord[0] / 2 * seg) * env
    # gentle pentatonic arpeggio sparkle (A minor pentatonic)
    penta = [440.00, 523.25, 587.33, 659.25, 783.99, 880.00, 1046.50]
    rng = random.Random(42)
    note_t = 0.0
    while note_t < DUR - 1:
        f = rng.choice(penta)
        s0 = int(note_t * sr)
        ln = min(int(1.8 * sr), n - s0)
        if ln <= 0:
            break
        seg = np.arange(ln) / sr
        env = np.exp(-seg * 1.6)
        out[s0:s0 + ln] += 0.10 * np.sin(2 * np.pi * f * seg) * env
        out[s0:s0 + ln] += 0.04 * np.sin(2 * np.pi * f * 3 * seg) * env
        note_t += rng.choice([0.5, 0.75, 1.0])
    # soft shimmer: slow tremolo on the whole mix
    out *= (0.9 + 0.1 * np.sin(2 * np.pi * 0.1 * t))
    out = np.clip(out / np.max(np.abs(out)) * 0.8, -1, 1)
    stereo = np.stack([out, out], axis=1)
    pcm = (stereo * 32767).astype(np.int16)
    with wave.open(os.path.join(OUT, "audio.wav"), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    print("audio.wav written", flush=True)

# ---------------------------------------------------------------- assemble
def assemble():
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-framerate", str(FPS), "-i", os.path.join(FRAMES, "%04d.png"),
           "-i", os.path.join(OUT, "audio.wav"),
           "-vf", "fps=24,scale=1080:1920",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19",
           "-c:a", "aac", "-b:a", "128k", "-shortest",
           os.path.join(OUT, "video.mp4")]
    subprocess.run(cmd, check=True)
    print("video.mp4 written", flush=True)

if __name__ == "__main__":
    render_frames()
    synth_audio()
    assemble()
    print("DONE")
