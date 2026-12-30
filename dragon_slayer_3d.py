#!/usr/bin/env python3
"""
DRAGON SLAYER 3D
================
A 3D knight-versus-dragon boss battle, made only with Python and pygame.
(No 3D engine: the little 3D renderer is written in this file.)

How to play
-----------
  Move ............ Arrow keys or W A S D
                    (Up = toward the dragon, Left/Right = circle around it)
  Shoot ........... Hold SPACE (your sword fires magic beams at the dragon)
  Dodge roll ...... SHIFT or X  (nothing can hurt you while you roll!)
  Dragon-Bane ..... E when the gold meter is full: a giant super shot
  Pause ........... P
  Menu / quit ..... ESC

The dragon changes colour and gets angrier as it gets hurt:
  Green  - fireballs and fire breath
  Orange - adds swooping dives (a red lane shows where!) and ground stomps
  Red    - adds meteor showers (red circles show where they land!)

Roll through the stomp shockwave rings. Red potions give you a heart back.

Run it with:   python3 dragon_slayer_3d.py
(Needs pygame:  pip3 install pygame)
"""

import array
import math
import random
from operator import itemgetter

import pygame

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
WIDTH, HEIGHT = 960, 640
FPS = 60
FOV_Y = 62.0
F = (HEIGHT / 2) / math.tan(math.radians(FOV_Y / 2))   # focal length in pixels
CX, CY = WIDTH / 2, HEIGHT / 2
PITCH = math.radians(9)                                 # the camera looks a little down
HORIZON_Y = int(CY - F * math.tan(PITCH))
NEAR = 0.5
CAM_BACK, CAM_UP = 9.0, 5.2                             # camera distance behind / above the knight
ARENA_R = 21.0                                          # how far from the middle the knight can go

FOG_COLOR = (226, 152, 122)
FOG_START, FOG_RANGE, FOG_MAX = 22.0, 60.0, 0.85
_l = (0.45, 0.8, -0.35)
_n = math.sqrt(sum(v * v for v in _l))
LIGHT = (_l[0] / _n, _l[1] / _n, _l[2] / _n)
AMBIENT, DIFFUSE = 0.52, 0.58

DIFFICULTIES = {
    "Easy":   {"hearts": 8, "dragon_hp": 360, "speed": 0.8, "potion_every": 14, "color": (120, 225, 120)},
    "Normal": {"hearts": 5, "dragon_hp": 540, "speed": 1.0, "potion_every": 20, "color": (245, 210, 90)},
    "Hard":   {"hearts": 3, "dragon_hp": 720, "speed": 1.2, "potion_every": 28, "color": (245, 95, 80)},
}
DIFF_ORDER = ["Easy", "Normal", "Hard"]
DRAGON_NAME = "SCORCHMAW THE DRAGON"

DRAGON_PALETTES = {
    1: {"body": (70, 156, 88), "belly": (226, 206, 128), "wing": (44, 110, 70),
        "bone": (30, 70, 45), "horn": (236, 226, 196), "eye": (255, 220, 60)},
    2: {"body": (220, 116, 42), "belly": (252, 222, 140), "wing": (160, 70, 32),
        "bone": (100, 40, 18), "horn": (240, 230, 200), "eye": (255, 240, 120)},
    3: {"body": (160, 30, 60), "belly": (240, 160, 104), "wing": (96, 18, 48),
        "bone": (56, 10, 28), "horn": (250, 236, 210), "eye": (255, 70, 40)},
}

FIRE_COLORS = [(255, 220, 90), (255, 150, 40), (240, 90, 20), (255, 240, 150)]
FLAME_COLORS = [(255, 245, 180), (255, 210, 80), (255, 150, 30), (235, 90, 20), (170, 50, 20), (90, 30, 20)]
SPARK_COLORS = [(120, 180, 255), (200, 230, 255), (255, 255, 255)]
GOLD_COLORS = [(255, 215, 70), (255, 240, 150), (230, 170, 40)]
DUST_COLORS = [(170, 150, 120), (140, 125, 100)]

# knight colours
STEEL, STEEL_DARK, BLADE = (190, 196, 212), (110, 116, 136), (235, 240, 250)
GOLD, BELT, CAPE = (240, 200, 70), (100, 66, 40), (196, 32, 46)
PLUME, SHIELD, TABARD = (230, 50, 50), (44, 80, 180), (44, 80, 180)

TIPS = [
    "Roll with SHIFT to pass right through fire!",
    "A red lane on the ground means the dragon is about to swoop.",
    "Red circles on the ground mean meteors are falling there.",
    "Roll right when the stomp ring reaches you - rolling makes you safe!",
    "Fill the gold meter, then press E for a giant Dragon-Bane shot.",
    "Grab the red potions to get a heart back.",
    "Keep moving left and right - fireballs fly straight!",
    "Try Easy mode for more hearts.",
]


# --------------------------------------------------------------------------
# Little helpers
# --------------------------------------------------------------------------
def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    t = clamp(t, 0.0, 1.0)
    return (int(c1[0] + (c2[0] - c1[0]) * t),
            int(c1[1] + (c2[1] - c1[1]) * t),
            int(c1[2] + (c2[2] - c1[2]) * t))


def shade(c, k):
    return (clamp(int(c[0] * k), 0, 255), clamp(int(c[1] * k), 0, 255), clamp(int(c[2] * k), 0, 255))


def fog(color, depth):
    k = (depth - FOG_START) / FOG_RANGE
    if k <= 0:
        return color
    return mix(color, FOG_COLOR, min(k, FOG_MAX))


def wrap_angle(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def fmt_time(seconds):
    seconds = int(seconds)
    return "%d:%02d" % (seconds // 60, seconds % 60)


_glow_cache = {}


def glow_sprite(radius, color):
    """A soft round light, drawn with additive blending to make things glow."""
    radius = max(2, int(radius))
    key = (radius, color)
    sprite = _glow_cache.get(key)
    if sprite is None:
        sprite = pygame.Surface((radius * 2, radius * 2))
        sprite.fill((0, 0, 0))
        for r in range(radius, 0, -1):
            k = (1.0 - r / radius) ** 1.8
            pygame.draw.circle(sprite, shade(color, k), (radius, radius), r)
        _glow_cache[key] = sprite
    return sprite


def draw_glow(surf, x, y, radius, color):
    radius = int(radius) if radius < 24 else int(radius / 4) * 4
    sprite = glow_sprite(radius, color)
    r = sprite.get_width() // 2
    surf.blit(sprite, (int(x) - r, int(y) - r), special_flags=pygame.BLEND_ADD)


def make_font(size, bold=True):
    try:
        return pygame.font.SysFont("avenirnext,futura,trebuchetms,verdana,arial", size, bold=bold)
    except Exception:
        return pygame.font.Font(None, size)


def draw_text(surf, font, text, color, pos, anchor="center", shadow=True):
    img = font.render(text, True, color)
    rect = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    if shadow:
        sh = font.render(text, True, (0, 0, 0))
        sh.set_alpha(160)
        surf.blit(sh, rect.move(2, 3))
    surf.blit(img, rect)
    return rect


def outlined_text(font, text, color, outline=(25, 8, 8), width=3):
    base = font.render(text, True, color)
    dark = font.render(text, True, outline)
    w, h = base.get_size()
    out = pygame.Surface((w + width * 2, h + width * 2 + 3), pygame.SRCALPHA)
    for ox in range(-width, width + 1, width):
        for oy in range(-width, width + 1, width):
            out.blit(dark, (width + ox, width + oy))
    out.blit(dark, (width, width + 3))
    out.blit(base, (width, width))
    return out


def fire_text(font, text, top=(255, 244, 150), bottom=(214, 40, 24)):
    """Big title text with a fiery top-to-bottom colour fade and a dark outline."""
    base = font.render(text, True, (255, 255, 255))
    w, h = base.get_size()
    grad = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(h):
        grad.fill((*mix(top, bottom, y / h), 255), (0, y, w, 1))
    grad.blit(base, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    dark = font.render(text, True, (40, 8, 8))
    out = pygame.Surface((w + 10, h + 12), pygame.SRCALPHA)
    for ox, oy in ((-4, 0), (4, 0), (0, -4), (0, 4), (-3, -3), (3, 3), (-3, 3), (3, -3), (0, 7)):
        out.blit(dark, (5 + ox, 5 + oy))
    out.blit(grad, (5, 5))
    return out


def draw_heart(surf, x, y, size, color, outline=(30, 8, 12)):
    def shape(sz, col):
        r = sz * 0.28
        pygame.draw.circle(surf, col, (x - sz * 0.24, y - sz * 0.12), r)
        pygame.draw.circle(surf, col, (x + sz * 0.24, y - sz * 0.12), r)
        pygame.draw.polygon(surf, col, [(x - sz * 0.5, y - sz * 0.04), (x + sz * 0.5, y - sz * 0.04),
                                        (x, y + sz * 0.46)])
    shape(size + 5, outline)
    shape(size, color)


# --------------------------------------------------------------------------
# 3D maths: a matrix is 12 numbers (a 3x3 rotation/scale, then a position)
# --------------------------------------------------------------------------
def m_mul(a, b):
    """a * b  (do b first, then a)."""
    return (a[0] * b[0] + a[1] * b[3] + a[2] * b[6],
            a[0] * b[1] + a[1] * b[4] + a[2] * b[7],
            a[0] * b[2] + a[1] * b[5] + a[2] * b[8],
            a[3] * b[0] + a[4] * b[3] + a[5] * b[6],
            a[3] * b[1] + a[4] * b[4] + a[5] * b[7],
            a[3] * b[2] + a[4] * b[5] + a[5] * b[8],
            a[6] * b[0] + a[7] * b[3] + a[8] * b[6],
            a[6] * b[1] + a[7] * b[4] + a[8] * b[7],
            a[6] * b[2] + a[7] * b[5] + a[8] * b[8],
            a[0] * b[9] + a[1] * b[10] + a[2] * b[11] + a[9],
            a[3] * b[9] + a[4] * b[10] + a[5] * b[11] + a[10],
            a[6] * b[9] + a[7] * b[10] + a[8] * b[11] + a[11])


def m_chain(*ms):
    out = ms[0]
    for m in ms[1:]:
        out = m_mul(out, m)
    return out


def m_apply(m, p):
    x, y, z = p
    return (m[0] * x + m[1] * y + m[2] * z + m[9],
            m[3] * x + m[4] * y + m[5] * z + m[10],
            m[6] * x + m[7] * y + m[8] * z + m[11])


def m_trans(x, y, z):
    return (1, 0, 0, 0, 1, 0, 0, 0, 1, x, y, z)


def m_scale(x, y, z):
    return (x, 0, 0, 0, y, 0, 0, 0, z, 0, 0, 0)


def m_rotx(a):  # positive = tip the front (+z) downwards
    c, s = math.cos(a), math.sin(a)
    return (1, 0, 0, 0, c, -s, 0, s, c, 0, 0, 0)


def m_roty(a):  # turn left/right; a model facing +z ends up facing (sin a, cos a)
    c, s = math.cos(a), math.sin(a)
    return (c, 0, s, 0, 1, 0, -s, 0, c, 0, 0, 0)


def m_rotz(a):  # positive = lift the right side (+x) up
    c, s = math.cos(a), math.sin(a)
    return (c, -s, 0, s, c, 0, 0, 0, 1, 0, 0, 0)


CUBE = [(-.5, -.5, -.5), (.5, -.5, -.5), (.5, .5, -.5), (-.5, .5, -.5),
        (-.5, -.5, .5), (.5, -.5, .5), (.5, .5, .5), (-.5, .5, .5)]
FACES = [((0, 1, 2, 3), 2, -1), ((4, 5, 6, 7), 2, 1), ((0, 3, 7, 4), 0, -1),
         ((1, 2, 6, 5), 0, 1), ((0, 1, 5, 4), 1, -1), ((3, 2, 6, 7), 1, 1)]


def light_k(nx, ny, nz):
    ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return AMBIENT + DIFFUSE * max(0.0, (nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2]) / ln)


def clip_near(cs):
    """Cut off the part of a polygon that is behind the camera."""
    out = []
    n = len(cs)
    for i in range(n):
        a, b = cs[i], cs[(i + 1) % n]
        a_in, b_in = a[2] >= NEAR, b[2] >= NEAR
        if a_in:
            out.append(a)
        if a_in != b_in:
            t = (NEAR - a[2]) / (b[2] - a[2])
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, NEAR))
    return out


class StaticBox:
    """A box of scenery that never moves, so its maths is done once."""

    def __init__(self, m, color):
        self.corners = [m_apply(m, c) for c in CUBE]
        self.center = (m[9], m[10], m[11])
        self.radius = max(math.dist(c, self.center) for c in self.corners)
        cols = ((m[0], m[3], m[6]), (m[1], m[4], m[7]), (m[2], m[5], m[8]))
        self.faces = []
        for idx, axis, sign in FACES:
            nx, ny, nz = (v * sign for v in cols[axis])
            fc = (self.center[0] + 0.5 * nx, self.center[1] + 0.5 * ny, self.center[2] + 0.5 * nz)
            self.faces.append((idx, (nx, ny, nz), fc, shade(color, light_k(nx, ny, nz))))


# --------------------------------------------------------------------------
# The renderer: turns 3D boxes and shapes into 2D polygons on the screen
# --------------------------------------------------------------------------
class Renderer:
    def __init__(self):
        self.items = []    # (depth, kind, colour, points, extra) sorted far-to-near
        self.dots = []
        self.streaks = []
        self.glows = []
        self.cp, self.sp = math.cos(PITCH), math.sin(PITCH)
        self.set_camera((0.0, CAM_UP, -20.0), 0.0)

    def set_camera(self, pos, yaw):
        self.ex, self.ey, self.ez = pos
        self.yaw = yaw
        self.cyaw, self.syaw = math.cos(yaw), math.sin(yaw)

    def to_cam(self, x, y, z):
        dx, dy, dz = x - self.ex, y - self.ey, z - self.ez
        x1 = dx * self.cyaw - dz * self.syaw
        z1 = dx * self.syaw + dz * self.cyaw
        return (x1, dy * self.cp + z1 * self.sp, z1 * self.cp - dy * self.sp)

    def project(self, x, y, z):
        c = self.to_cam(x, y, z)
        if c[2] < NEAR:
            return None
        return CX + F * c[0] / c[2], CY - F * c[1] / c[2], c[2]

    def in_view(self, x, y, z, r):
        c = self.to_cam(x, y, z)
        if c[2] < -r:
            return None
        if abs(c[0]) > c[2] * 0.95 + r * 1.4 + 1 or abs(c[1]) > c[2] * 0.66 + r * 1.3 + 1:
            return None
        return c

    # ---- solid shapes (sorted by depth) ----
    def add_box(self, m, color, lit=True):
        m0, m1, m2, m3, m4, m5, m6, m7, m8, tx, ty, tz = m
        ex, ey, ez = self.ex, self.ey, self.ez
        cy_, sy_, cp, sp = self.cyaw, self.syaw, self.cp, self.sp
        cam = []
        for x, y, z in CUBE:
            wx = m0 * x + m1 * y + m2 * z + tx - ex
            wy = m3 * x + m4 * y + m5 * z + ty - ey
            wz = m6 * x + m7 * y + m8 * z + tz - ez
            x1 = wx * cy_ - wz * sy_
            z1 = wx * sy_ + wz * cy_
            zc = z1 * cp - wy * sp
            if zc < NEAR:
                return
            cam.append((x1, wy * cp + z1 * sp, zc))
        pts = [(CX + F * c[0] / c[2], CY - F * c[1] / c[2]) for c in cam]
        cols = ((m0, m3, m6), (m1, m4, m7), (m2, m5, m8))
        items = self.items
        for idx, axis, sign in FACES:
            nx, ny, nz = cols[axis]
            nx, ny, nz = nx * sign, ny * sign, nz * sign
            if nx * (tx + 0.5 * nx - ex) + ny * (ty + 0.5 * ny - ey) + nz * (tz + 0.5 * nz - ez) >= 0:
                continue  # this side faces away from the camera
            a, b, c, d = idx
            depth = (cam[a][2] + cam[b][2] + cam[c][2] + cam[d][2]) * 0.25
            col = shade(color, light_k(nx, ny, nz)) if lit else color
            items.append((depth, 0, fog(col, depth), (pts[a], pts[b], pts[c], pts[d]), None))

    def add_static(self, box, min_depth=0.0):
        c = self.in_view(*box.center, box.radius)
        if c is None or c[2] < min_depth:
            return
        cam = []
        for corner in box.corners:
            cc = self.to_cam(*corner)
            if cc[2] < NEAR:
                return
            cam.append(cc)
        pts = [(CX + F * cc[0] / cc[2], CY - F * cc[1] / cc[2]) for cc in cam]
        ex, ey, ez = self.ex, self.ey, self.ez
        for idx, (nx, ny, nz), (fx, fy, fz), col in box.faces:
            if nx * (fx - ex) + ny * (fy - ey) + nz * (fz - ez) >= 0:
                continue
            a, b, cc, d = idx
            depth = (cam[a][2] + cam[b][2] + cam[cc][2] + cam[d][2]) * 0.25
            self.items.append((depth, 0, fog(col, depth), (pts[a], pts[b], pts[cc], pts[d]), None))

    def add_poly(self, world_pts, color, double=False):
        cam = [self.to_cam(*p) for p in world_pts]
        if any(c[2] < NEAR for c in cam):
            return
        (ax, ay, az), (bx, by, bz), (qx, qy, qz) = world_pts[0], world_pts[1], world_pts[2]
        ux, uy, uz = bx - ax, by - ay, bz - az
        vx, vy, vz = qx - ax, qy - ay, qz - az
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        if nx * (ax - self.ex) + ny * (ay - self.ey) + nz * (az - self.ez) >= 0:
            if not double:
                return
            nx, ny, nz = -nx, -ny, -nz
        depth = sum(c[2] for c in cam) / len(cam)
        pts = [(CX + F * c[0] / c[2], CY - F * c[1] / c[2]) for c in cam]
        self.items.append((depth, 0, fog(shade(color, light_k(nx, ny, nz)), depth), pts, None))

    def add_line(self, p0, p1, color, width):
        a, b = self.to_cam(*p0), self.to_cam(*p1)
        if a[2] < NEAR or b[2] < NEAR:
            return
        depth = (a[2] + b[2]) * 0.5 - 0.05
        pts = ((CX + F * a[0] / a[2], CY - F * a[1] / a[2]), (CX + F * b[0] / b[2], CY - F * b[1] / b[2]))
        self.items.append((depth, 1, fog(color, depth), pts, width))

    # ---- see-through effects (drawn after the solid shapes) ----
    def add_glow(self, pos, radius, color):
        c = self.to_cam(*pos)
        if c[2] < NEAR:
            return
        r = radius * F / c[2]
        if r < 1.5:
            return
        r = min(r, 110)
        sx, sy = CX + F * c[0] / c[2], CY - F * c[1] / c[2]
        if -r < sx < WIDTH + r and -r < sy < HEIGHT + r:
            self.glows.append((sx, sy, r, color))

    def add_dot(self, pos, radius, color):
        c = self.to_cam(*pos)
        if c[2] < NEAR:
            return
        r = max(1.0, radius * F / c[2])
        sx, sy = CX + F * c[0] / c[2], CY - F * c[1] / c[2]
        if -r < sx < WIDTH + r and -r < sy < HEIGHT + r:
            self.dots.append((sx, sy, r, color))

    def add_streak(self, p0, p1, color, width):
        a, b = self.to_cam(*p0), self.to_cam(*p1)
        if a[2] < NEAR or b[2] < NEAR:
            return
        self.streaks.append(((CX + F * a[0] / a[2], CY - F * a[1] / a[2]),
                             (CX + F * b[0] / b[2], CY - F * b[1] / b[2]), color, width))

    def flush(self, surf):
        self.items.sort(key=itemgetter(0), reverse=True)  # painter's algorithm: far things first
        poly, line = pygame.draw.polygon, pygame.draw.line
        for _, kind, color, pts, extra in self.items:
            if kind == 0:
                poly(surf, color, pts)
            else:
                line(surf, color, pts[0], pts[1], extra)
        for x, y, r, c in self.dots:
            pygame.draw.circle(surf, c, (x, y), r)
        for a, b, c, w in self.streaks:
            line(surf, c, a, b, w)
        for x, y, r, c in self.glows:
            draw_glow(surf, x, y, r, c)
        self.items, self.dots, self.streaks, self.glows = [], [], [], []

    # ---- flat things painted onto the ground ----
    def ground_poly(self, surf, pts_xz, color, width=0):
        cs = [self.to_cam(x, 0.0, z) for x, z in pts_xz]
        if all(c[2] >= NEAR for c in cs):
            pass
        elif any(c[2] >= NEAR for c in cs):
            cs = clip_near(cs)
        else:
            return None
        if len(cs) < 3:
            return None
        pts = [(CX + F * c[0] / c[2], CY - F * c[1] / c[2]) for c in cs]
        return pygame.draw.polygon(surf, color, pts, width)

    def ground_ellipse(self, surf, x, z, rx, rz, color, yaw=0.0, width=0, n=16):
        c, s = math.cos(yaw), math.sin(yaw)
        pts = []
        for i in range(n):
            a = i * 2 * math.pi / n
            px, pz = math.cos(a) * rx, math.sin(a) * rz
            pts.append((x + px * c + pz * s, z - px * s + pz * c))
        return self.ground_poly(surf, pts, color, width)


# --------------------------------------------------------------------------
# Sound effects (made with maths, so no sound files are needed)
# --------------------------------------------------------------------------
class Sounds:
    def __init__(self):
        self.enabled = False
        self.bank = {}
        try:
            init = pygame.mixer.get_init()
            if not init:
                return
            self.rate, size, self.channels = init
            if size != -16:
                return
            self.bank = {
                "shoot": self._make(self._tone(1250, 620, 0.07, 0.08)),
                "hit": self._make(self._tone(260, 90, 0.08, 0.15, noise=0.6)),
                "clink": self._make(self._tone(1800, 1500, 0.05, 0.07, wave="tri")),
                "fireball": self._make(self._tone(240, 70, 0.28, 0.15, wave="saw", noise=0.55)),
                "flame": self._make(self._tone(150, 90, 0.2, 0.09, wave="saw", noise=0.85)),
                "explode": self._make(self._tone(140, 30, 0.5, 0.30, noise=0.9)),
                "hurt": self._make(self._tone(520, 140, 0.32, 0.22)),
                "roll": self._make(self._tone(260, 520, 0.14, 0.10, wave="sine", noise=0.4)),
                "roar": self._make(self._tone(150, 55, 1.2, 0.34, wave="saw", noise=0.45, vibrato=True)),
                "power": self._make(self._tone(220, 1400, 0.45, 0.20, wave="saw")),
                "select": self._make(self._tone(660, 660, 0.06, 0.12)),
                "heal": self._make(self._melody([(523, .07), (659, .07), (784, .07), (1047, .14)], 0.16, "tri")),
                "ready": self._make(self._melody([(784, .08), (988, .08), (1319, .18)], 0.13, "square")),
                "start": self._make(self._melody([(392, .1), (523, .1), (659, .1), (784, .25)], 0.15, "square")),
                "win": self._make(self._melody([(523, .1), (659, .1), (784, .1), (1047, .25),
                                                 (784, .1), (1047, .5)], 0.17, "square")),
                "lose": self._make(self._melody([(392, .25), (370, .25), (349, .25), (330, .6)], 0.18, "tri")),
            }
            self.enabled = True
        except Exception:
            self.enabled = False

    def _tone(self, f0, f1, dur, vol, wave="square", noise=0.0, vibrato=False):
        n = max(1, int(self.rate * dur))
        out = array.array("h")
        phase = 0.0
        attack = self.rate * 0.004
        for i in range(n):
            t = i / n
            f = f0 + (f1 - f0) * t
            if vibrato:
                f *= 1.0 + 0.06 * math.sin(2 * math.pi * 7 * i / self.rate)
            phase += f / self.rate
            p = phase % 1.0
            if wave == "square":
                v = 1.0 if p < 0.5 else -1.0
            elif wave == "saw":
                v = 2.0 * p - 1.0
            elif wave == "tri":
                v = 4.0 * abs(p - 0.5) - 1.0
            else:
                v = math.sin(2 * math.pi * p)
            if noise:
                v = v * (1.0 - noise) + random.uniform(-1.0, 1.0) * noise
            env = (1.0 - t) ** 1.5 * min(1.0, i / attack)
            out.append(int(clamp(v * env, -1.0, 1.0) * vol * 32767))
        return out

    def _melody(self, notes, vol, wave):
        out = array.array("h")
        for freq, dur in notes:
            out.extend(self._tone(freq, freq, dur, vol, wave))
        return out

    def _make(self, mono):
        if self.channels > 1:
            multi = array.array("h")
            for s in mono:
                for _ in range(self.channels):
                    multi.append(s)
            mono = multi
        return pygame.mixer.Sound(buffer=mono.tobytes())

    def play(self, name):
        if self.enabled and name in self.bank:
            self.bank[name].play()


# --------------------------------------------------------------------------
# Particles, floating numbers, projectiles and pickups
# --------------------------------------------------------------------------
class Particle:
    __slots__ = ("x", "y", "z", "vx", "vy", "vz", "life", "max_life", "size", "color", "gravity", "glow", "drag")

    def __init__(self, pos, vel, life, size, color, gravity=0.0, glow=True, drag=0.0):
        self.x, self.y, self.z = pos
        self.vx, self.vy, self.vz = vel
        self.life = self.max_life = life
        self.size, self.color, self.gravity, self.glow, self.drag = size, color, gravity, glow, drag

    def update(self, dt):
        self.life -= dt
        if self.drag:
            f = max(0.0, 1.0 - self.drag * dt)
            self.vx *= f
            self.vy *= f
            self.vz *= f
        self.vy -= self.gravity * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.z += self.vz * dt
        if self.y < 0.05 and self.vy < 0:
            self.y = 0.05
            self.vy *= -0.35
            self.vx *= 0.6
            self.vz *= 0.6
        return self.life > 0

    def draw(self, r):
        k = self.life / self.max_life
        if self.glow:
            r.add_glow((self.x, self.y, self.z), self.size * (0.4 + 0.6 * k), self.color)
        else:
            r.add_dot((self.x, self.y, self.z), self.size * (0.3 + 0.7 * k), self.color)


class FloatText:
    def __init__(self, font, text, color, x, y, life=0.9, rise=70):
        self.img = font.render(text, True, color)
        self.shadow = font.render(text, True, (0, 0, 0))
        self.x, self.y = x, y
        self.life = self.max_life = life
        self.rise = rise

    def update(self, dt):
        self.life -= dt
        self.y -= self.rise * dt
        return self.life > 0

    def draw(self, surf):
        a = int(255 * clamp(self.life / (self.max_life * 0.4), 0, 1))
        self.img.set_alpha(a)
        self.shadow.set_alpha(a)
        r = self.img.get_rect(center=(int(self.x), int(self.y)))
        surf.blit(self.shadow, r.move(2, 2))
        surf.blit(self.img, r)


class Bolt:
    """The knight's magic sword beam (or the giant Dragon-Bane star). It curves toward the dragon."""

    def __init__(self, pos, target, power=False):
        self.x, self.y, self.z = pos
        self.prev = pos
        self.power = power
        self.speed = 30.0 if power else 46.0
        dx, dy, dz = target[0] - pos[0], target[1] - pos[1], target[2] - pos[2]
        d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
        self.vx, self.vy, self.vz = dx / d * self.speed, dy / d * self.speed, dz / d * self.speed
        self.radius = 1.0 if power else 0.25
        self.damage = 45 if power else 3
        self.life = 1.8
        self.alive = True

    def update(self, dt, game):
        d = game.dragon
        if d.hittable():
            tx, ty, tz = d.aim_point()
            dx, dy, dz = tx - self.x, ty - self.y, tz - self.z
            dist = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
            k = min(1.0, dt * 4.0)
            self.vx += (dx / dist * self.speed - self.vx) * k
            self.vy += (dy / dist * self.speed - self.vy) * k
            self.vz += (dz / dist * self.speed - self.vz) * k
            v = math.sqrt(self.vx ** 2 + self.vy ** 2 + self.vz ** 2) or 1.0
            self.vx, self.vy, self.vz = self.vx / v * self.speed, self.vy / v * self.speed, self.vz / v * self.speed
        self.prev = (self.x, self.y, self.z)
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.z += self.vz * dt
        self.life -= dt
        if self.life <= 0 or self.y < 0:
            self.alive = False
        if self.power and random.random() < 0.9:
            game.particles.append(Particle((self.x, self.y, self.z),
                                           (random.uniform(-2, 2), random.uniform(-2, 2), random.uniform(-2, 2)),
                                           0.5, 0.6, random.choice(GOLD_COLORS)))

    def draw(self, r):
        p = (self.x, self.y, self.z)
        if self.power:
            r.add_glow(p, 2.6, (255, 170, 40))
            r.add_glow(p, 1.3, (255, 240, 170))
            r.add_dot(p, 0.45, (255, 250, 225))
        else:
            r.add_glow(p, 0.7, (70, 140, 255))
            r.add_streak(self.prev, p, (220, 240, 255), 3)


class Fireball:
    def __init__(self, pos, vel):
        self.x, self.y, self.z = pos
        self.vx, self.vy, self.vz = vel
        self.radius = 0.7
        self.alive = True

    def update(self, dt, game):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.z += self.vz * dt
        if random.random() < 0.8:
            game.particles.append(Particle((self.x, self.y, self.z),
                                           (random.uniform(-1, 1), random.uniform(0, 1.5), random.uniform(-1, 1)),
                                           0.35, 0.6, random.choice(FIRE_COLORS)))
        if self.y < 0.3:
            self.alive = False
            game.burst((self.x, 0.4, self.z), 10, FIRE_COLORS, speed=5, life=0.4, size=0.7)
        elif abs(self.x) > 70 or abs(self.z) > 70:
            self.alive = False

    def draw(self, r):
        p = (self.x, self.y, self.z)
        r.add_glow(p, 1.8, (255, 110, 20))
        r.add_dot(p, 0.55, (255, 160, 50))
        r.add_dot(p, 0.32, (255, 240, 170))


class Flame:
    """One puff of fire breath. It flies down to the ground, then slides along it."""
    LIFE = 1.5

    def __init__(self, pos, vel):
        self.x, self.y, self.z = pos
        self.vx, self.vy, self.vz = vel
        self.age = 0.0
        self.alive = True

    @property
    def hazard(self):
        return self.age < self.LIFE * 0.85

    def update(self, dt, game):
        self.age += dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.z += self.vz * dt
        if self.y <= 0.6 and self.vy < 0:
            self.y, self.vy = 0.6, 0.0
            h = math.hypot(self.vx, self.vz) or 1.0
            self.vx, self.vz = self.vx / h * 20, self.vz / h * 20
        if self.vy == 0:
            f = max(0.0, 1.0 - dt * 0.4)
            self.vx *= f
            self.vz *= f
        if self.age >= self.LIFE:
            self.alive = False

    def draw(self, r):
        k = self.age / self.LIFE
        r.add_glow((self.x, self.y, self.z), 0.8 + 1.8 * k, FLAME_COLORS[min(5, int(k * 6))])


class Meteor:
    """A flaming rock that falls onto a red warning circle."""
    FALL = 1.25
    RADIUS = 2.4

    def __init__(self, tx, tz):
        self.tx, self.tz = tx, tz
        self.sx, self.sz = tx + random.uniform(-6, 6), tz + random.uniform(-6, 6)
        self.t = 0.0
        self.alive = True

    def pos(self):
        k = clamp(self.t / self.FALL, 0, 1) ** 2
        return lerp(self.sx, self.tx, k), lerp(32, 0.6, k), lerp(self.sz, self.tz, k)

    def update(self, dt, game):
        self.t += dt
        if random.random() < 0.8:
            game.particles.append(Particle(self.pos(), (random.uniform(-1, 1), random.uniform(1, 3),
                                                        random.uniform(-1, 1)), 0.4, 1.0, random.choice(FIRE_COLORS)))
        if self.t >= self.FALL:
            self.alive = False
            game.meteor_explode(self)

    def draw_decal(self, r, layer):
        k = clamp(self.t / self.FALL, 0, 1)
        rect = r.ground_ellipse(layer, self.tx, self.tz, self.RADIUS, self.RADIUS, (255, 60, 30), width=4)
        if k > 0.05:
            r.ground_ellipse(layer, self.tx, self.tz, self.RADIUS * k, self.RADIUS * k, (255, 110, 40))
        return rect

    def draw_shadow(self, r, layer):
        k = clamp(self.t / self.FALL, 0, 1)
        return r.ground_ellipse(layer, self.tx, self.tz, 0.5 + 0.8 * k, 0.5 + 0.8 * k, (0, 0, 0), n=10)

    def draw(self, r):
        x, y, z = self.pos()
        r.add_box(m_chain(m_trans(x, y, z), m_roty(self.t * 6), m_rotx(self.t * 4), m_scale(1.2, 1.1, 1.2)),
                  (110, 56, 40))
        r.add_glow((x, y, z), 2.2, (255, 100, 20))


class Shockwave:
    """The ring of fire made when the dragon stomps the ground. Roll through it!"""

    def __init__(self, x, z, speed):
        self.x, self.z = x, z
        self.r = 1.0
        self.speed = speed
        self.alive = True

    def update(self, dt, game):
        self.r += self.speed * dt
        if self.r > 34:
            self.alive = False
        for _ in range(2):
            a = random.uniform(0, 2 * math.pi)
            game.particles.append(Particle((self.x + math.sin(a) * self.r, 0.3, self.z + math.cos(a) * self.r),
                                           (math.sin(a) * 3, random.uniform(1, 3), math.cos(a) * 3),
                                           0.6, 0.3, random.choice(DUST_COLORS), gravity=6, glow=False))

    def draw_decal(self, r, layer):
        return r.ground_ellipse(layer, self.x, self.z, self.r, self.r, (255, 90, 40), width=5, n=40)

    def draw(self, r):
        n = 30
        for i in range(n):
            a = i * 2 * math.pi / n + self.r * 0.05
            r.add_glow((self.x + math.sin(a) * self.r, 0.5, self.z + math.cos(a) * self.r), 0.9, FIRE_COLORS[i % 4])


class Potion:
    """A healing potion that floats down from the sky."""

    def __init__(self, x, z):
        self.x, self.z = x, z
        self.y = 22.0
        self.t = 0.0
        self.landed = False
        self.life = 12.0
        self.alive = True

    def update(self, dt, game):
        self.t += dt
        if not self.landed:
            self.y -= 14 * dt
            if self.y <= 0:
                self.y = 0.0
                self.landed = True
        else:
            self.life -= dt
            if self.life <= 0:
                self.alive = False

    def draw_shadow(self, r, layer):
        return r.ground_ellipse(layer, self.x, self.z, 0.55, 0.55, (0, 0, 0), n=10)

    def draw(self, r):
        if self.landed and self.life < 3 and int(self.life * 8) % 2 == 0:
            return  # blink before it disappears
        y = self.y + 0.8 + math.sin(self.t * 4) * 0.15
        m = m_chain(m_trans(self.x, y, self.z), m_roty(self.t * 2))
        r.add_box(m_mul(m, m_scale(0.7, 0.7, 0.7)), (225, 40, 64))
        r.add_box(m_chain(m, m_trans(0, 0.5, 0), m_scale(0.32, 0.3, 0.32)), (215, 235, 255))
        r.add_box(m_chain(m, m_trans(0, 0.72, 0), m_scale(0.38, 0.16, 0.38)), (140, 90, 50))
        r.add_glow((self.x, y, self.z), 1.3, (170, 30, 50))


# --------------------------------------------------------------------------
# The hero
# --------------------------------------------------------------------------
class Knight:
    RADIUS = 0.55
    ROLL_TIME = 0.35

    def __init__(self, hearts, x=0.0, z=-14.0):
        self.x, self.z = x, z
        self.yaw = 0.0
        self.max_hp = self.hp = hearts
        self.speed = 9.0
        self.shoot_cd = 0.0
        self.roll_time = 0.0
        self.roll_cd = 0.0
        self.roll_dir = (1.0, 0.0)
        self.invuln = 0.0
        self.power = 0.0
        self.walk = 0.0
        self.moving = False
        self.dead = False
        self.dead_time = 0.0
        self.t = 0.0
        self.swing = 0.0

    def chest(self):
        return self.x, 1.15, self.z

    def can_be_hit(self):
        return not self.dead and self.invuln <= 0 and self.roll_time <= 0

    def update(self, dt, controls, game):
        self.t += dt
        if self.dead:
            self.dead_time += dt
            return
        dx, dy, fire = controls
        self.shoot_cd -= dt
        self.roll_cd -= dt
        self.invuln -= dt
        self.swing = max(0.0, self.swing - dt * 7)
        if self.roll_time > 0:
            self.roll_time -= dt
            self.x += self.roll_dir[0] * 21 * dt
            self.z += self.roll_dir[1] * 21 * dt
            if random.random() < 0.6:
                game.particles.append(Particle((self.x, 0.2, self.z), (random.uniform(-1, 1), 1.5, random.uniform(-1, 1)),
                                               0.5, 0.14, random.choice(DUST_COLORS), gravity=4, glow=False))
        else:
            (fx, fz), (rx, rz) = game.cam_fwd, game.cam_right
            mx, mz = rx * dx - fx * dy, rz * dx - fz * dy
            length = math.hypot(mx, mz)
            self.moving = length > 0
            if self.moving:
                self.x += mx / length * self.speed * dt
                self.z += mz / length * self.speed * dt
                self.walk += dt * 11
            if fire and self.shoot_cd <= 0:
                self.shoot(game)
        self.yaw = game.cam_yaw
        r = math.hypot(self.x, self.z)
        if r > ARENA_R:
            self.x *= ARENA_R / r
            self.z *= ARENA_R / r
        game.dragon.push_away(self)

    def shoot(self, game):
        self.shoot_cd = 0.2
        self.swing = 1.0
        game.bolts.append(Bolt(self.sword_tip(), game.dragon.aim_point()))
        game.sounds.play("shoot")

    def try_roll(self, game, dx, dy):
        if self.dead or self.roll_time > 0 or self.roll_cd > 0:
            return
        (fx, fz), (rx, rz) = game.cam_fwd, game.cam_right
        mx, mz = rx * dx - fx * dy, rz * dx - fz * dy
        length = math.hypot(mx, mz)
        if length == 0:
            mx, mz, length = rx, rz, 1.0
        self.roll_dir = (mx / length, mz / length)
        self.roll_time = self.ROLL_TIME
        self.roll_cd = 0.75
        game.sounds.play("roll")

    def try_super(self, game):
        if self.dead or self.power < 100:
            return
        self.power = 0.0
        game.power_ready_shown = False
        tip = self.sword_tip()
        game.bolts.append(Bolt(tip, game.dragon.aim_point(), power=True))
        game.sounds.play("power")
        game.shake = max(game.shake, 6)
        game.burst(tip, 30, GOLD_COLORS, speed=8, life=0.6, size=0.6)

    def hurt(self, game, amount=1):
        if not self.can_be_hit():
            return False
        self.hp -= amount
        self.invuln = 1.3
        game.shake = max(game.shake, 10)
        game.sounds.play("hurt")
        game.burst(self.chest(), 18, [(255, 80, 80), (255, 160, 120)], speed=6, life=0.5, size=0.5)
        if self.hp <= 0:
            self.hp = 0
            self.dead = True
            game.on_knight_died()
        return True

    # ---- the blocky 3D model ----------------------------------------------
    def base_matrix(self):
        if self.roll_time > 0:
            k = 1 - self.roll_time / self.ROLL_TIME
            ry = math.atan2(self.roll_dir[0], self.roll_dir[1])
            return m_chain(m_trans(self.x, 0.75, self.z), m_roty(ry), m_rotx(k * 2 * math.pi), m_trans(0, -0.9, 0))
        m = m_mul(m_trans(self.x, 0, self.z), m_roty(self.yaw))
        if self.dead:
            m = m_mul(m, m_rotx(-min(1.5, self.dead_time * 3.5)))
        return m

    def sword_frames(self, m0):
        lift = 0.95 + self.swing * 0.55
        arm = m_chain(m0, m_trans(0.62, 1.8, 0), m_rotx(-lift))
        sword = m_chain(arm, m_trans(0, -0.85, 0), m_rotx(-(math.pi / 2 + 0.3)))
        return arm, sword

    def sword_tip(self):
        _, sword = self.sword_frames(self.base_matrix())
        return m_apply(sword, (0, -1.45, 0))

    def draw_shadow(self, r, layer):
        return r.ground_ellipse(layer, self.x, self.z, 0.8, 0.8, (0, 0, 0), n=12)

    def draw(self, r):
        if not self.dead and self.invuln > 0 and int(self.invuln * 16) % 2 == 0:
            return  # flicker after being hit
        m0 = self.base_matrix()
        sw = math.sin(self.walk) * 0.7 if self.moving and self.roll_time <= 0 else 0.0

        def box(m, off, size, col):
            r.add_box(m_chain(m, m_trans(*off), m_scale(*size)), col)

        for side in (-1, 1):
            leg = m_chain(m0, m_trans(side * 0.25, 0.95, 0), m_rotx(sw * side))
            box(leg, (0, -0.45, 0), (0.4, 0.9, 0.45), STEEL_DARK)
            box(leg, (0, -0.85, 0.05), (0.44, 0.2, 0.56), BELT)
        box(m0, (0, 1.42, 0), (0.95, 0.95, 0.55), STEEL)
        box(m0, (0, 0.98, 0), (0.99, 0.14, 0.59), BELT)
        box(m0, (0, 1.32, 0.285), (0.55, 0.72, 0.04), TABARD)
        cape = m_chain(m0, m_trans(0, 1.86, -0.3), m_rotx(0.12 + 0.08 * math.sin(self.t * 5) + (0.35 if self.moving else 0)))
        box(cape, (0, -0.66, -0.03), (0.92, 1.36, 0.07), CAPE)
        box(m0, (0, 2.17, 0), (0.62, 0.6, 0.62), STEEL)
        box(m0, (0, 2.17, 0.315), (0.44, 0.09, 0.03), (30, 30, 40))
        box(m0, (0, 2.6, -0.05), (0.14, 0.34, 0.62), PLUME)
        arm, sword = self.sword_frames(m0)
        box(arm, (0, -0.42, 0), (0.28, 0.85, 0.32), STEEL)
        box(sword, (0, -0.8, 0), (0.12, 1.3, 0.06), BLADE)
        box(sword, (0, -0.12, 0), (0.48, 0.09, 0.12), GOLD)
        box(sword, (0, 0.08, 0), (0.09, 0.26, 0.09), BELT)
        larm = m_chain(m0, m_trans(-0.62, 1.8, 0), m_rotx(-0.45 + sw * 0.3))
        box(larm, (0, -0.42, 0), (0.28, 0.85, 0.32), STEEL)
        box(larm, (-0.2, -0.5, 0.12), (0.1, 0.95, 0.8), SHIELD)
        box(larm, (-0.26, -0.5, 0.12), (0.03, 0.55, 0.14), GOLD)
        box(larm, (-0.26, -0.6, 0.12), (0.03, 0.14, 0.5), GOLD)
        if self.power >= 100 and not self.dead:
            r.add_glow(self.sword_tip(), 0.9 + 0.2 * math.sin(self.t * 10), (255, 190, 60))


# --------------------------------------------------------------------------
# The dragon
# --------------------------------------------------------------------------
class Dragon:
    ORBIT_R = 6.0
    SCALE = 1.2                       # make the whole dragon bigger or smaller

    def __init__(self, max_hp, speed):
        self.max_hp = self.hp = max_hp
        self.speed = speed
        self.orbit = random.uniform(0, 2 * math.pi)
        self.home_y = 6.4
        self.x, self.y, self.z = math.sin(self.orbit) * self.ORBIT_R, 40.0, math.cos(self.orbit) * self.ORBIT_R
        self.yaw = math.pi
        self.roll = 0.0
        self.pitch = 0.0
        self.vy = 0.0
        self.t = 0.0
        self.state = "intro"
        self.state_t = 0.0
        self.sub = ""
        self.sub_t = 0.0
        self.attack_cd = 1.5
        self.flash = 0.0
        self.mouth = 0.0
        self.mouth_target = 0.0
        self.charging = False
        self.phase = 1
        self.prev_phase = 1
        self.phase_mix = 1.0
        self.jitter = 0.0
        self.flap_rate = 5.0
        self.last_attack = None
        self.dead = False
        self.roared = False
        # attack bookkeeping
        self.shots_left = 0
        self.shot_timer = 0.0
        self.sweeps_left = 0
        self.sweep_dir = 1
        self.sweep_base = 0.0
        self.emit = 0.0
        self.flame_sound_t = 0.0
        self.swoops_left = 0
        self.lane = (0.0, 0.0)
        self.lane_dir = (1.0, 0.0)
        self.locked = False
        self.meteors_left = 0
        self.slams_left = 0
        self.explode_t = 0.0

    # ---- positions -------------------------------------------------------
    def base_matrix(self):
        return m_chain(m_trans(self.x, self.y, self.z), m_roty(self.yaw), m_rotz(self.roll), m_rotx(self.pitch),
                       m_scale(self.SCALE, self.SCALE, self.SCALE))

    def mouth_pos(self):
        return m_apply(self.base_matrix(), (0, 2.6, 7.0))

    def aim_point(self):
        return m_apply(self.base_matrix(), (0, 0.6, 1.4))

    def hit_spheres(self):
        m = self.base_matrix()
        s = self.SCALE
        return [(m_apply(m, (0, 0, 0)), 2.6 * s), (m_apply(m, (0, 2.0, 3.2)), 1.4 * s),
                (m_apply(m, (0, 3.1, 5.2)), 1.5 * s), (m_apply(m, (0, -0.2, -3.2)), 1.4 * s)]

    def hittable(self):
        return self.state not in ("intro", "roar", "dying", "show") and not self.dead and self.y < 20

    def push_away(self, knight):
        """Keep the knight from walking right underneath (or into) the dragon."""
        if self.dead or self.state == "swoop" and self.sub != "return":
            return
        min_d = 5.6 if self.y < 4.5 else 9.0
        dx, dz = knight.x - self.x, knight.z - self.z
        d = math.hypot(dx, dz)
        if d < min_d:
            if d < 0.01:
                dx, dz, d = 0.0, -1.0, 1.0
            knight.x = self.x + dx / d * min_d
            knight.z = self.z + dz / d * min_d

    def palette(self):
        a, b = DRAGON_PALETTES[self.prev_phase], DRAGON_PALETTES[self.phase]
        pal = {k: mix(a[k], b[k], self.phase_mix) for k in a}
        if self.flash > 0:
            pal = {k: mix(v, (255, 255, 255), 0.4) for k, v in pal.items()}
        if self.dead:
            pal["eye"] = (40, 30, 30)
        return pal

    # ---- brain -----------------------------------------------------------
    def set_state(self, name):
        self.state = name
        self.state_t = 0.0
        self.sub = ""
        self.sub_t = 0.0

    def update(self, dt, game):
        if self.dead:
            return
        self.t += dt
        self.state_t += dt
        self.flash -= dt
        self.phase_mix = min(1.0, self.phase_mix + dt / 1.2)
        self.mouth += (self.mouth_target - self.mouth) * min(1.0, dt * 12)
        self.charging = False
        self.jitter = 0.0
        self.flap_rate = 5.0
        if self.state not in ("swoop", "dying"):
            self.roll *= max(0.0, 1.0 - dt * 5)
            self.pitch *= max(0.0, 1.0 - dt * 5)
        sp = self.speed * (1.0 + 0.15 * (self.phase - 1))
        getattr(self, "_" + self.state)(dt, game, sp)

    def face(self, dt, tx, tz, rate=4.0):
        desired = math.atan2(tx - self.x, tz - self.z)
        self.yaw += wrap_angle(desired - self.yaw) * min(1.0, dt * rate)

    def hover(self, dt, game, sp, height=None, orbit_speed=1.0):
        self.orbit += dt * 0.2 * sp * orbit_speed
        tx, tz = math.sin(self.orbit) * self.ORBIT_R, math.cos(self.orbit) * self.ORBIT_R
        ty = (self.home_y if height is None else height) + math.sin(self.t * 2.0) * 0.4
        k = min(1.0, dt * 1.6)
        self.x += (tx - self.x) * k
        self.y += (ty - self.y) * k
        self.z += (tz - self.z) * k
        self.face(dt, game.knight.x, game.knight.z)

    def finish(self):
        self.set_state("idle")
        self.attack_cd = max(0.45, (1.5 - 0.3 * (self.phase - 1)) / self.speed) + random.uniform(0, 0.5)

    def choose_attack(self, game):
        options = {1: ["fireballs", "fireballs", "breath"],
                   2: ["fireballs", "breath", "swoop", "stomp"],
                   3: ["fireballs", "breath", "swoop", "meteors", "stomp", "meteors"]}[self.phase]
        choices = [o for o in options if o != self.last_attack] or options
        attack = random.choice(choices)
        self.last_attack = attack
        self.set_state(attack)
        if attack == "fireballs":
            self.shots_left = 2 + self.phase
            self.shot_timer = 0.55
        elif attack == "breath":
            self.sweeps_left = 2 if self.phase == 3 else 1
            self.sweep_dir = random.choice((-1, 1))
            self.sub = "move"
        elif attack == "swoop":
            self.swoops_left = 1 if self.phase == 2 else 2
            self.sub = "rise"
            game.sounds.play("roar")
        elif attack == "meteors":
            self.meteors_left = 10
            self.shot_timer = 0.5
            game.sounds.play("roar")
            game.shake = max(game.shake, 10)
        elif attack == "stomp":
            self.slams_left = 1 if self.phase == 2 else 2
            self.sub = "rise"

    # Each state below is one thing the dragon can be doing.
    def _show(self, dt, game, sp):  # flapping around on the title screen
        self.y = self.home_y + math.sin(self.t * 2) * 0.4
        self.yaw = math.pi

    def _intro(self, dt, game, sp):
        self.y = lerp(self.y, self.home_y, min(1.0, dt * 1.5))
        self.face(dt, game.knight.x, game.knight.z)
        self.flap_rate = 7.0
        if self.state_t > 1.7 and not self.roared:
            self.roared = True
            game.sounds.play("roar")
            game.shake = max(game.shake, 14)
        self.mouth_target = 1.0 if self.roared and self.state_t < 2.8 else 0.0
        if self.state_t > 3.0:
            self.set_state("idle")
            self.attack_cd = 1.0

    def _idle(self, dt, game, sp):
        self.mouth_target = 0.0
        self.hover(dt, game, sp)
        if not game.knight.dead:
            self.attack_cd -= dt
            if self.attack_cd <= 0:
                self.choose_attack(game)

    def _fireballs(self, dt, game, sp):
        self.hover(dt, game, sp, orbit_speed=0.4)
        self.mouth_target = 1.0
        self.shot_timer -= dt
        if self.shots_left > 0:
            self.charging = True
            if self.shot_timer <= 0:
                self.fire_volley(game, sp)
                self.shots_left -= 1
                self.shot_timer = 0.38 / sp
        else:
            self.mouth_target = 0.3
            if self.shot_timer <= -0.3:
                self.finish()

    def fire_volley(self, game, sp):
        mx, my, mz = self.mouth_pos()
        kx, ky, kz = game.knight.chest()
        dx, dy, dz = kx - mx, ky - my, kz - mz
        dist = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
        yaw0 = math.atan2(dx, dz)
        pitch0 = math.asin(clamp(dy / dist, -1, 1))
        speed = 15 * sp
        if self.phase == 1:
            spread = [0.0]
        elif self.phase == 2:
            spread = [-0.3, 0.0, 0.3]
        else:
            spread = [-0.32, 0.0, 0.32] if self.shots_left % 2 else [-0.5, -0.17, 0.17, 0.5]
        cpitch = math.cos(pitch0)
        for off in spread:
            a = yaw0 + off
            game.fireballs.append(Fireball((mx, my, mz), (math.sin(a) * cpitch * speed, math.sin(pitch0) * speed,
                                                          math.cos(a) * cpitch * speed)))
        game.sounds.play("fireball")
        game.burst((mx, my, mz), 8, FIRE_COLORS, speed=4, life=0.3, size=0.8)

    def _breath(self, dt, game, sp):
        self.sub_t += dt
        k = game.knight
        if self.sub == "move":            # come down low and get ready
            self.y = lerp(self.y, 4.8, min(1.0, dt * 3))
            self.face(dt, k.x, k.z)
            self.mouth_target = 0.5
            self.charging = True
            if self.sub_t > 0.9:
                self.sub, self.sub_t = "blow", 0.0
                self.sweep_base = math.atan2(k.x - self.x, k.z - self.z)
                self.emit = 0.0
        elif self.sub == "blow":          # sweep a river of fire across the ground
            dur = 2.4 / math.sqrt(sp)
            p = clamp(self.sub_t / dur, 0, 1)
            ang = self.sweep_base + self.sweep_dir * lerp(-0.95, 0.95, p)
            self.yaw = ang
            self.mouth_target = 1.0
            if (self.sub_t % 0.6) < 0.36:  # the fire comes in puffs, with gaps to slip through
                mx, my, mz = self.mouth_pos()
                self.emit += dt * 110
                while self.emit >= 1:
                    self.emit -= 1
                    a = ang + random.uniform(-0.06, 0.06)
                    gx, gz = self.x + math.sin(a) * 6.5, self.z + math.cos(a) * 6.5
                    dx, dy, dz = gx - mx, 0.5 - my, gz - mz
                    d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
                    v = random.uniform(21, 25)
                    game.flames.append(Flame((mx, my, mz), (dx / d * v, dy / d * v, dz / d * v)))
                self.flame_sound_t -= dt
                if self.flame_sound_t <= 0:
                    game.sounds.play("flame")
                    self.flame_sound_t = 0.12
            if self.sub_t >= dur:
                self.sweeps_left -= 1
                if self.sweeps_left > 0:
                    self.sweep_dir *= -1
                    self.sub_t = 0.0
                else:
                    self.sub, self.sub_t = "rest", 0.0
        else:
            self.mouth_target = 0.0
            self.hover(dt, game, sp, orbit_speed=0.5)
            if self.sub_t > 0.6:
                self.finish()

    def _swoop(self, dt, game, sp):
        self.sub_t += dt
        k = game.knight
        self.flap_rate = 9.0
        if self.sub == "rise":              # fly up out of sight
            self.mouth_target = 0.6
            self.y += 20 * dt
            self.pitch = lerp(self.pitch, -0.5, min(1.0, dt * 4))
            if self.y > 30:
                self.start_warn(game)
        elif self.sub == "warn":            # a red lane shows where it will dive
            lock_at = 0.6 / math.sqrt(sp)
            if self.sub_t < lock_at:
                self.lane = (k.x, k.z)
                self.locked = False
            else:
                self.locked = True
            if self.sub_t > lock_at + 0.55 / math.sqrt(sp):
                self.sub, self.sub_t = "dive", 0.0
                dx, dz = self.lane_dir
                self.x, self.y, self.z = self.lane[0] - dx * 38, 3.4, self.lane[1] - dz * 38
                self.yaw = math.atan2(dx, dz)
                self.pitch = 0.0
                game.sounds.play("roar")
        elif self.sub == "dive":            # zoom across the arena, low to the ground
            dx, dz = self.lane_dir
            self.x += dx * 40 * sp * dt
            self.z += dz * 40 * sp * dt
            self.roll = math.sin(self.sub_t * 6) * 0.15
            self.mouth_target = 1.0
            if random.random() < 0.9:
                game.particles.append(Particle((self.x + random.uniform(-3, 3), 0.3, self.z + random.uniform(-3, 3)),
                                               (random.uniform(-3, 3), random.uniform(1, 4), random.uniform(-3, 3)),
                                               0.7, 0.4, random.choice(DUST_COLORS), gravity=5, glow=False))
            along = (self.x - self.lane[0]) * dx + (self.z - self.lane[1]) * dz
            if along > 38:
                self.swoops_left -= 1
                if self.swoops_left > 0:
                    self.y = 30.0
                    self.start_warn(game, flip=True)
                else:
                    self.sub, self.sub_t = "return", 0.0
                    self.x, self.y, self.z = math.sin(self.orbit) * self.ORBIT_R, 30.0, math.cos(self.orbit) * self.ORBIT_R
                    self.roll = 0.0
        else:                               # come back down to hover
            self.mouth_target = 0.0
            self.y = lerp(self.y, self.home_y, min(1.0, dt * 2.5))
            self.pitch = lerp(self.pitch, 0.0, min(1.0, dt * 4))
            self.face(dt, k.x, k.z, rate=6)
            if self.y < self.home_y + 1:
                self.finish()

    def start_warn(self, game, flip=False):
        self.sub, self.sub_t = "warn", 0.0
        if flip:
            self.lane_dir = (-self.lane_dir[0], -self.lane_dir[1])
        else:
            # fly across the screen (sideways to the camera), so the player can see it coming
            rx, rz = game.cam_right
            a = math.atan2(rx, rz) + random.uniform(-0.45, 0.45)
            if random.random() < 0.5:
                a += math.pi
            self.lane_dir = (math.sin(a), math.cos(a))

    def contact_hit(self, knight):
        if not (self.state == "swoop" and self.sub == "dive"):
            return False
        dx, dz = self.lane_dir
        rx, rz = knight.x - self.x, knight.z - self.z
        along = rx * dx + rz * dz
        side = abs(rx * dz - rz * dx)
        return abs(along) < 4.2 and side < 2.8

    def _stomp(self, dt, game, sp):
        self.sub_t += dt
        k = game.knight
        self.face(dt, k.x, k.z)
        if self.sub == "rise":              # jump up high...
            self.y = lerp(self.y, self.home_y + 3.5, min(1.0, dt * 4))
            self.mouth_target = 1.0
            self.charging = True
            self.flap_rate = 8.0
            self.vy = 0.0
            if self.sub_t > 0.75:
                self.sub, self.sub_t = "slam", 0.0
        elif self.sub == "slam":            # ...and crash down to make a shockwave
            self.vy -= 70 * dt
            self.y += self.vy * dt
            if self.y <= 3.3:
                self.y = 3.3
                self.slams_left -= 1
                game.shockwaves.append(Shockwave(self.x, self.z, 13 * sp))
                game.burst((self.x, 0.5, self.z), 40, DUST_COLORS, speed=12, life=0.9, size=0.5, glow=False, gravity=8)
                game.shake = max(game.shake, 18)
                game.sounds.play("explode")
                game.teach_roll()
                self.sub, self.sub_t = "ground", 0.0
        else:                               # sit on the ground for a moment: a good time to hit it!
            self.mouth_target = 0.4
            self.flap_rate = 2.5
            if self.slams_left > 0 and self.sub_t > 0.6:
                self.sub, self.sub_t = "rise", 0.0
            elif self.slams_left <= 0 and self.sub_t > 1.5:
                self.finish()

    def _meteors(self, dt, game, sp):
        self.hover(dt, game, sp, height=self.home_y + 2.5, orbit_speed=0.3)
        self.mouth_target = 1.0
        self.charging = True
        self.pitch = lerp(self.pitch, -0.35, min(1.0, dt * 4))  # roar at the sky
        self.shot_timer -= dt
        if self.meteors_left > 0:
            if self.shot_timer <= 0:
                self.meteors_left -= 1
                self.shot_timer = 0.2 / sp
                k = game.knight
                if self.meteors_left % 3 == 0:   # every third one aims right at you
                    tx, tz = k.x + random.uniform(-0.8, 0.8), k.z + random.uniform(-0.8, 0.8)
                else:
                    a, rr = random.uniform(0, 2 * math.pi), math.sqrt(random.random()) * 19
                    tx, tz = math.sin(a) * rr, math.cos(a) * rr
                game.meteors.append(Meteor(tx, tz))
                game.particles.append(Particle(self.mouth_pos(), (0, 30, 0), 0.6, 1.5, (255, 140, 40)))
                game.sounds.play("fireball")
        elif self.shot_timer < -1.3:
            self.finish()

    def _roar(self, dt, game, sp):  # gets angrier: changes colour, can't be hurt for a moment
        self.mouth_target = 1.0
        self.jitter = 0.15
        self.hover(dt, game, sp, orbit_speed=0.2)
        if self.state_t > 1.6:
            self.finish()
            self.attack_cd = 0.8

    def _dying(self, dt, game, sp):
        self.mouth_target = 1.0
        self.jitter = 0.2 if self.state_t < 2.4 else 0.0
        self.y = lerp(self.y, 2.1, min(1.0, dt * 1.2))
        self.roll = lerp(self.roll, 1.3, min(1.0, dt * 1.0))
        self.flap_rate = 2.0
        self.explode_t -= dt
        if self.explode_t <= 0:
            self.explode_t = 0.08
            m = self.base_matrix()
            p = m_apply(m, (random.uniform(-2, 2), random.uniform(-1, 3), random.uniform(-3, 5)))
            game.burst(p, 10, FIRE_COLORS, speed=6, life=0.6, size=1.2)
            if random.random() < 0.3:
                game.sounds.play("explode")
                game.shake = max(game.shake, 6)
        self.flash = 0.05 if int(self.state_t * 12) % 2 == 0 else 0.0
        if self.state_t > 3.2:
            self.flash = 0.0
            self.dead = True
            self.mouth = 0.8
            game.on_dragon_defeated()

    def _gloat(self, dt, game, sp):  # the knight lost: the dragon laughs
        self.hover(dt, game, sp, orbit_speed=0.5)
        self.mouth_target = (0.5 + 0.5 * math.sin(self.t * 14)) if self.state_t < 2.0 else 0.0

    def take_damage(self, amount, game):
        if not self.hittable():
            return False
        self.hp -= amount
        self.flash = 0.05
        if self.hp <= 0:
            self.hp = 0
            self.set_state("dying")
            self.explode_t = 0.0
            game.on_dragon_dying()
            return True
        frac = self.hp / self.max_hp
        new_phase = 1 if frac > 2 / 3 else (2 if frac > 1 / 3 else 3)
        if new_phase > self.phase:
            self.prev_phase = self.phase
            self.phase = new_phase
            self.phase_mix = 0.0
            self.set_state("roar")
            game.on_phase_change(new_phase)
        return True

    # ---- drawing -----------------------------------------------------------
    def draw_shadow(self, r, layer):
        f = clamp(1.25 - self.y / 28, 0.3, 1.1)
        return r.ground_ellipse(layer, self.x, self.z, 5.0 * f, 6.6 * f, (0, 0, 0), yaw=self.yaw, n=18)

    def draw_decal(self, r, layer):
        """The red lane that warns where the dragon is about to swoop."""
        if not (self.state == "swoop" and self.sub == "warn"):
            return None
        (cx, cz), (dx, dz) = self.lane, self.lane_dir
        px, pz = dz, -dx
        w, length = 2.8, 36.0
        pulse = 0.5 + 0.5 * math.sin(self.t * 22)
        col = mix((200, 30, 20), (255, 90, 60), pulse) if self.locked else (170, 40, 30)
        rect = r.ground_poly(layer, [(cx - dx * length + px * w, cz - dz * length + pz * w),
                                     (cx + dx * length + px * w, cz + dz * length + pz * w),
                                     (cx + dx * length - px * w, cz + dz * length - pz * w),
                                     (cx - dx * length - px * w, cz - dz * length - pz * w)], col)
        for i in range(-6, 7):
            s = i * 5.0 + (self.sub_t * 14) % 5.0
            ax, az = cx + dx * s, cz + dz * s
            r.ground_poly(layer, [(ax - dx * 1.2 + px * 1.6, az - dz * 1.2 + pz * 1.6), (ax, az),
                                  (ax - dx * 1.2 - px * 1.6, az - dz * 1.2 - pz * 1.6),
                                  (ax - dx * 0.4, az - dz * 0.4)], (255, 220, 200))
        return rect

    def draw(self, r):
        pal = self.palette()
        body, belly, wing, bone, horn, eye = (pal[k] for k in ("body", "belly", "wing", "bone", "horn", "eye"))
        dark = shade(body, 0.62)
        m0 = self.base_matrix()
        if self.jitter:
            j = self.jitter
            m0 = m_mul(m_trans(random.uniform(-j, j), random.uniform(-j, j), random.uniform(-j, j)), m0)
        t = self.t

        def box(m, off, size, col, lit=True, rot=None):
            mm = m_mul(m, m_trans(*off))
            if rot is not None:
                mm = m_mul(mm, rot)
            r.add_box(m_mul(mm, m_scale(*size)), col, lit)

        # body, belly and back spikes
        box(m0, (0, 0, 0), (3.0, 2.4, 4.6), body)
        box(m0, (0, -0.95, 0.3), (2.2, 0.7, 3.9), belly)
        box(m0, (0, -0.15, 2.2), (2.1, 1.8, 0.6), belly)
        for zz in (-1.7, -0.6, 0.5, 1.6):
            box(m0, (0, 1.4, zz), (0.28, 0.75, 0.75), horn, rot=m_rotx(-0.5))

        # neck and head
        box(m0, (0, 1.3, 2.6), (1.5, 1.6, 1.6), body)
        box(m0, (0, 2.25, 3.4), (1.3, 1.5, 1.4), body)
        box(m0, (0, 1.2, 3.38), (0.9, 1.2, 0.3), belly)
        box(m0, (0, 3.2, 4.6), (2.0, 1.5, 2.0), body)
        box(m0, (0, 2.95, 6.1), (1.4, 0.9, 1.4), shade(body, 1.08))
        jaw = m_chain(m0, m_trans(0, 2.45, 4.4), m_rotx(self.mouth * 0.65))
        box(jaw, (0, 0, 1.05), (1.3, 0.4, 2.1), dark)
        if self.mouth > 0.1:
            box(m0, (0, 2.62, 5.7), (1.1, 0.25, 1.7), (255, 150, 40) if self.charging else (110, 15, 20), lit=False)
        for side in (-1, 1):
            box(m0, (side * 0.45, 2.42, 6.62), (0.16, 0.28, 0.16), (250, 250, 240))
            box(m0, (side * 0.55, 3.55, 5.62), (0.42, 0.3, 0.1), eye, lit=False)
            box(m0, (side * 0.55, 3.55, 5.68), (0.1, 0.28, 0.04), (20, 10, 10), lit=False)
            box(m0, (side * 0.55, 3.86, 5.6), (0.62, 0.14, 0.24), dark, rot=m_rotz(-side * 0.35))
            hb = m_chain(m0, m_trans(side * 0.62, 3.85, 4.1), m_rotz(-side * 0.3), m_rotx(-0.7))
            box(hb, (0, 0.6, 0), (0.34, 1.25, 0.34), horn)
            box(hb, (0, 1.45, -0.1), (0.22, 0.7, 0.22), shade(horn, 0.9), rot=m_rotx(-0.4))

        # legs and claws
        flying = self.y > 4.2 and not self.dead
        dangle = math.sin(t * 2.2) * 0.12 + 0.25 if flying else 0.0
        for lx, lz, w, d in ((1.2, 1.5, 0.8, 0.9), (1.25, -1.4, 1.0, 1.2)):
            for side in (-1, 1):
                leg = m_chain(m0, m_trans(side * lx, -0.9, lz), m_rotx(dangle))
                box(leg, (0, -0.8, 0), (w, 1.7, d), body)
                box(leg, (0, -1.7, 0.25), (w + 0.1, 0.3, d + 0.4), dark)
                box(leg, (0, -1.75, 0.55 + d / 2), (w, 0.2, 0.3), horn)

        # tail, made of boxes that get smaller, swishing side to side
        mt = m_mul(m0, m_trans(0, -0.1, -2.2))
        for i in range(6):
            k = i / 5
            w, h, ln = 1.3 - 0.9 * k, 1.1 - 0.75 * k, 1.45
            sway = 0.0 if self.dead else math.sin(t * 2.0 - i * 0.7) * 0.2
            mt = m_chain(mt, m_roty(sway), m_rotx(-0.14 if i < 3 else 0.12))
            box(mt, (0, 0, -ln / 2), (w, h, ln), body)
            mt = m_mul(mt, m_trans(0, 0, -ln))
        box(mt, (0, 0, -0.35), (0.9, 0.14, 0.9), wing, rot=m_roty(math.pi / 4))

        # wings: flat flapping panels with bones
        if self.dead:
            a1, a2 = -0.45, -0.3
        else:
            a1 = 0.2 + 0.55 * math.sin(t * self.flap_rate)
            a2 = 0.15 + 0.35 * math.sin(t * self.flap_rate - 0.7)
        for side in (-1, 1):
            mw = m_chain(m0, m_trans(side * 1.35, 1.0, 0.4), m_rotz(side * a1), m_rotx(0.8))  # tilted so you can see them
            inner = [(0, 0, 0.9), (4.2 * side, 0, 1.3), (4.2 * side, 0, -2.2), (0, 0, -1.8)]
            r.add_poly([m_apply(mw, p) for p in inner], wing, double=True)
            me = m_chain(mw, m_trans(4.2 * side, 0, 0), m_rotz(side * a2))
            outer = [(0, 0, 1.3), (4.6 * side, 0, -0.3), (3.4 * side, 0, -1.4), (2.6 * side, 0, -2.6), (0, 0, -2.2)]
            r.add_poly([m_apply(me, p) for p in outer], wing, double=True)
            box(mw, (2.1 * side, 0.05, 1.1), (4.3, 0.28, 0.3), bone)
            elbow = m_apply(me, (0, 0.08, 1.2))
            for tip in ((4.6 * side, 0.08, -0.3), (2.6 * side, 0.08, -2.6), (0.4 * side, 0.08, -2.2)):
                r.add_line(elbow, m_apply(me, tip), bone, 3)
            box(me, (0, 0.25, 1.3), (0.2, 0.45, 0.2), horn)

        # glowing bits
        if self.charging or (self.state == "breath" and self.sub == "blow"):
            r.add_glow(self.mouth_pos(), 1.3 + 0.35 * math.sin(t * 25), (255, 120, 30))
        if not self.dead and (self.phase == 3 or self.state in ("roar", "dying")):
            for side in (-1, 1):
                r.add_glow(m_apply(m0, (side * 0.55, 3.55, 5.7)), 0.5, (255, 40, 20))


# --------------------------------------------------------------------------
# The world around the arena (made once)
# --------------------------------------------------------------------------
def make_panorama():
    """The faraway sky and mountains. It spins around as the camera turns."""
    width = int(2 * math.pi * F)
    h = HORIZON_Y + 1
    pano = pygame.Surface((width, h))
    top, mid, low = (18, 14, 48), (92, 42, 92), (236, 146, 110)
    for y in range(h):
        k = y / h
        c = mix(top, mid, k / 0.55) if k < 0.55 else mix(mid, low, (k - 0.55) / 0.45)
        pygame.draw.line(pano, c, (0, y), (width, y))
    rng = random.Random(7)
    for _ in range(320):
        x, y = rng.randrange(width), rng.randrange(0, int(h * 0.6))
        b = int(255 * (1 - y / (h * 0.7)) * rng.uniform(0.5, 1.0))
        pano.set_at((x, y), (b, b, min(255, b + 20)))

    def everywhere(fn, u):  # draw near the seam on both ends so it wraps around smoothly
        for off in (-width, 0, width):
            fn(u + off)

    def sun(u):
        draw_glow(pano, u, h - 30, 140, (120, 60, 30))
        pygame.draw.circle(pano, (255, 200, 125), (u, h - 30), 48)
    everywhere(sun, int(width * 0.62))

    def ridge(base, rough, color):
        pts = [(0, h)]
        x, y = 0, base
        while x < width - 60:
            pts.append((x, y))
            x += rng.randint(40, 90)
            y = clamp(y + rng.randint(-rough, rough), base - 50, h - 6)
        pts += [(width, base), (width, h)]
        pygame.draw.polygon(pano, color, pts)

    ridge(h - 80, 28, (104, 52, 92))

    def volcano(u):
        pygame.draw.polygon(pano, (74, 34, 66), [(u - 190, h), (u - 26, h - 150), (u + 26, h - 152), (u + 190, h)])
        draw_glow(pano, u, h - 152, 60, (150, 60, 20))
        pygame.draw.line(pano, (255, 130, 50), (u - 24, h - 150), (u + 24, h - 152), 4)
        for lx, ly in ((-16, 70), (6, 110), (18, 55)):
            pygame.draw.line(pano, (230, 90, 30), (u + lx, h - 150), (u + lx * 1.4, h - 150 + ly), 2)
    everywhere(volcano, 0)

    ridge(h - 38, 16, (62, 32, 62))

    def castle(u):
        col = (40, 22, 46)
        pygame.draw.rect(pano, col, (u - 90, h - 60, 180, 60))
        for tx, tw, th in ((-100, 34, 110), (-18, 30, 150), (64, 38, 125)):
            pygame.draw.rect(pano, col, (u + tx, h - th, tw, th))
            for bx in range(u + tx, u + tx + tw, 10):
                pygame.draw.rect(pano, col, (bx, h - th - 7, 6, 7))
            pygame.draw.rect(pano, (255, 205, 120), (u + tx + tw // 2 - 3, h - th + 22, 6, 9))
        pygame.draw.line(pano, col, (u - 3, h - 150), (u - 3, h - 178), 2)
        pygame.draw.polygon(pano, (200, 40, 50), [(u - 2, h - 178), (u + 18, h - 172), (u - 2, h - 166)])
    everywhere(castle, int(width * 0.5))
    return pano


GRASS = (78, 112, 60)
GRASS_DARK = (66, 98, 52)
STONE_LIGHT = (176, 164, 136)
STONE_DARK = (154, 143, 117)
RING = [(112, 102, 92), (98, 90, 82)]


def ground_depth_for_row(y):
    """How far away the flat ground is at a given screen row (the camera tilt never changes)."""
    r = (y - CY) / F
    ca, sa = math.cos(PITCH), math.sin(PITCH)
    den = r * ca + sa
    if den <= 1e-4:
        return 1e9
    z1 = CAM_UP * (ca - r * sa) / den
    return CAM_UP * sa + z1 * ca


def make_ground_gradient():
    surf = pygame.Surface((WIDTH, HEIGHT - HORIZON_Y - 1))
    for i in range(surf.get_height()):
        pygame.draw.line(surf, fog(GRASS, ground_depth_for_row(HORIZON_Y + 1 + i)), (0, i), (WIDTH, i))
    return surf


def make_grid(cell, half, keep):
    n = int(2 * half / cell)
    verts = [(-half + i * cell, -half + j * cell) for j in range(n + 1) for i in range(n + 1)]
    tiles = []
    for j in range(n):
        for i in range(n):
            idx = (j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i)
            corners = [verts[k] for k in idx]
            col = keep(i, j, corners)
            if col:
                tiles.append((idx, col))
    return verts, tiles


def build_scenery():
    rng = random.Random(11)
    boxes, torches = [], []
    stone, stone_top, bowl = (128, 118, 108), (150, 140, 128), (60, 50, 46)
    for i in range(16):
        a = i / 16 * 2 * math.pi
        x, z = math.sin(a) * 26.3, math.cos(a) * 26.3
        boxes.append(StaticBox(m_chain(m_trans(x, 1.6, z), m_roty(a), m_scale(1.3, 3.2, 1.3)), stone))
        boxes.append(StaticBox(m_chain(m_trans(x, 3.35, z), m_roty(a), m_scale(1.7, 0.35, 1.7)), stone_top))
        if i % 2 == 0:
            boxes.append(StaticBox(m_chain(m_trans(x, 3.7, z), m_roty(a), m_scale(0.7, 0.35, 0.7)), bowl))
            torches.append((x, 4.2, z))
    for _ in range(18):
        a, rr = rng.uniform(0, 2 * math.pi), rng.uniform(31, 52)
        x, z = math.sin(a) * rr, math.cos(a) * rr
        s = rng.uniform(0.8, 1.3)
        spin = rng.uniform(0, math.pi)
        leaf = mix((40, 110, 50), (80, 140, 60), rng.random())
        boxes.append(StaticBox(m_chain(m_trans(x, 1.3 * s, z), m_roty(spin), m_scale(0.8 * s, 2.6 * s, 0.8 * s)), (110, 74, 46)))
        boxes.append(StaticBox(m_chain(m_trans(x, 3.5 * s, z), m_roty(spin), m_scale(3.0 * s, 2.4 * s, 3.0 * s)), leaf))
        boxes.append(StaticBox(m_chain(m_trans(x, 5.1 * s, z), m_roty(spin + 0.5), m_scale(1.9 * s, 1.2 * s, 1.9 * s)),
                               shade(leaf, 1.15)))
    for _ in range(12):
        a, rr = rng.uniform(0, 2 * math.pi), rng.uniform(28, 46)
        s = rng.uniform(0.7, 1.6)
        boxes.append(StaticBox(m_chain(m_trans(math.sin(a) * rr, 0.4 * s, math.cos(a) * rr), m_roty(rng.uniform(0, 3)),
                                       m_scale(1.6 * s, 0.9 * s, 1.2 * s)), (120, 116, 108)))
    return boxes, torches


# --------------------------------------------------------------------------
# The game itself
# --------------------------------------------------------------------------
class Game:
    KEY = (255, 0, 255)

    def __init__(self):
        pygame.mixer.pre_init(22050, -16, 1, 512)
        pygame.init()
        pygame.display.set_caption("Dragon Slayer 3D")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()
        self.world = pygame.Surface((WIDTH, HEIGHT))
        self.shadow_layer = pygame.Surface((WIDTH, HEIGHT))
        self.shadow_layer.set_colorkey(self.KEY)
        self.shadow_layer.set_alpha(100)
        self.warn_layer = pygame.Surface((WIDTH, HEIGHT))
        self.warn_layer.set_colorkey(self.KEY)
        self.warn_layer.set_alpha(130)
        self.font_huge = make_font(84)
        self.font_big = make_font(46)
        self.font_med = make_font(28)
        self.font_small = make_font(20)
        self.font_tiny = make_font(16)
        self.sounds = Sounds()
        self.r = Renderer()
        self.pano = make_panorama()
        self.ground_grad = make_ground_gradient()
        self.scenery, self.torches = build_scenery()
        self.outer_verts, self.outer_tiles = make_grid(8.0, 64.0, self._outer_tile)
        self.inner_verts, self.inner_tiles = make_grid(3.5, 24.5, self._inner_tile)
        self.arena_edge = [(math.sin(i / 40 * 2 * math.pi) * 24.4, math.cos(i / 40 * 2 * math.pi) * 24.4) for i in range(40)]
        self.ring_quads = []
        for i in range(40):
            a0, a1 = i / 40 * 2 * math.pi, (i + 1) / 40 * 2 * math.pi
            self.ring_quads.append(([(math.sin(a0) * 23.9, math.cos(a0) * 23.9), (math.sin(a1) * 23.9, math.cos(a1) * 23.9),
                                     (math.sin(a1) * 25.2, math.cos(a1) * 25.2), (math.sin(a0) * 25.2, math.cos(a0) * 25.2)],
                                    RING[i % 2]))
        self.title_img = fire_text(self.font_huge, "DRAGON SLAYER 3D")
        self.win_img = fire_text(self.font_huge, "VICTORY!", top=(255, 255, 200), bottom=(240, 160, 30))
        self.lose_img = fire_text(self.font_huge, "DEFEATED...", top=(255, 170, 160), bottom=(150, 20, 30))
        self._text_cache = {}
        self.diff_index = 1
        self.best_times = {}
        self.title_t = 0.0
        self.title_dragon = Dragon(100, 1.0)
        self.title_dragon.set_state("show")
        self.title_dragon.x, self.title_dragon.z = 0.0, 0.0
        self.title_knight = Knight(5, x=0.0, z=-11.0)
        self.reset()
        self.state = "title"

    @staticmethod
    def _outer_tile(i, j, corners):
        cx = sum(c[0] for c in corners) / 4
        cz = sum(c[1] for c in corners) / 4
        if (i + j) % 2 == 1 and 18 < math.hypot(cx, cz) < 66:
            return GRASS_DARK
        return None

    @staticmethod
    def _inner_tile(i, j, corners):
        if all(math.hypot(x, z) < 24.4 for x, z in corners):
            base = STONE_LIGHT if (i + j) % 2 == 0 else STONE_DARK
            v = random.Random(i * 31 + j).randint(-5, 5)
            return (base[0] + v, base[1] + v, base[2] + v)
        return None

    @property
    def difficulty(self):
        return DIFF_ORDER[self.diff_index]

    def reset(self):
        d = DIFFICULTIES[self.difficulty]
        self.knight = Knight(d["hearts"])
        self.dragon = Dragon(d["dragon_hp"], d["speed"])
        self.bolts, self.fireballs, self.flames, self.meteors = [], [], [], []
        self.shockwaves, self.particles, self.potions, self.texts = [], [], [], []
        self.scorches = []
        self.shake = 0.0
        self.elapsed = 0.0
        self.end_t = 0.0
        self.banner = None
        self.potion_timer = d["potion_every"]
        self.power_ready_shown = False
        self.roll_taught = False
        self.new_best = False
        self.hp_trail = float(self.dragon.hp)
        self.tip = random.choice(TIPS)
        self.cam_yaw = math.atan2(self.dragon.x - self.knight.x, self.dragon.z - self.knight.z)
        self.update_camera(0.0)
        self.state = "playing"
        self.show_banner("A DRAGON APPEARS!", (255, 200, 80))

    # ---- main loop ---------------------------------------------------------
    def run(self):
        while True:
            dt = min(self.clock.tick(FPS) / 1000.0, 1 / 30)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return
                if self.handle_event(event) == "quit":
                    return
            self.update(dt)
            self.draw()
            pygame.display.flip()

    def get_controls(self):
        keys = pygame.key.get_pressed()
        dx = int(keys[pygame.K_RIGHT] or keys[pygame.K_d]) - int(keys[pygame.K_LEFT] or keys[pygame.K_a])
        dy = int(keys[pygame.K_DOWN] or keys[pygame.K_s]) - int(keys[pygame.K_UP] or keys[pygame.K_w])
        return dx, dy, bool(keys[pygame.K_SPACE])

    def handle_event(self, event):
        if event.type != pygame.KEYDOWN:
            return None
        key = event.key
        if self.state == "title":
            if key == pygame.K_ESCAPE:
                return "quit"
            if key in (pygame.K_LEFT, pygame.K_a):
                self.diff_index = (self.diff_index - 1) % len(DIFF_ORDER)
                self.sounds.play("select")
            elif key in (pygame.K_RIGHT, pygame.K_d):
                self.diff_index = (self.diff_index + 1) % len(DIFF_ORDER)
                self.sounds.play("select")
            elif key in (pygame.K_1, pygame.K_2, pygame.K_3):
                self.diff_index = key - pygame.K_1
                self.sounds.play("select")
            elif key in (pygame.K_SPACE, pygame.K_RETURN):
                self.reset()
                self.sounds.play("start")
            return None
        if key == pygame.K_ESCAPE:
            self.state = "title"
            return None
        if self.state == "playing":
            if key in (pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_x):
                dx, dy, _ = self.get_controls()
                self.knight.try_roll(self, dx, dy)
            elif key in (pygame.K_e, pygame.K_RETURN):
                self.knight.try_super(self)
            elif key == pygame.K_p:
                self.state = "paused"
        elif self.state == "paused":
            if key in (pygame.K_p, pygame.K_SPACE):
                self.state = "playing"
        elif self.state in ("win", "lose") and self.end_t > 1.2:
            if key in (pygame.K_SPACE, pygame.K_RETURN):
                self.reset()
                self.sounds.play("start")
        return None

    # ---- game events -------------------------------------------------------
    def show_banner(self, text, color, duration=2.2):
        self.banner = [text, color, duration, duration]

    def burst(self, pos, n, colors, speed=6.0, life=0.6, size=0.6, glow=True, gravity=0.0, drag=2.0):
        for _ in range(n):
            a = random.uniform(0, 2 * math.pi)
            b = random.uniform(-1, 1)
            c = math.sqrt(1 - b * b)
            v = random.uniform(0.3, 1.0) * speed
            self.particles.append(Particle(pos, (math.cos(a) * c * v, b * v, math.sin(a) * c * v),
                                           random.uniform(0.6, 1.0) * life, size * random.uniform(0.6, 1.2),
                                           random.choice(colors), gravity, glow, drag))

    def spawn_potion(self):
        a, rr = random.uniform(0, 2 * math.pi), random.uniform(6, 17)
        self.potions.append(Potion(math.sin(a) * rr, math.cos(a) * rr))

    def teach_roll(self):
        if not self.roll_taught:
            self.roll_taught = True
            self.show_banner("ROLL (SHIFT) THROUGH THE RING!", (255, 200, 120), 2.4)

    def on_phase_change(self, phase):
        if phase == 2:
            self.show_banner("THE DRAGON IS ENRAGED!", (255, 160, 60))
        else:
            self.show_banner("THE DRAGON IS FURIOUS!", (255, 80, 70))
        self.sounds.play("roar")
        self.shake = max(self.shake, 16)
        self.spawn_potion()

    def on_dragon_dying(self):
        for f in self.fireballs + self.flames:
            self.particles.append(Particle((f.x, f.y, f.z), (0, 1, 0), 0.4, 1.0, (120, 110, 100), glow=False))
        self.fireballs, self.flames, self.meteors, self.shockwaves = [], [], [], []
        self.sounds.play("roar")
        self.shake = max(self.shake, 18)

    def on_dragon_defeated(self):
        d = self.dragon
        self.state = "win"
        self.end_t = 0.0
        best = self.best_times.get(self.difficulty)
        self.new_best = best is None or self.elapsed < best
        if self.new_best:
            self.best_times[self.difficulty] = self.elapsed
        self.burst((d.x, d.y + 1, d.z), 160, FIRE_COLORS, speed=16, life=1.2, size=1.6)
        for _ in range(90):
            self.particles.append(Particle((d.x, d.y + 1, d.z),
                                           (random.uniform(-5, 5), random.uniform(8, 16), random.uniform(-5, 5)),
                                           3.0, 0.22, random.choice(GOLD_COLORS), gravity=14, glow=False))
        self.scorches.append((d.x, d.z, 6.0))
        self.shake = max(self.shake, 30)
        self.sounds.play("explode")
        self.sounds.play("win")
        self.show_banner("THE DRAGON IS DEFEATED!", (255, 230, 120), 2.5)

    def on_knight_died(self):
        self.state = "lose"
        self.end_t = 0.0
        self.dragon.set_state("gloat")
        self.sounds.play("lose")

    def meteor_explode(self, m):
        self.burst((m.tx, 0.6, m.tz), 36, FIRE_COLORS, speed=10, life=0.6, size=1.3)
        self.burst((m.tx, 0.6, m.tz), 12, [(90, 80, 75), (60, 55, 50)], speed=6, life=0.8, size=0.6, glow=False, gravity=8)
        self.scorches.append((m.tx, m.tz, 2.2))
        self.scorches = self.scorches[-30:]
        self.shake = max(self.shake, 8)
        self.sounds.play("explode")
        k = self.knight
        if self.state == "playing" and math.hypot(k.x - m.tx, k.z - m.tz) < m.RADIUS + k.RADIUS:
            k.hurt(self)

    def hit_dragon(self, bolt):
        d = self.dragon
        p = self.r.project(bolt.x, bolt.y, bolt.z)
        sx, sy = (p[0], p[1]) if p else (CX, CY)
        if self.state != "playing" or not d.hittable():
            self.burst((bolt.x, bolt.y, bolt.z), 5, [(200, 200, 210), (255, 255, 255)], speed=5, life=0.25, size=0.3)
            self.sounds.play("clink")
            return
        crit = not bolt.power and random.random() < 0.12
        dmg = bolt.damage * (2 if crit else 1)
        d.take_damage(dmg, self)
        if bolt.power:
            self.texts.append(FloatText(self.font_big, "%d!" % dmg, (255, 220, 90), sx, sy - 10, 1.2, 50))
            self.burst((bolt.x, bolt.y, bolt.z), 60, GOLD_COLORS + FIRE_COLORS, speed=14, life=0.8, size=1.2)
            self.shake = max(self.shake, 14)
            self.sounds.play("explode")
        else:
            self.knight.power = min(100.0, self.knight.power + 3.0)
            col = (255, 220, 60) if crit else (255, 255, 255)
            text = "%d CRIT!" % dmg if crit else str(dmg)
            self.texts.append(FloatText(self.font_small if crit else self.font_tiny, text, col,
                                        sx + random.uniform(-10, 10), sy))
            self.burst((bolt.x, bolt.y, bolt.z), 6, SPARK_COLORS, speed=6, life=0.3, size=0.4)
            self.sounds.play("hit")

    # ---- updating ----------------------------------------------------------
    def update_camera(self, dt):
        k, d = self.knight, self.dragon
        if not (d.state == "swoop" and not d.dead):
            dx, dz = d.x - k.x, d.z - k.z
            if dx * dx + dz * dz > 1.0:
                desired = math.atan2(dx, dz)
                self.cam_yaw += wrap_angle(desired - self.cam_yaw) * (min(1.0, dt * 3.5) if dt else 1.0)
        s, c = math.sin(self.cam_yaw), math.cos(self.cam_yaw)
        self.cam_fwd = (s, c)
        self.cam_right = (c, -s)
        self.cam_pos = (k.x - s * CAM_BACK, CAM_UP, k.z - c * CAM_BACK)

    def update(self, dt):
        self.shake = max(0.0, self.shake - dt * 30)
        if self.banner:
            self.banner[2] -= dt
            if self.banner[2] <= 0:
                self.banner = None
        if self.state == "title":
            self.title_t += dt
            self.title_dragon.update(dt, self)
            self.title_knight.t += dt
            return
        if self.state == "paused":
            return

        playing = self.state == "playing"
        d, k = self.dragon, self.knight
        if playing and d.state != "dying":
            self.elapsed += dt
        k.update(dt, self.get_controls() if playing else (0, 0, False), self)
        d.update(dt, self)
        self.update_camera(dt)

        for group in (self.bolts, self.fireballs, self.flames, self.meteors, self.shockwaves, self.potions):
            for obj in group:
                obj.update(dt, self)
        self.collisions()
        self.bolts = [b for b in self.bolts if b.alive]
        self.fireballs = [f for f in self.fireballs if f.alive]
        self.flames = [f for f in self.flames if f.alive]
        self.meteors = [m for m in self.meteors if m.alive]
        self.shockwaves = [w for w in self.shockwaves if w.alive]
        self.potions = [p for p in self.potions if p.alive]
        self.particles = [p for p in self.particles if p.update(dt)][-900:]
        self.texts = [t for t in self.texts if t.update(dt)]

        if random.random() < 0.3:  # torch fire
            tx, ty, tz = random.choice(self.torches)
            self.particles.append(Particle((tx + random.uniform(-0.2, 0.2), ty, tz + random.uniform(-0.2, 0.2)),
                                           (0, random.uniform(1.5, 3), 0), 0.5, 0.35, random.choice(FIRE_COLORS)))

        if self.hp_trail > d.hp:
            self.hp_trail = max(float(d.hp), self.hp_trail - max(30.0, (self.hp_trail - d.hp) * 2.5) * dt)

        if playing and k.hp < k.max_hp and d.state not in ("intro", "dying"):
            self.potion_timer -= dt
            if self.potion_timer <= 0:
                self.potion_timer = DIFFICULTIES[self.difficulty]["potion_every"]
                self.spawn_potion()

        if playing and k.power >= 100 and not self.power_ready_shown:
            self.power_ready_shown = True
            self.show_banner("DRAGON-BANE READY!  PRESS E", (255, 220, 90), 1.8)
            self.sounds.play("ready")

        if self.state in ("win", "lose"):
            self.end_t += dt
        if self.state == "win" and random.random() < dt * 1.6:
            colors = random.choice([SPARK_COLORS, GOLD_COLORS, [(255, 120, 200), (255, 200, 240)],
                                    [(120, 255, 140), (220, 255, 220)]])
            a = random.uniform(0, 2 * math.pi)
            self.burst((d.x + math.sin(a) * 10, random.uniform(12, 20), d.z + math.cos(a) * 10), 50, colors,
                       speed=9, life=1.2, size=0.7, gravity=3, drag=1.5)
            self.sounds.play("hit")

    def collisions(self):
        k, d = self.knight, self.dragon
        if not d.dead:
            spheres = d.hit_spheres()
            for b in self.bolts:
                if not b.alive:
                    continue
                for (sx, sy, sz), rad in spheres:
                    rr = rad + b.radius
                    if (b.x - sx) ** 2 + (b.y - sy) ** 2 + (b.z - sz) ** 2 < rr * rr:
                        b.alive = False
                        self.hit_dragon(b)
                        break

        if self.state != "playing" or d.state == "dying" or d.dead:
            return
        hx, hy, hz = k.chest()
        if k.can_be_hit():
            for f in self.fireballs:
                rr = f.radius + k.RADIUS
                if f.alive and (f.x - hx) ** 2 + (f.y - hy) ** 2 + (f.z - hz) ** 2 < rr * rr:
                    f.alive = False
                    self.burst((f.x, f.y, f.z), 12, FIRE_COLORS, speed=6, life=0.4, size=0.8)
                    k.hurt(self)
                    break
        if k.can_be_hit():
            for fl in self.flames:
                if fl.hazard and fl.y < 2.6:
                    rr = 0.45 + 0.9 * fl.age / fl.LIFE + k.RADIUS
                    if (fl.x - hx) ** 2 + (fl.z - hz) ** 2 < rr * rr:
                        k.hurt(self)
                        break
        if k.can_be_hit():
            for w in self.shockwaves:
                if abs(math.hypot(k.x - w.x, k.z - w.z) - w.r) < 0.8:
                    k.hurt(self)
                    break
        if k.can_be_hit() and d.contact_hit(k):
            k.hurt(self)

        for p in self.potions:
            if p.landed and not k.dead and math.hypot(p.x - k.x, p.z - k.z) < 1.5:
                p.alive = False
                if k.hp < k.max_hp:
                    k.hp += 1
                    self.texts.append(FloatText(self.font_small, "+1 HEART", (255, 120, 140), CX, HEIGHT - 190, 1.2, 50))
                self.burst((p.x, 0.8, p.z), 20, [(255, 90, 120), (255, 200, 220)], speed=5, life=0.6, size=0.5)
                self.sounds.play("heal")

    # ---- drawing -----------------------------------------------------------
    def cached_text(self, font, text, color):
        key = (id(font), text, color)
        img = self._text_cache.get(key)
        if img is None:
            img = outlined_text(font, text, color)
            self._text_cache[key] = img
        return img

    def draw_ground(self, w):
        r = self.r
        # faraway sky and mountains, turned to match the camera
        pw = self.pano.get_width()
        start = int(r.yaw * F - CX) % pw
        w.blit(self.pano, (0, 0), (start, 0, min(WIDTH, pw - start), HORIZON_Y + 1))
        if pw - start < WIDTH:
            w.blit(self.pano, (pw - start, 0), (0, 0, WIDTH - (pw - start), HORIZON_Y + 1))
        w.blit(self.ground_grad, (0, HORIZON_Y + 1))
        # grass and the stone arena floor
        self.draw_tiles(w, self.outer_verts, self.outer_tiles)
        r.ground_poly(w, self.arena_edge, fog(STONE_LIGHT, r.to_cam(0, 0, 0)[2]))
        self.draw_tiles(w, self.inner_verts, self.inner_tiles)
        for quad, col in self.ring_quads:
            cs = r.to_cam(quad[0][0], 0, quad[0][1])
            r.ground_poly(w, quad, fog(col, cs[2]))

    def draw_tiles(self, w, verts, tiles):
        r = self.r
        cam = [r.to_cam(x, 0.0, z) for x, z in verts]
        scr = [(CX + F * c[0] / c[2], CY - F * c[1] / c[2]) if c[2] >= NEAR else None for c in cam]
        poly = pygame.draw.polygon
        for idx, col in tiles:
            a, b, c, d = idx
            pa, pb, pc, pd = scr[a], scr[b], scr[c], scr[d]
            if pa and pb and pc and pd:
                if (pa[0] < 0 and pb[0] < 0 and pc[0] < 0 and pd[0] < 0) or \
                   (pa[0] > WIDTH and pb[0] > WIDTH and pc[0] > WIDTH and pd[0] > WIDTH) or \
                   (pa[1] > HEIGHT and pb[1] > HEIGHT and pc[1] > HEIGHT and pd[1] > HEIGHT):
                    continue
                depth = (cam[a][2] + cam[b][2] + cam[c][2] + cam[d][2]) * 0.25
                poly(w, fog(col, depth), (pa, pb, pc, pd))
            elif pa or pb or pc or pd:
                cs = clip_near([cam[a], cam[b], cam[c], cam[d]])
                if len(cs) >= 3:
                    poly(w, col, [(CX + F * q[0] / q[2], CY - F * q[1] / q[2]) for q in cs])

    def draw_layer(self, w, layer, painters):
        layer.fill(self.KEY)
        dirty = None
        for paint in painters:
            rect = paint(layer)
            if rect:
                dirty = rect if dirty is None else dirty.union(rect)
        if dirty:
            dirty = dirty.clip(layer.get_rect())
            w.blit(layer, dirty.topleft, dirty)

    def draw_scene(self, w, dragon, knight, active=True):
        r = self.r
        self.draw_ground(w)

        if active:
            shadows = [lambda L, s=s: r.ground_ellipse(L, s[0], s[1], s[2], s[2] * 0.8, (20, 12, 8), yaw=s[0])
                       for s in self.scorches]
        else:
            shadows = []
        if not dragon.dead:
            shadows.append(lambda L: dragon.draw_shadow(r, L))
        shadows.append(lambda L: knight.draw_shadow(r, L))
        if active:
            shadows += [lambda L, p=p: p.draw_shadow(r, L) for p in self.potions]
            shadows += [lambda L, m=m: m.draw_shadow(r, L) for m in self.meteors]
            shadows += [lambda L, f=f: r.ground_ellipse(L, f.x, f.z, 0.45, 0.45, (0, 0, 0), n=8)
                        for f in self.fireballs]
        self.draw_layer(w, self.shadow_layer, shadows)

        if active:
            warnings = [lambda L, m=m: m.draw_decal(r, L) for m in self.meteors]
            warnings += [lambda L, s=s: s.draw_decal(r, L) for s in self.shockwaves]
            warnings.append(lambda L: dragon.draw_decal(r, L))
            self.draw_layer(w, self.warn_layer, warnings)

        near_cut = CAM_BACK - 0.5   # hide scenery that would block the view of the knight
        for box in self.scenery:
            r.add_static(box, near_cut)
        for tx, ty, tz in self.torches:
            r.add_glow((tx, ty, tz), 1.3 + 0.15 * math.sin(self.title_t * 9 + tx), (255, 140, 40))
        dragon.draw(r)
        knight.draw(r)
        if active:
            for group in (self.potions, self.meteors, self.shockwaves, self.flames, self.fireballs,
                          self.bolts, self.particles):
                for obj in group:
                    obj.draw(r)
        r.flush(w)
        if active:
            for t in self.texts:
                t.draw(w)

    def draw(self):
        if self.state == "title":
            self.draw_title()
            return
        self.title_t += 1 / FPS  # keeps the torches flickering
        self.r.set_camera(self.cam_pos, self.cam_yaw)
        w = self.world
        self.draw_scene(w, self.dragon, self.knight)

        self.screen.fill((0, 0, 0))
        ox = random.uniform(-self.shake, self.shake) if self.shake > 0 else 0
        oy = random.uniform(-self.shake, self.shake) if self.shake > 0 else 0
        self.screen.blit(w, (int(ox), int(oy)))
        self.draw_hud()

        end_screen = self.state in ("win", "lose") and self.end_t > 1.2
        if self.banner and not end_screen:
            text, color, left, total = self.banner
            a = clamp(min(left / 0.4, (total - left) / 0.2), 0, 1)
            img = self.cached_text(self.font_big, text, color)
            img.set_alpha(int(255 * a))
            self.screen.blit(img, img.get_rect(center=(WIDTH / 2, 250)))

        if self.state == "paused":
            self.dim(150)
            img = self.cached_text(self.font_huge, "PAUSED", (255, 255, 255))
            self.screen.blit(img, img.get_rect(center=(WIDTH / 2, 280)))
            draw_text(self.screen, self.font_small, "Press P to keep fighting  ·  ESC for menu",
                      (230, 230, 240), (WIDTH / 2, 360))
        elif self.state == "win" and self.end_t > 1.2:
            self.draw_win()
        elif self.state == "lose" and self.end_t > 1.2:
            self.draw_lose()

    def dim(self, alpha, color=(0, 0, 0)):
        veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        veil.fill((*color, alpha))
        self.screen.blit(veil, (0, 0))

    def draw_hud(self):
        s = self.screen
        d, k = self.dragon, self.knight

        bw, bh = 560, 22
        bx, by = (WIDTH - bw) // 2, 16
        pygame.draw.rect(s, (20, 10, 14), (bx - 4, by - 4, bw + 8, bh + 8), border_radius=8)
        pygame.draw.rect(s, (60, 30, 36), (bx, by, bw, bh), border_radius=5)
        trail_w = int(bw * self.hp_trail / d.max_hp)
        if trail_w > 0:
            pygame.draw.rect(s, (255, 235, 170), (bx, by, trail_w, bh), border_radius=5)
        fill_w = int(bw * d.hp / d.max_hp)
        col = {1: (80, 200, 90), 2: (240, 140, 40), 3: (220, 40, 60)}[d.phase]
        if fill_w > 0:
            pygame.draw.rect(s, col, (bx, by, fill_w, bh), border_radius=5)
            pygame.draw.rect(s, shade(col, 1.3), (bx + 4, by + 3, max(0, fill_w - 8), 4), border_radius=2)
        for frac in (1 / 3, 2 / 3):
            x = bx + int(bw * frac)
            pygame.draw.line(s, (20, 10, 14), (x, by), (x, by + bh - 1), 2)
        draw_text(s, self.font_tiny, DRAGON_NAME, (255, 255, 255), (WIDTH / 2, by + bh / 2 + 1))

        draw_text(s, self.font_small, fmt_time(self.elapsed), (255, 255, 255), (WIDTH - 20, 27), anchor="midright")
        draw_text(s, self.font_small, self.difficulty, DIFFICULTIES[self.difficulty]["color"], (20, 27), anchor="midleft")

        for i in range(k.max_hp):
            filled = i < k.hp
            draw_heart(s, 30 + i * 34, HEIGHT - 30, 24, (235, 45, 70) if filled else (70, 55, 60))
            if filled:
                pygame.draw.circle(s, (255, 190, 200), (30 + i * 34 - 6, HEIGHT - 35), 3)

        pw, ph = 200, 16
        px, py = WIDTH - pw - 24, HEIGHT - 32
        draw_text(s, self.font_tiny, "DRAGON-BANE", (255, 220, 140), (px, py - 13), anchor="midleft")
        pygame.draw.rect(s, (20, 14, 10), (px - 3, py - 3, pw + 6, ph + 6), border_radius=6)
        fill = int(pw * k.power / 100)
        full = k.power >= 100
        if fill > 0:
            c = mix((255, 190, 50), (255, 255, 210), 0.5 + 0.5 * math.sin(k.t * 10)) if full else (225, 165, 40)
            pygame.draw.rect(s, c, (px, py, fill, ph), border_radius=4)
        if full:
            draw_text(s, self.font_tiny, "PRESS E!", (60, 30, 0), (px + pw / 2, py + ph / 2), shadow=False)

        if self.state == "playing" and self.elapsed < 9:
            draw_text(s, self.font_tiny,
                      "Move: Arrows/WASD  ·  Shoot: hold SPACE  ·  Roll: SHIFT  ·  Super: E  ·  Pause: P",
                      (240, 240, 250), (WIDTH / 2, HEIGHT - 64))

    def draw_win(self):
        s = self.screen
        self.dim(120)
        s.blit(self.win_img, self.win_img.get_rect(center=(WIDTH / 2, 200)))
        draw_text(s, self.font_med, "You defeated Scorchmaw the Dragon!", (255, 240, 200), (WIDTH / 2, 280))
        k = self.knight
        draw_text(s, self.font_small, "Time: %s   ·   Hearts left: %d / %d   ·   %s"
                  % (fmt_time(self.elapsed), k.hp, k.max_hp, self.difficulty), (230, 230, 240), (WIDTH / 2, 325))
        if self.new_best:
            c = mix((255, 220, 80), (255, 255, 255), 0.5 + 0.5 * math.sin(self.end_t * 8))
            draw_text(s, self.font_med, "NEW BEST TIME!", c, (WIDTH / 2, 370))
        draw_text(s, self.font_small, "Press SPACE to play again   ·   ESC for menu", (255, 255, 255), (WIDTH / 2, 430))

    def draw_lose(self):
        s = self.screen
        self.dim(130, (40, 0, 0))
        s.blit(self.lose_img, self.lose_img.get_rect(center=(WIDTH / 2, 200)))
        pct = int(math.ceil(100 * self.dragon.hp / self.dragon.max_hp))
        if pct <= 50:
            msg = "The dragon had only %d%% health left. You can do it!" % pct
        else:
            msg = "The dragon still has %d%% health. Try again!" % pct
        draw_text(s, self.font_med, msg, (255, 225, 215), (WIDTH / 2, 280))
        draw_text(s, self.font_small, "Tip: " + self.tip, (255, 220, 140), (WIDTH / 2, 325))
        draw_text(s, self.font_small, "Press SPACE to try again   ·   ESC for menu", (255, 255, 255), (WIDTH / 2, 400))

    def draw_title(self):
        s = self.screen
        yaw = self.title_t * 0.18 + 0.4    # the camera slowly circles the dragon
        self.r.set_camera((-math.sin(yaw) * 25, CAM_UP + 0.8, -math.cos(yaw) * 25), yaw)
        self.draw_scene(s, self.title_dragon, self.title_knight, active=False)

        bob = math.sin(self.title_t * 2) * 4
        s.blit(self.title_img, self.title_img.get_rect(center=(WIDTH / 2, 78 + bob)))
        draw_text(s, self.font_med, "Defeat the dragon and save the kingdom!", (255, 235, 200), (WIDTH / 2, 148))

        panel = pygame.Surface((640, 210), pygame.SRCALPHA)
        pygame.draw.rect(panel, (12, 8, 24, 185), panel.get_rect(), border_radius=18)
        s.blit(panel, ((WIDTH - 640) // 2, 400))
        draw_text(s, self.font_tiny, "CHOOSE DIFFICULTY  (LEFT / RIGHT)", (200, 190, 220), (WIDTH / 2, 422))
        for i, name in enumerate(DIFF_ORDER):
            x = WIDTH / 2 + (i - 1) * 170
            selected = i == self.diff_index
            col = DIFFICULTIES[name]["color"] if selected else (130, 120, 140)
            rr = draw_text(s, self.font_med if selected else self.font_small, name, col, (x, 456))
            if selected:
                pygame.draw.rect(s, col, rr.inflate(26, 10), 2, border_radius=10)
        d = DIFFICULTIES[self.difficulty]
        info = "%d hearts  ·  dragon has %d health" % (d["hearts"], d["dragon_hp"])
        best = self.best_times.get(self.difficulty)
        if best is not None:
            info += "  ·  best time %s" % fmt_time(best)
        draw_text(s, self.font_tiny, info, (225, 220, 235), (WIDTH / 2, 490))
        pulse = 0.5 + 0.5 * math.sin(self.title_t * 4)
        draw_text(s, self.font_med, "Press SPACE to start", mix((255, 200, 80), (255, 255, 255), pulse), (WIDTH / 2, 532))
        draw_text(s, self.font_tiny, "Move: Arrows / WASD   ·   Shoot: hold SPACE   ·   Dodge roll: SHIFT",
                  (215, 215, 230), (WIDTH / 2, 570))
        draw_text(s, self.font_tiny, "Super shot: E (when the gold meter is full)   ·   Pause: P   ·   Quit: ESC",
                  (215, 215, 230), (WIDTH / 2, 592))


def main():
    game = Game()
    try:
        game.run()
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
