#!/usr/bin/env python3
"""
DRAGON SLAYER
=============
A knight-versus-dragon boss battle made with pygame.

How to play
-----------
  Move ............ Arrow keys or W A S D
  Shoot ........... Hold SPACE (your sword fires magic beams)
  Dodge roll ...... SHIFT or X  (nothing can hurt you while you roll!)
  Dragon-Bane ..... E when the gold meter is full: a giant super shot
  Pause ........... P
  Menu / quit ..... ESC

The dragon changes colour and gets angrier as it gets hurt:
  Green  - fireballs and fire breath
  Orange - adds swooping dives (watch for the red lane!)
  Red    - adds meteor showers (watch for the red circles!)

Red potions give you a heart back.

Run it with:   python3 dragon_slayer.py
(Needs pygame:  pip3 install pygame)
"""

import array
import math
import random

import pygame

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
WIDTH, HEIGHT = 960, 640
FPS = 60
HORIZON = 300            # where the sky meets the ground
FIELD_TOP = 350          # the knight can walk inside this box
FIELD_BOTTOM = 615
FIELD_LEFT = 40
FIELD_RIGHT = WIDTH - 40

DIFFICULTIES = {
    "Easy":   {"hearts": 8, "dragon_hp": 320, "speed": 0.8, "potion_every": 14, "color": (120, 225, 120)},
    "Normal": {"hearts": 5, "dragon_hp": 480, "speed": 1.0, "potion_every": 20, "color": (245, 210, 90)},
    "Hard":   {"hearts": 3, "dragon_hp": 620, "speed": 1.2, "potion_every": 28, "color": (245, 95, 80)},
}
DIFF_ORDER = ["Easy", "Normal", "Hard"]

DRAGON_NAME = "SCORCHMAW THE DRAGON"

# One colour set per phase: the dragon changes colour as it gets angrier.
DRAGON_PALETTES = {
    1: {"body": (64, 150, 84), "belly": (226, 206, 128), "wing": (38, 98, 64),
        "bone": (28, 66, 42), "horn": (236, 226, 196), "eye": (255, 220, 60)},
    2: {"body": (214, 112, 40), "belly": (252, 222, 140), "wing": (150, 64, 30),
        "bone": (100, 40, 18), "horn": (240, 230, 200), "eye": (255, 240, 120)},
    3: {"body": (150, 28, 56), "belly": (240, 160, 104), "wing": (86, 16, 44),
        "bone": (56, 10, 28), "horn": (250, 236, 210), "eye": (255, 70, 40)},
}

FIRE_COLORS = [(255, 220, 90), (255, 150, 40), (240, 90, 20), (255, 240, 150)]
FLAME_COLORS = [(255, 245, 180), (255, 210, 80), (255, 150, 30),
                (235, 90, 20), (170, 50, 20), (90, 30, 20)]
SPARK_COLORS = [(120, 180, 255), (200, 230, 255), (255, 255, 255)]
GOLD_COLORS = [(255, 215, 70), (255, 240, 150), (230, 170, 40)]

TIPS = [
    "Roll with SHIFT to pass right through fire!",
    "A red lane on the ground means the dragon is about to swoop.",
    "Red circles on the ground mean meteors are falling there.",
    "Fill the gold meter, then press E for a giant Dragon-Bane shot.",
    "Grab the red potions to get a heart back.",
    "Keep moving! Standing still makes you an easy target.",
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
    sprite = glow_sprite(radius, color)
    r = sprite.get_width() // 2
    surf.blit(sprite, (int(x) - r, int(y) - r), special_flags=pygame.BLEND_ADD)


def draw_shadow(surf, x, y, w, h, alpha=90):
    w, h = max(2, int(w)), max(2, int(h))
    sh = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.ellipse(sh, (0, 0, 0, int(alpha)), sh.get_rect())
    surf.blit(sh, (int(x - w / 2), int(y - h / 2)))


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
        pygame.draw.polygon(surf, col, [(x - sz * 0.5, y - sz * 0.04),
                                        (x + sz * 0.5, y - sz * 0.04),
                                        (x, y + sz * 0.46)])
    shape(size + 5, outline)
    shape(size, color)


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
                "shoot": self._make(self._tone(1250, 620, 0.07, 0.09)),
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
# Particles, floating numbers and projectiles
# --------------------------------------------------------------------------
class Particle:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "size", "color", "gravity", "glow", "drag")

    def __init__(self, x, y, vx, vy, life, size, color, gravity=0.0, glow=False, drag=0.0):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.life = self.max_life = life
        self.size, self.color = size, color
        self.gravity, self.glow, self.drag = gravity, glow, drag

    def update(self, dt):
        self.life -= dt
        if self.drag:
            f = max(0.0, 1.0 - self.drag * dt)
            self.vx *= f
            self.vy *= f
        self.vy += self.gravity * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        return self.life > 0

    def draw(self, surf):
        k = self.life / self.max_life
        if self.glow:
            draw_glow(surf, self.x, self.y, self.size * (0.4 + 0.6 * k), self.color)
        else:
            pygame.draw.circle(surf, self.color, (int(self.x), int(self.y)), max(1, int(self.size * k)))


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
    """The knight's magic sword beam (or the giant Dragon-Bane star)."""

    def __init__(self, x, y, power=False):
        self.x, self.y = x, y
        self.power = power
        self.vy = -560.0 if power else -840.0
        self.radius = 24 if power else 6
        self.damage = 45 if power else 4
        self.alive = True
        self.t = 0.0

    def update(self, dt, game):
        self.t += dt
        self.y += self.vy * dt
        if self.y < -60:
            self.alive = False
        if self.power and random.random() < 0.8:
            game.particles.append(Particle(self.x + random.uniform(-14, 14), self.y + random.uniform(0, 20),
                                           random.uniform(-40, 40), random.uniform(40, 120),
                                           0.5, 8, random.choice(GOLD_COLORS), glow=True))

    def draw(self, surf):
        if self.power:
            draw_glow(surf, self.x, self.y, 60, (255, 170, 40))
            draw_glow(surf, self.x, self.y, 32, (255, 240, 170))
            pts = []
            for i in range(10):
                a = self.t * 8 + i * math.pi / 5
                r = 22 if i % 2 == 0 else 9
                pts.append((self.x + math.cos(a) * r, self.y + math.sin(a) * r))
            pygame.draw.polygon(surf, (255, 250, 220), pts)
        else:
            draw_glow(surf, self.x, self.y, 16, (70, 140, 255))
            pygame.draw.line(surf, (200, 230, 255), (self.x, self.y - 10), (self.x, self.y + 12), 4)
            pygame.draw.line(surf, (255, 255, 255), (self.x, self.y - 8), (self.x, self.y + 8), 2)


class Fireball:
    def __init__(self, x, y, vx, vy, radius=13):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.radius = radius
        self.alive = True

    def update(self, dt, game):
        self.x += self.vx * dt
        self.y += self.vy * dt
        if random.random() < 0.7:
            game.particles.append(Particle(self.x + random.uniform(-5, 5), self.y + random.uniform(-5, 5),
                                           -self.vx * 0.1 + random.uniform(-20, 20),
                                           -self.vy * 0.1 + random.uniform(-20, 20),
                                           0.35, self.radius * 0.9, random.choice(FIRE_COLORS), glow=True))
        if self.x < -60 or self.x > WIDTH + 60 or self.y > HEIGHT + 60 or self.y < -120:
            self.alive = False

    def draw(self, surf):
        draw_glow(surf, self.x, self.y, self.radius * 2.6, (255, 110, 20))
        pygame.draw.circle(surf, (255, 150, 40), (self.x, self.y), self.radius)
        pygame.draw.circle(surf, (255, 230, 120), (self.x, self.y), self.radius * 0.6)
        pygame.draw.circle(surf, (255, 255, 230), (self.x, self.y), self.radius * 0.3)


class Flame:
    """One puff of the dragon's fire breath. Lots of them make a stream of fire."""
    LIFE = 1.45

    def __init__(self, x, y, vx, vy):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.age = 0.0
        self.alive = True

    @property
    def radius(self):
        return 7 + 20 * (self.age / self.LIFE)

    @property
    def hazard(self):
        return self.age < self.LIFE * 0.8

    def update(self, dt, game):
        self.age += dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.age >= self.LIFE:
            self.alive = False

    def draw(self, surf):
        k = self.age / self.LIFE
        draw_glow(surf, self.x, self.y, self.radius * 1.5, FLAME_COLORS[min(5, int(k * 6))])


class Meteor:
    """A flaming rock that falls on a red warning circle."""
    FALL = 1.2

    def __init__(self, tx, ty):
        self.tx, self.ty = tx, ty
        self.sx = tx + random.uniform(-160, 160)
        self.t = 0.0
        self.alive = True

    def pos(self):
        k = clamp(self.t / self.FALL, 0, 1) ** 2
        return lerp(self.sx, self.tx, k), lerp(-80, self.ty, k)

    def update(self, dt, game):
        self.t += dt
        x, y = self.pos()
        if y > -40 and random.random() < 0.8:
            game.particles.append(Particle(x + random.uniform(-6, 6), y, random.uniform(-20, 20),
                                           random.uniform(-80, -30), 0.4, 10,
                                           random.choice(FIRE_COLORS), glow=True))
        if self.t >= self.FALL:
            self.alive = False
            game.meteor_explode(self)

    def draw_warning(self, surf):
        k = clamp(self.t / self.FALL, 0, 1)
        w, h = 116, 60
        sh = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.ellipse(sh, (255, 60, 30, 90 + int(90 * k)), (0, 0, w, h), 3)
        iw, ih = int(w * k), int(h * k)
        if iw > 4 and ih > 4:
            pygame.draw.ellipse(sh, (255, 80, 30, 50 + int(70 * k)), ((w - iw) // 2, (h - ih) // 2, iw, ih))
        surf.blit(sh, (int(self.tx - w / 2), int(self.ty - h / 2)))

    def draw(self, surf):
        x, y = self.pos()
        if y < -40:
            return
        draw_glow(surf, x, y, 40, (255, 100, 20))
        pygame.draw.circle(surf, (90, 40, 30), (x, y), 13)
        pygame.draw.circle(surf, (255, 150, 50), (x, y), 13, 3)
        pygame.draw.circle(surf, (255, 230, 150), (x - 3, y - 3), 4)


class Potion:
    """A healing potion that floats down from the sky."""

    def __init__(self, x, ty):
        self.x, self.ty = x, ty
        self.y = -30.0
        self.t = 0.0
        self.landed = False
        self.life = 12.0
        self.alive = True

    def update(self, dt, game):
        self.t += dt
        if not self.landed:
            self.y += 230 * dt
            if self.y >= self.ty:
                self.y = self.ty
                self.landed = True
        else:
            self.life -= dt
            if self.life <= 0:
                self.alive = False

    def draw_shadow(self, surf):
        k = clamp(1.0 - (self.ty - self.y) / 600, 0.2, 1.0)
        draw_shadow(surf, self.x, self.ty + 2, 26 * k, 9 * k, 80 * k)

    def draw(self, surf):
        if self.landed and self.life < 3 and int(self.life * 8) % 2 == 0:
            return  # blink before it disappears
        bob = math.sin(self.t * 4) * 3 if self.landed else 0
        x, y = self.x, self.y - 16 + bob
        draw_glow(surf, x, y, 28, (170, 30, 50))
        pygame.draw.rect(surf, (210, 235, 255), (x - 4, y - 19, 8, 10))
        pygame.draw.rect(surf, (130, 80, 40), (x - 5, y - 23, 10, 5))
        pygame.draw.circle(surf, (230, 40, 60), (x, y), 11)
        pygame.draw.circle(surf, (210, 235, 255), (x, y), 11, 2)
        pygame.draw.circle(surf, (255, 255, 255), (x - 4, y - 4), 3)


# --------------------------------------------------------------------------
# The hero
# --------------------------------------------------------------------------
class Knight:
    RADIUS = 13
    ROLL_TIME = 0.3

    def __init__(self, hearts, x=WIDTH / 2, y=FIELD_BOTTOM - 30):
        self.x, self.y = x, y
        self.max_hp = self.hp = hearts
        self.speed = 285.0
        self.shoot_cd = 0.0
        self.roll_time = 0.0
        self.roll_cd = 0.0
        self.roll_dir = (1.0, 0.0)
        self.invuln = 0.0
        self.power = 0.0
        self.walk = 0.0
        self.facing = 1
        self.moving = False
        self.dead = False
        self.dead_time = 0.0
        self.t = 0.0
        self.swing = 0.0
        self.surf = pygame.Surface((90, 120), pygame.SRCALPHA)

    @property
    def cy(self):
        """Middle of the knight's body (used to check if something hits them)."""
        return self.y - 40

    def sword_tip(self):
        return self.x + 22 * self.facing, self.y - 106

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
            self.x += self.roll_dir[0] * 650 * dt
            self.y += self.roll_dir[1] * 650 * dt
            if random.random() < 0.6:
                game.particles.append(Particle(self.x + random.uniform(-10, 10), self.y,
                                               random.uniform(-30, 30), random.uniform(-40, -10),
                                               0.4, 6, (150, 130, 95), drag=2))
        else:
            length = math.hypot(dx, dy)
            self.moving = length > 0
            if self.moving:
                self.x += dx / length * self.speed * dt
                self.y += dy / length * self.speed * dt
                self.walk += dt * 13
                if dx:
                    self.facing = 1 if dx > 0 else -1
            if fire and self.shoot_cd <= 0:
                self.shoot(game)
        self.x = clamp(self.x, FIELD_LEFT, FIELD_RIGHT)
        self.y = clamp(self.y, FIELD_TOP, FIELD_BOTTOM)

    def shoot(self, game):
        self.shoot_cd = 0.19
        self.swing = 1.0
        x, y = self.sword_tip()
        game.bolts.append(Bolt(x, y))
        game.sounds.play("shoot")

    def try_roll(self, game, dx, dy):
        if self.dead or self.roll_time > 0 or self.roll_cd > 0:
            return
        length = math.hypot(dx, dy)
        if length == 0:
            dx, dy, length = self.facing, 0.0, 1.0
        self.roll_dir = (dx / length, dy / length)
        self.roll_time = self.ROLL_TIME
        self.roll_cd = 0.75
        game.sounds.play("roll")

    def try_super(self, game):
        if self.dead or self.power < 100:
            return
        self.power = 0.0
        game.power_ready_shown = False
        x, y = self.sword_tip()
        game.bolts.append(Bolt(x, y - 6, power=True))
        game.sounds.play("power")
        game.shake = max(game.shake, 6)
        game.burst(x, y, 30, GOLD_COLORS, speed=260, life=0.6, size=10)

    def hurt(self, game, amount=1):
        if not self.can_be_hit():
            return False
        self.hp -= amount
        self.invuln = 1.3
        game.shake = max(game.shake, 10)
        game.sounds.play("hurt")
        game.burst(self.x, self.cy, 18, [(255, 80, 80), (255, 160, 120)], speed=220, life=0.5, size=7)
        if self.hp <= 0:
            self.hp = 0
            self.dead = True
            game.on_knight_died()
        return True

    # ---- drawing -----------------------------------------------------------
    def draw_shadow(self, surf):
        draw_shadow(surf, self.x, self.y + 2, 40, 13, 100)

    def draw(self, surf):
        if not self.dead and self.invuln > 0 and int(self.invuln * 16) % 2 == 0:
            return  # flicker after being hit
        s = self.surf
        s.fill((0, 0, 0, 0))
        self._paint(s)
        img = s if self.facing == 1 else pygame.transform.flip(s, True, False)
        if self.dead:
            img = pygame.transform.rotate(img, 90 * self.facing)
            surf.blit(img, img.get_rect(midbottom=(self.x, self.y + 6)))
        elif self.roll_time > 0:
            spin = 360 * (1 - self.roll_time / self.ROLL_TIME)
            img = pygame.transform.rotate(img, -spin if self.roll_dir[0] >= 0 else spin)
            surf.blit(img, img.get_rect(center=(self.x, self.y - 44)))
        else:
            surf.blit(img, img.get_rect(midbottom=(self.x, self.y + 8)))

    def _paint(self, s):
        ox, oy = 45, 112  # the knight's feet on this little picture
        steel = (190, 195, 210)
        steel_dark = (105, 110, 130)
        steel_light = (235, 240, 250)
        cape, cape_dark = (190, 30, 45), (130, 18, 30)
        gold = (240, 200, 70)
        step = math.sin(self.walk) if self.moving else 0.0
        b = -abs(step) * 2  # body bobs while walking

        # legs and boots
        for side, ph in ((-1, step), (1, -step)):
            lift = max(0.0, ph) * 5
            lx = ox + side * 6
            pygame.draw.rect(s, steel_dark, (lx - 4, oy - 34, 9, 28 - lift))
            pygame.draw.rect(s, (90, 60, 40), (lx - 5, oy - 9 - lift, 11, 9))

        # body and belt
        pygame.draw.rect(s, steel, (ox - 14, oy - 62 + b, 28, 30), border_radius=6)
        pygame.draw.rect(s, (90, 60, 40), (ox - 14, oy - 36 + b, 28, 5))

        # shield on the left arm
        shx, shy = ox - 24, oy - 50 + b
        shield = [(shx - 10, shy - 12), (shx + 10, shy - 12), (shx + 10, shy + 4),
                  (shx, shy + 16), (shx - 10, shy + 4)]
        pygame.draw.polygon(s, (40, 75, 170), shield)
        pygame.draw.polygon(s, gold, shield, 2)
        pygame.draw.line(s, gold, (shx, shy - 10), (shx, shy + 12), 2)
        pygame.draw.line(s, gold, (shx - 8, shy - 3), (shx + 8, shy - 3), 2)

        # cape (we see the knight from behind, facing the dragon)
        wave = math.sin(self.t * 6) * 3 + step * 2
        cape_pts = [(ox - 13, oy - 60 + b), (ox + 13, oy - 60 + b), (ox + 17 + wave, oy - 15),
                    (ox + 6 + wave * 0.5, oy - 11), (ox - 5 + wave * 0.5, oy - 14), (ox - 17 + wave, oy - 11)]
        pygame.draw.polygon(s, cape, cape_pts)
        pygame.draw.line(s, cape_dark, (ox - 4, oy - 56 + b), (ox - 6 + wave, oy - 15), 2)
        pygame.draw.line(s, cape_dark, (ox + 5, oy - 56 + b), (ox + 8 + wave, oy - 15), 2)

        # helmet and plume
        hx, hy = ox, oy - 70 + b
        for i in range(6):
            col = (225, 45, 45) if i % 2 == 0 else (250, 120, 50)
            px = hx - i * 2.5 + math.sin(self.t * 8 + i) * 1.2
            py = hy - 12 - 4 * i + i * i * 0.9
            pygame.draw.circle(s, col, (px, py), 5.5 - i * 0.5)
        pygame.draw.circle(s, steel, (hx, hy), 11)
        pygame.draw.circle(s, steel_dark, (hx, hy), 11, 2)
        pygame.draw.line(s, steel_dark, (hx - 10, hy + 3), (hx + 10, hy + 3), 2)

        # sword arm
        lift = self.swing * 6
        shoulder = (ox + 14, oy - 56 + b)
        hand = (ox + 22, oy - 74 + b - lift)
        pygame.draw.line(s, steel, shoulder, hand, 7)
        hx2, hy2 = hand
        blade = [(hx2 - 3, hy2 - 4), (hx2 + 3, hy2 - 4), (hx2 + 2, hy2 - 26), (hx2, hy2 - 31), (hx2 - 2, hy2 - 26)]
        pygame.draw.polygon(s, steel_light, blade)
        pygame.draw.polygon(s, steel_dark, blade, 1)
        pygame.draw.line(s, gold, (hx2 - 7, hy2 - 3), (hx2 + 7, hy2 - 3), 3)
        pygame.draw.circle(s, gold, (hx2, hy2 + 3), 2)


# --------------------------------------------------------------------------
# The dragon
# --------------------------------------------------------------------------
WING_SHAPE = [(-34, -46), (-112, -118), (-218, -72), (-176, -32), (-188, 14), (-146, -2),
              (-128, 40), (-98, 14), (-72, 44), (-44, 16)]
WING_FINGERS = [2, 4, 6, 8]


class Dragon:
    def __init__(self, max_hp, speed):
        self.max_hp = self.hp = max_hp
        self.speed = speed
        self.x = WIDTH / 2
        self.home_gy = FIELD_TOP - 5     # where its shadow sits while it hovers
        self.home_h = 110                # how high it hovers
        self.gy = self.home_gy
        self.h = 650.0                   # starts high up in the sky
        self.target_x = self.x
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
        self.tilt = 0.0
        self.jitter = 0.0
        self.last_attack = None
        self.dead = False
        self.roared = False
        self.surf = pygame.Surface((460, 400), pygame.SRCALPHA)
        # attack bookkeeping
        self.shots_left = 0
        self.shot_timer = 0.0
        self.breath_x = self.x
        self.sweeps_left = 0
        self.sweep_dir = 1
        self.emit = 0.0
        self.flame_sound_t = 0.0
        self.swoops_left = 0
        self.swoop_dir = 1
        self.lane_y = FIELD_BOTTOM
        self.locked = False
        self.meteors_left = 0
        self.explode_t = 0.0

    # ---- positions -------------------------------------------------------
    @property
    def sy(self):
        """Screen y of the middle of the dragon's body."""
        return self.gy - self.h

    def mouth_pos(self):
        return self.x, self.sy - 98 + 8 * self.mouth

    def hitboxes(self):
        sx, sy = self.x, self.sy
        return [pygame.Rect(sx - 62, sy - 160, 124, 260), pygame.Rect(sx - 135, sy - 110, 270, 150)]

    def contact_rect(self):
        if self.state == "swoop" and self.sub == "dive":
            return pygame.Rect(self.x - 65, self.sy - 60, 130, 110)
        return None

    def hittable(self):
        return (self.state not in ("intro", "roar", "dying", "show") and not self.dead
                and self.h < 400 and -150 < self.x < WIDTH + 150)

    def palette(self):
        a, b = DRAGON_PALETTES[self.prev_phase], DRAGON_PALETTES[self.phase]
        pal = {k: mix(a[k], b[k], self.phase_mix) for k in a}
        if self.flash > 0:
            pal = {k: mix(v, (255, 255, 255), 0.65) for k, v in pal.items()}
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
        if self.state != "swoop":
            self.tilt *= max(0.0, 1.0 - dt * 6)
        sp = self.speed * (1.0 + 0.15 * (self.phase - 1))
        getattr(self, "_" + self.state)(dt, game, sp)

    def hover(self, dt, sp, height=None):
        if abs(self.target_x - self.x) < 10:
            self.target_x = random.uniform(190, WIDTH - 190)
        step = 140 * sp * dt
        self.x += clamp(self.target_x - self.x, -step, step)
        goal_h = (self.home_h if height is None else height) + math.sin(self.t * 2.0) * 12
        self.h = lerp(self.h, goal_h, min(1.0, dt * 3))
        self.gy = lerp(self.gy, self.home_gy, min(1.0, dt * 3))

    def finish(self):
        self.set_state("idle")
        self.attack_cd = max(0.45, (1.5 - 0.3 * (self.phase - 1)) / self.speed) + random.uniform(0, 0.5)
        self.target_x = random.uniform(190, WIDTH - 190)

    def choose_attack(self, game):
        options = {1: ["fireballs", "fireballs", "breath"],
                   2: ["fireballs", "breath", "swoop", "swoop"],
                   3: ["fireballs", "breath", "swoop", "meteors", "meteors"]}[self.phase]
        choices = [o for o in options if o != self.last_attack] or options
        attack = random.choice(choices)
        self.last_attack = attack
        self.set_state(attack)
        if attack == "fireballs":
            self.shots_left = 2 + self.phase
            self.shot_timer = 0.55
        elif attack == "breath":
            self.breath_x = clamp(WIDTH / 2 + random.uniform(-160, 160), 200, WIDTH - 200)
            self.sweeps_left = 2 if self.phase == 3 else 1
            self.sweep_dir = random.choice((-1, 1))
            self.sub = "move"
        elif attack == "swoop":
            self.swoops_left = 1 if self.phase == 2 else 2
            self.swoop_dir = random.choice((-1, 1))
            self.sub = "rise"
            game.sounds.play("roar")
        elif attack == "meteors":
            self.meteors_left = 9
            self.shot_timer = 0.5
            game.sounds.play("roar")
            game.shake = max(game.shake, 10)

    # Each state below is one thing the dragon can be doing.
    def _show(self, dt, game, sp):  # just flapping around on the title screen
        if abs(self.target_x - self.x) < 10:
            self.target_x = random.uniform(WIDTH / 2 - 140, WIDTH / 2 + 140)
        self.x += clamp(self.target_x - self.x, -60 * dt, 60 * dt)
        self.h = lerp(self.h, self.home_h + math.sin(self.t * 2) * 12, min(1.0, dt * 3))
        self.mouth_target = 0.0

    def _intro(self, dt, game, sp):
        self.h = lerp(self.h, self.home_h, min(1.0, dt * 1.8))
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
        self.hover(dt, sp)
        if not game.knight.dead:
            self.attack_cd -= dt
            if self.attack_cd <= 0:
                self.choose_attack(game)

    def _fireballs(self, dt, game, sp):
        self.hover(dt, sp * 0.4)
        self.mouth_target = 1.0
        self.shot_timer -= dt
        if self.shots_left > 0:
            self.charging = True
            if self.shot_timer <= 0:
                self.fire_volley(game, sp)
                self.shots_left -= 1
                self.shot_timer = 0.34 / sp
        else:
            self.mouth_target = 0.3
            if self.shot_timer <= -0.3:
                self.finish()

    def fire_volley(self, game, sp):
        mx, my = self.mouth_pos()
        k = game.knight
        base = math.atan2(k.cy - my, k.x - mx)
        speed = 300 * sp
        if self.phase == 1:
            spread = [0.0]
        elif self.phase == 2:
            spread = [-0.26, 0.0, 0.26]
        else:
            spread = [-0.3, 0.0, 0.3] if self.shots_left % 2 else [-0.45, -0.15, 0.15, 0.45]
        for off in spread:
            a = base + off
            game.fireballs.append(Fireball(mx, my, math.cos(a) * speed, math.sin(a) * speed))
        game.sounds.play("fireball")
        game.burst(mx, my, 8, FIRE_COLORS, speed=120, life=0.3, size=10)

    def _breath(self, dt, game, sp):
        self.sub_t += dt
        if self.sub == "move":
            self.x = lerp(self.x, self.breath_x, min(1.0, dt * 3))
            self.h = lerp(self.h, 70, min(1.0, dt * 3))
            self.gy = lerp(self.gy, self.home_gy, min(1.0, dt * 3))
            self.mouth_target = 0.5
            self.charging = True
            if self.sub_t > 0.9:
                self.sub, self.sub_t = "blow", 0.0
                self.emit = 0.0
        elif self.sub == "blow":
            dur = 2.3 / math.sqrt(sp)
            k = clamp(self.sub_t / dur, 0, 1)
            if self.sweep_dir > 0:      # sweep from the left side to the right side
                ang = lerp(math.radians(150), math.radians(30), k)
            else:
                ang = lerp(math.radians(30), math.radians(150), k)
            self.mouth_target = 1.0
            self.h = lerp(self.h, 70 + math.sin(self.t * 2) * 6, min(1.0, dt * 3))
            if (self.sub_t % 0.6) < 0.36:   # the fire comes in puffs, with gaps to slip through
                mx, my = self.mouth_pos()
                self.emit += dt * 110
                while self.emit >= 1:
                    self.emit -= 1
                    a = ang + random.uniform(-0.07, 0.07)
                    v = random.uniform(470, 540)
                    game.flames.append(Flame(mx, my, math.cos(a) * v, math.sin(a) * v))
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
            self.hover(dt, sp * 0.5)
            if self.sub_t > 0.6:
                self.finish()

    def _swoop(self, dt, game, sp):
        self.sub_t += dt
        if self.sub == "rise":              # fly up out of sight
            self.mouth_target = 0.6
            self.h += 800 * dt
            if self.h > 720:
                self.sub, self.sub_t = "warn", 0.0
        elif self.sub == "warn":            # a red lane shows where it will dive
            lock_at = 0.55 / math.sqrt(sp)
            if self.sub_t < lock_at:
                self.lane_y = clamp(game.knight.y, FIELD_TOP + 10, FIELD_BOTTOM)
                self.locked = False
            else:
                self.locked = True
            if self.sub_t > lock_at + 0.5 / math.sqrt(sp):
                self.sub, self.sub_t = "dive", 0.0
                self.x = -260 if self.swoop_dir > 0 else WIDTH + 260
                self.gy = self.lane_y
                self.h = 55
                game.sounds.play("roar")
        elif self.sub == "dive":            # zoom across the field, low to the ground
            self.x += self.swoop_dir * 1050 * sp * dt
            self.tilt = -self.swoop_dir * 12
            self.mouth_target = 1.0
            if random.random() < 0.8:
                game.particles.append(Particle(self.x + random.uniform(-60, 60), self.gy,
                                               -self.swoop_dir * random.uniform(60, 160), random.uniform(-60, -20),
                                               0.6, 9, (150, 130, 95), drag=1.5))
            gone = self.x > WIDTH + 260 if self.swoop_dir > 0 else self.x < -260
            if gone:
                self.swoops_left -= 1
                if self.swoops_left > 0:
                    self.swoop_dir *= -1
                    self.sub, self.sub_t = "warn", 0.0
                else:
                    self.sub, self.sub_t = "return", 0.0
                    self.x = random.uniform(250, WIDTH - 250)
                    self.target_x = self.x
                    self.gy = self.home_gy
                    self.h = 700
                    self.tilt = 0.0
        else:                               # come back down to hover
            self.mouth_target = 0.0
            self.h = lerp(self.h, self.home_h, min(1.0, dt * 3))
            if self.h < self.home_h + 20:
                self.finish()

    def _meteors(self, dt, game, sp):
        self.hover(dt, sp * 0.3, height=self.home_h + 30)
        self.mouth_target = 1.0
        self.charging = True
        self.shot_timer -= dt
        if self.meteors_left > 0:
            if self.shot_timer <= 0:
                self.meteors_left -= 1
                self.shot_timer = 0.2 / sp
                k = game.knight
                if self.meteors_left % 3 == 0:   # every third one aims right at you
                    tx, ty = k.x + random.uniform(-20, 20), k.y + random.uniform(-10, 10)
                else:
                    tx = random.uniform(FIELD_LEFT + 40, FIELD_RIGHT - 40)
                    ty = random.uniform(FIELD_TOP + 20, FIELD_BOTTOM - 10)
                game.meteors.append(Meteor(clamp(tx, FIELD_LEFT, FIELD_RIGHT), clamp(ty, FIELD_TOP, FIELD_BOTTOM)))
                mx, my = self.mouth_pos()
                game.particles.append(Particle(mx, my, random.uniform(-60, 60), -500, 0.5, 14,
                                               (255, 140, 40), glow=True))
                game.sounds.play("fireball")
        elif self.shot_timer < -1.3:
            self.finish()

    def _roar(self, dt, game, sp):  # gets angrier: changes colour, can't be hurt for a moment
        self.mouth_target = 1.0
        self.jitter = 4.0
        self.x = lerp(self.x, clamp(self.x, 200, WIDTH - 200), min(1.0, dt * 3))
        self.h = lerp(self.h, self.home_h, min(1.0, dt * 3))
        self.gy = lerp(self.gy, self.home_gy, min(1.0, dt * 3))
        self.tilt = lerp(self.tilt, 0.0, min(1.0, dt * 6))
        if self.state_t > 1.6:
            self.finish()
            self.attack_cd = 0.8

    def _dying(self, dt, game, sp):
        self.mouth_target = 1.0
        self.jitter = 6.0
        self.tilt = math.sin(self.t * 20) * 4
        self.h = max(20.0, self.h - 25 * dt)
        self.explode_t -= dt
        if self.explode_t <= 0:
            self.explode_t = 0.08
            bx = self.x + random.uniform(-90, 90)
            by = self.sy + random.uniform(-150, 90)
            game.burst(bx, by, 10, FIRE_COLORS, speed=200, life=0.6, size=12)
            if random.random() < 0.3:
                game.sounds.play("explode")
                game.shake = max(game.shake, 6)
        self.flash = 0.05 if int(self.state_t * 12) % 2 == 0 else 0.0
        if self.state_t > 3.2:
            self.dead = True
            game.on_dragon_defeated()

    def _gloat(self, dt, game, sp):  # the knight lost: the dragon laughs
        self.hover(dt, sp * 0.6)
        self.mouth_target = (0.5 + 0.5 * math.sin(self.t * 14)) if self.state_t < 2.0 else 0.0

    def take_damage(self, amount, game):
        if not self.hittable():
            return False
        self.hp -= amount
        self.flash = 0.07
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
    def draw_shadow(self, surf):
        if self.dead:
            return
        f = clamp(1.25 - self.h / 300, 0.25, 1.15)
        draw_shadow(surf, self.x, self.gy + 6, 250 * f, 46 * f, 110 * f)

    def draw_warning(self, surf):
        if not (self.state == "swoop" and self.sub == "warn"):
            return
        y0, y1 = int(self.lane_y - 75), int(self.lane_y + 35)
        pulse = 0.5 + 0.5 * math.sin(self.t * 22)
        alpha = int(70 + 70 * pulse) if self.locked else 45
        band = pygame.Surface((WIDTH, y1 - y0), pygame.SRCALPHA)
        band.fill((255, 40, 30, alpha))
        surf.blit(band, (0, y0))
        # arrows showing which way it will fly
        mid = (y0 + y1) // 2
        for i in range(7):
            ax = (i * 150 + self.sub_t * 400 * self.swoop_dir) % (WIDTH + 150) - 75
            d = self.swoop_dir * 14
            pygame.draw.lines(surf, (255, 220, 200), False,
                              [(ax - d, mid - 16), (ax + d, mid), (ax - d, mid + 16)], 4)
        # a big "!" on the side it will come from
        ex = 46 if self.swoop_dir > 0 else WIDTH - 46
        pygame.draw.circle(surf, (230, 30, 30), (ex, mid), 28)
        pygame.draw.circle(surf, (255, 255, 255), (ex, mid), 28, 3)
        pygame.draw.rect(surf, (255, 255, 255), (ex - 4, mid - 18, 8, 24))
        pygame.draw.circle(surf, (255, 255, 255), (ex, mid + 13), 5)

    def draw(self, surf):
        if self.dead:
            return
        img = self.render()
        if abs(self.tilt) > 0.5:
            img = pygame.transform.rotate(img, self.tilt)
        jx = random.uniform(-self.jitter, self.jitter) if self.jitter else 0
        jy = random.uniform(-self.jitter, self.jitter) if self.jitter else 0
        surf.blit(img, img.get_rect(center=(self.x + jx, self.sy - 20 + jy)))
        mx, my = self.mouth_pos()
        if self.charging or (self.state == "breath" and self.sub == "blow"):
            pulse = 0.5 + 0.5 * math.sin(self.t * 25)
            draw_glow(surf, mx + jx, my + jy, 26 + 10 * pulse, (255, 120, 30))
        if self.phase == 3 or self.state in ("roar", "dying"):
            for side in (-1, 1):
                draw_glow(surf, self.x + side * 17 + jx, self.sy - 141 + jy, 14, (255, 40, 20))

    def render(self):
        s = self.surf
        s.fill((0, 0, 0, 0))
        pal = self.palette()
        body, belly, wing = pal["body"], pal["belly"], pal["wing"]
        bone, horn, eye = pal["bone"], pal["horn"], pal["eye"]
        dark = shade(body, 0.5)
        wing_dark = shade(wing, 0.6)
        cx, cy = 230, 220
        t = self.t
        rate = 9.0 if self.state == "swoop" else 5.0
        flap = math.sin(t * rate)

        def P(x, y):
            return cx + x, cy + y

        # tail, curling out behind on the left
        sway = math.sin(t * 1.6)
        pts = []
        for i in range(16):
            k = i / 15
            x = -25 - 150 * k + sway * 14 * k
            y = 85 + 35 * math.sin(k * math.pi) - 45 * k * k + math.sin(t * 2.4 + k * 4) * 7 * k
            pts.append((x, y, 21 - 15 * k))
        for x, y, r in pts:
            pygame.draw.circle(s, dark, P(x, y), r + 2)
        for x, y, r in pts:
            pygame.draw.circle(s, body, P(x, y), r)
        ex, ey, _ = pts[-1]
        spade = [P(ex + 4, ey - 12), P(ex - 24, ey - 4), P(ex + 2, ey + 10), P(ex - 4, ey)]
        pygame.draw.polygon(s, wing, spade)
        pygame.draw.polygon(s, wing_dark, spade, 2)

        # wings
        for side in (-1, 1):
            def wp(i):
                x, y = WING_SHAPE[i]
                return P(x * side, y - flap * 72 * (abs(x) / 218.0))
            poly = [wp(i) for i in range(len(WING_SHAPE))]
            pygame.draw.polygon(s, wing, poly)
            pygame.draw.polygon(s, wing_dark, poly, 3)
            elbow = wp(1)
            pygame.draw.line(s, bone, wp(0), elbow, 7)
            for i in WING_FINGERS:
                pygame.draw.line(s, bone, elbow, wp(i), 3)
            ex, ey = elbow
            pygame.draw.polygon(s, horn, [(ex - 4 * side, ey), (ex - 2 * side, ey - 14), (ex + 5 * side, ey - 1)])

        # legs and feet
        for side in (-1, 1):
            thigh = pygame.Rect(cx + side * 36 - 23, cy + 28, 46, 64)
            pygame.draw.ellipse(s, dark, thigh.inflate(6, 6))
            pygame.draw.ellipse(s, body, thigh)
            foot = pygame.Rect(cx + side * 40 - 22, cy + 82, 44, 18)
            pygame.draw.ellipse(s, dark, foot.inflate(4, 4))
            pygame.draw.ellipse(s, body, foot)
            for j in (-14, 0, 14):
                fx = cx + side * 40 + j
                pygame.draw.polygon(s, horn, [(fx - 4, cy + 97), (fx + 4, cy + 97), (fx, cy + 106)])

        # body and belly
        body_rect = pygame.Rect(cx - 62, cy - 76, 124, 156)
        pygame.draw.ellipse(s, dark, body_rect.inflate(6, 6))
        pygame.draw.ellipse(s, body, body_rect)
        belly_rect = pygame.Rect(cx - 38, cy - 56, 76, 128)
        pygame.draw.ellipse(s, belly, belly_rect)
        bline = shade(belly, 0.78)
        for yy in range(-44, 70, 13):
            d = (cy + yy - belly_rect.centery) / 64.0
            if abs(d) < 0.95:
                hw = 38 * math.sqrt(1 - d * d) - 5
                pygame.draw.line(s, bline, (cx - hw, cy + yy), (cx + hw, cy + yy), 2)

        # arms with claws
        for side in (-1, 1):
            sh = P(side * 46, -40)
            hand = P(side * 58, math.sin(t * 3) * 3)
            pygame.draw.line(s, dark, sh, hand, 15)
            pygame.draw.line(s, body, sh, hand, 11)
            for j in (-6, 0, 6):
                hx = hand[0] + j
                pygame.draw.polygon(s, horn, [(hx - 2, hand[1] + 4), (hx + 2, hand[1] + 4), (hx, hand[1] + 11)])

        # neck
        pygame.draw.polygon(s, body, [P(-28, -64), P(28, -64), P(20, -104), P(-20, -104)])
        pygame.draw.line(s, dark, P(-28, -64), P(-20, -104), 3)
        pygame.draw.line(s, dark, P(28, -64), P(20, -104), 3)
        pygame.draw.polygon(s, belly, [P(-14, -64), P(14, -64), P(9, -100), P(-9, -100)])

        # horns and cheek frills
        for side in (-1, 1):
            hp = [P(side * 28, -142), P(side * 46, -164), P(side * 56, -198), P(side * 34, -168), P(side * 12, -152)]
            pygame.draw.polygon(s, horn, hp)
            pygame.draw.polygon(s, shade(horn, 0.6), hp, 2)
            fr = [P(side * 34, -134), P(side * 58, -126), P(side * 36, -116)]
            pygame.draw.polygon(s, wing, fr)
            pygame.draw.polygon(s, wing_dark, fr, 2)

        # head
        skull = pygame.Rect(cx - 37, cy - 160, 74, 60)
        pygame.draw.ellipse(s, dark, skull.inflate(6, 6))
        pygame.draw.ellipse(s, body, skull)
        snout = pygame.Rect(cx - 26, cy - 132, 52, 34)
        pygame.draw.ellipse(s, dark, snout.inflate(4, 4))
        pygame.draw.ellipse(s, shade(body, 1.12), snout)
        pygame.draw.ellipse(s, dark, (cx - 13, cy - 123, 7, 5))
        pygame.draw.ellipse(s, dark, (cx + 6, cy - 123, 7, 5))

        # eyes with slit pupils and angry brows
        for side in (-1, 1):
            ex = cx + side * 17
            pygame.draw.ellipse(s, eye, (ex - 8, cy - 146, 16, 10))
            pygame.draw.ellipse(s, (20, 10, 10), (ex - 2, cy - 146, 4, 10))
            pygame.draw.line(s, dark, (cx + side * 29, cy - 153), (cx + side * 8, cy - 147), 4)

        # mouth
        my = cy - 104
        if self.mouth > 0.08:
            oh = int(4 + 22 * self.mouth)
            pygame.draw.ellipse(s, (70, 8, 12), (cx - 19, my - 2, 38, oh))
            if self.charging or self.state == "breath":
                pygame.draw.ellipse(s, (255, 150, 40), (cx - 11, my + 2, 22, max(2, oh - 8)))
            for tx in (-13, -5, 5, 13):
                fang = 3 if abs(tx) == 13 else 0
                pygame.draw.polygon(s, (250, 250, 240), [(cx + tx - 3, my), (cx + tx + 3, my), (cx + tx, my + 6 + fang)])
            jaw = pygame.Rect(cx - 21, my + oh - 8, 42, 14)
            pygame.draw.ellipse(s, body, jaw)
            pygame.draw.ellipse(s, dark, jaw, 2)
        else:
            pygame.draw.line(s, dark, (cx - 17, my), (cx + 17, my), 3)
            for side in (-1, 1):
                fx = cx + side * 11
                pygame.draw.polygon(s, (250, 250, 240), [(fx - 3, my + 1), (fx + 3, my + 1), (fx, my + 8)])
        return s


# --------------------------------------------------------------------------
# The scenery (drawn once at the start)
# --------------------------------------------------------------------------
def make_background():
    bg = pygame.Surface((WIDTH, HEIGHT))
    rng = random.Random(42)

    # sunset sky
    top, mid, low = (18, 14, 48), (92, 42, 92), (246, 132, 72)
    for y in range(HORIZON):
        k = y / HORIZON
        c = mix(top, mid, k / 0.55) if k < 0.55 else mix(mid, low, (k - 0.55) / 0.45)
        pygame.draw.line(bg, c, (0, y), (WIDTH, y))
    for _ in range(90):
        x, y = rng.randrange(WIDTH), rng.randrange(0, 170)
        b = int(255 * (1 - y / 190) * rng.uniform(0.5, 1.0))
        bg.set_at((x, y), (b, b, min(255, b + 20)))

    # setting sun
    draw_glow(bg, 250, HORIZON - 30, 150, (120, 60, 30))
    pygame.draw.circle(bg, (255, 196, 120), (250, HORIZON - 30), 56)

    def ridge(base_y, rough, color):
        pts = [(0, HORIZON)]
        x, y = 0, base_y
        while x < WIDTH:
            pts.append((x, y))
            x += rng.randint(30, 70)
            y = clamp(y + rng.randint(-rough, rough), base_y - 60, HORIZON - 8)
        pts += [(WIDTH, y), (WIDTH, HORIZON)]
        pygame.draw.polygon(bg, color, pts)

    ridge(HORIZON - 95, 35, (104, 52, 92))

    # the dragon's volcano
    pygame.draw.polygon(bg, (72, 34, 66), [(590, HORIZON), (718, HORIZON - 160), (772, HORIZON - 162), (910, HORIZON)])
    draw_glow(bg, 745, HORIZON - 162, 60, (150, 60, 20))
    pygame.draw.line(bg, (255, 130, 50), (720, HORIZON - 160), (770, HORIZON - 162), 4)
    for lx, ly in ((728, 70), (752, 110), (764, 55)):
        pygame.draw.line(bg, (230, 90, 30), (lx, HORIZON - 160), (lx + (lx - 745) * 0.4, HORIZON - 160 + ly), 2)

    ridge(HORIZON - 45, 22, (62, 32, 62))

    # castle on the left
    castle = (40, 22, 46)
    pygame.draw.rect(bg, castle, (60, HORIZON - 70, 180, 70))
    for tx, tw, th in ((48, 38, 125), (125, 32, 165), (205, 42, 140)):
        pygame.draw.rect(bg, castle, (tx, HORIZON - th, tw, th))
        for bx in range(tx, tx + tw, 10):
            pygame.draw.rect(bg, castle, (bx, HORIZON - th - 7, 6, 7))
        pygame.draw.rect(bg, (255, 205, 120), (tx + tw // 2 - 3, HORIZON - th + 22, 6, 9))
    for bx in range(60, 240, 12):
        pygame.draw.rect(bg, castle, (bx, HORIZON - 77, 7, 7))
    pygame.draw.line(bg, castle, (141, HORIZON - 172), (141, HORIZON - 200), 2)
    pygame.draw.polygon(bg, (200, 40, 50), [(142, HORIZON - 200), (162, HORIZON - 194), (142, HORIZON - 188)])

    # grassy battlefield
    for y in range(HORIZON, HEIGHT):
        k = (y - HORIZON) / (HEIGHT - HORIZON)
        pygame.draw.line(bg, mix((96, 104, 60), (50, 76, 40), k), (0, y), (WIDTH, y))
    for i in range(14):
        c = mix((96, 104, 60), (210, 150, 100), (1 - i / 14) * 0.45)
        pygame.draw.line(bg, c, (0, HORIZON + i), (WIDTH, HORIZON + i))

    for _ in range(170):
        y = rng.uniform(HORIZON + 10, HEIGHT)
        k = (y - HORIZON) / (HEIGHT - HORIZON)
        x = rng.uniform(0, WIDTH)
        sc = 0.4 + k * 1.2
        if rng.random() < 0.72:
            col = mix((60, 90, 40), (130, 150, 70), rng.random())
            for dx in (-3, 0, 3):
                pygame.draw.line(bg, col, (x + dx * sc, y), (x + dx * sc * 2, y - 9 * sc), max(1, int(sc)))
        else:
            r = pygame.Rect(0, 0, 12 * sc, 7 * sc)
            r.center = (x, y)
            pygame.draw.ellipse(bg, (112, 110, 100), r)
            pygame.draw.ellipse(bg, (70, 68, 64), r, 1)
    return bg


# --------------------------------------------------------------------------
# The game itself
# --------------------------------------------------------------------------
class Game:
    def __init__(self):
        pygame.mixer.pre_init(22050, -16, 1, 512)
        pygame.init()
        pygame.display.set_caption("Dragon Slayer")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()
        self.world = pygame.Surface((WIDTH, HEIGHT))
        self.font_huge = make_font(84)
        self.font_big = make_font(46)
        self.font_med = make_font(28)
        self.font_small = make_font(20)
        self.font_tiny = make_font(16)
        self.sounds = Sounds()
        self.background = make_background()
        self.title_img = fire_text(self.font_huge, "DRAGON SLAYER")
        self.win_img = fire_text(self.font_huge, "VICTORY!", top=(255, 255, 200), bottom=(240, 160, 30))
        self.lose_img = fire_text(self.font_huge, "DEFEATED...", top=(255, 170, 160), bottom=(150, 20, 30))
        self._text_cache = {}
        self.diff_index = 1
        self.best_times = {}
        self.title_t = 0.0
        self.title_dragon = Dragon(100, 1.0)
        self.title_dragon.set_state("show")
        self.title_dragon.h = self.title_dragon.home_h + 40
        self.title_dragon.home_h += 40
        self.title_knight = Knight(5, x=100, y=600)
        self.reset()
        self.state = "title"

    @property
    def difficulty(self):
        return DIFF_ORDER[self.diff_index]

    def reset(self):
        d = DIFFICULTIES[self.difficulty]
        self.knight = Knight(d["hearts"])
        self.dragon = Dragon(d["dragon_hp"], d["speed"])
        self.bolts, self.fireballs, self.flames, self.meteors = [], [], [], []
        self.particles, self.potions, self.texts = [], [], []
        self.ground = self.background.copy()   # scorch marks get painted on this
        self.shake = 0.0
        self.elapsed = 0.0
        self.end_t = 0.0
        self.banner = None
        self.potion_timer = d["potion_every"]
        self.power_ready_shown = False
        self.new_best = False
        self.hp_trail = float(self.dragon.hp)
        self.tip = random.choice(TIPS)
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

    def burst(self, x, y, n, colors, speed=200, life=0.6, size=8, glow=True, gravity=0.0, drag=2.0):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            v = random.uniform(0.3, 1.0) * speed
            self.particles.append(Particle(x, y, math.cos(a) * v, math.sin(a) * v,
                                           random.uniform(0.6, 1.0) * life, size * random.uniform(0.6, 1.2),
                                           random.choice(colors), gravity, glow, drag))

    def scorch(self, x, y, w, h):
        dec = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.ellipse(dec, (20, 14, 10, 80), dec.get_rect())
        pygame.draw.ellipse(dec, (10, 6, 4, 70), dec.get_rect().inflate(-w * 0.4, -h * 0.4))
        self.ground.blit(dec, (int(x - w / 2), int(y - h / 2)))

    def spawn_potion(self):
        self.potions.append(Potion(random.uniform(FIELD_LEFT + 60, FIELD_RIGHT - 60),
                                   random.uniform(FIELD_TOP + 30, FIELD_BOTTOM - 10)))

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
            self.particles.append(Particle(f.x, f.y, 0, -30, 0.4, 12, (120, 110, 100), drag=1))
        self.fireballs, self.flames, self.meteors = [], [], []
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
        self.burst(d.x, d.sy - 40, 160, FIRE_COLORS, speed=520, life=1.2, size=16)
        self.burst(d.x, d.sy - 40, 80, GOLD_COLORS, speed=380, life=2.0, size=6, glow=False, gravity=380, drag=0.5)
        self.scorch(d.x, d.gy + 6, 240, 60)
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
        x, y = m.tx, m.ty
        self.burst(x, y - 10, 36, FIRE_COLORS, speed=260, life=0.6, size=14)
        self.burst(x, y - 10, 12, [(90, 80, 75), (60, 55, 50)], speed=120, life=0.8, size=8, glow=False)
        self.scorch(x, y, 100, 44)
        self.shake = max(self.shake, 8)
        self.sounds.play("explode")
        k = self.knight
        if self.state == "playing" and ((k.x - x) / 58) ** 2 + ((k.y - y) / 30) ** 2 <= 1:
            k.hurt(self)

    def hit_dragon(self, bolt):
        d = self.dragon
        if self.state != "playing" or not d.hittable():
            self.burst(bolt.x, bolt.y, 5, [(200, 200, 210), (255, 255, 255)], speed=150, life=0.25, size=5)
            self.sounds.play("clink")
            return
        crit = not bolt.power and random.random() < 0.12
        dmg = bolt.damage * (2 if crit else 1)
        d.take_damage(dmg, self)
        if not bolt.power:
            self.knight.power = min(100.0, self.knight.power + 3.5)
        if bolt.power:
            self.texts.append(FloatText(self.font_big, "%d!" % dmg, (255, 220, 90), bolt.x, bolt.y - 10, 1.2, 50))
            self.burst(bolt.x, bolt.y, 60, GOLD_COLORS + FIRE_COLORS, speed=420, life=0.8, size=14)
            self.shake = max(self.shake, 14)
            self.sounds.play("explode")
        else:
            col = (255, 220, 60) if crit else (255, 255, 255)
            text = "%d CRIT!" % dmg if crit else str(dmg)
            self.texts.append(FloatText(self.font_small if crit else self.font_tiny, text, col,
                                        bolt.x + random.uniform(-10, 10), bolt.y))
            self.burst(bolt.x, bolt.y, 6, SPARK_COLORS, speed=180, life=0.3, size=6)
            self.sounds.play("hit")

    # ---- updating ----------------------------------------------------------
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

        for group in (self.bolts, self.fireballs, self.flames, self.meteors, self.potions):
            for obj in group:
                obj.update(dt, self)
        self.collisions()
        self.bolts = [b for b in self.bolts if b.alive]
        self.fireballs = [f for f in self.fireballs if f.alive]
        self.flames = [f for f in self.flames if f.alive]
        self.meteors = [m for m in self.meteors if m.alive]
        self.potions = [p for p in self.potions if p.alive]
        self.particles = [p for p in self.particles if p.update(dt)][-1500:]
        self.texts = [t for t in self.texts if t.update(dt)]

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
        if self.state == "win":
            if random.random() < 0.5:
                self.particles.append(Particle(random.uniform(0, WIDTH), -10, random.uniform(-40, 40),
                                               random.uniform(60, 160), 4.0, 5, random.choice(GOLD_COLORS),
                                               gravity=60, glow=False))
            if random.random() < dt * 1.6:
                colors = random.choice([SPARK_COLORS, GOLD_COLORS, [(255, 120, 200), (255, 200, 240)],
                                        [(120, 255, 140), (220, 255, 220)]])
                self.burst(random.uniform(120, WIDTH - 120), random.uniform(80, 260), 50, colors,
                           speed=300, life=1.1, size=7, gravity=80, drag=1.5)
                self.sounds.play("hit")

    def collisions(self):
        k, d = self.knight, self.dragon
        if not d.dead:
            boxes = d.hitboxes()
            for b in self.bolts:
                if b.alive and any(box.inflate(b.radius * 2, b.radius * 2).collidepoint(b.x, b.y) for box in boxes):
                    b.alive = False
                    self.hit_dragon(b)

        if self.state != "playing" or d.state == "dying" or d.dead:
            return
        hx, hy = k.x, k.cy
        if k.can_be_hit():
            for f in self.fireballs:
                if f.alive and (f.x - hx) ** 2 + (f.y - hy) ** 2 < (f.radius + k.RADIUS) ** 2:
                    f.alive = False
                    self.burst(f.x, f.y, 12, FIRE_COLORS, speed=180, life=0.4, size=10)
                    k.hurt(self)
                    break
        if k.can_be_hit():
            for fl in self.flames:
                if fl.hazard and (fl.x - hx) ** 2 + (fl.y - hy) ** 2 < (fl.radius * 0.55 + k.RADIUS) ** 2:
                    k.hurt(self)
                    break
        rect = d.contact_rect()
        if rect and k.can_be_hit() and rect.collidepoint(hx, hy):
            k.hurt(self)

        for p in self.potions:
            if p.landed and not k.dead and (p.x - k.x) ** 2 + (p.ty - k.y) ** 2 < 36 ** 2:
                p.alive = False
                if k.hp < k.max_hp:
                    k.hp += 1
                    self.texts.append(FloatText(self.font_small, "+1 HEART", (255, 120, 140), k.x, k.y - 90, 1.2, 50))
                self.burst(p.x, p.y - 16, 20, [(255, 90, 120), (255, 200, 220)], speed=160, life=0.6, size=8)
                self.sounds.play("heal")

    # ---- drawing -----------------------------------------------------------
    def cached_text(self, font, text, color):
        key = (id(font), text, color)
        img = self._text_cache.get(key)
        if img is None:
            img = outlined_text(font, text, color)
            self._text_cache[key] = img
        return img

    def draw(self):
        if self.state == "title":
            self.draw_title()
            return
        w = self.world
        w.blit(self.ground, (0, 0))
        for m in self.meteors:
            m.draw_warning(w)
        self.dragon.draw_warning(w)

        self.dragon.draw_shadow(w)
        for p in self.potions:
            p.draw_shadow(w)
        self.knight.draw_shadow(w)

        things = [(self.dragon.gy, self.dragon.draw), (self.knight.y, self.knight.draw)]
        things += [(p.ty, p.draw) for p in self.potions]
        things.sort(key=lambda item: item[0])   # things further down the screen are in front
        for _, draw_fn in things:
            draw_fn(w)

        k = self.knight
        if k.power >= 100 and not k.dead:
            tx, ty = k.sword_tip()
            draw_glow(w, tx, ty + 10, 24 + 6 * math.sin(k.t * 10), (255, 190, 60))

        for group in (self.flames, self.fireballs, self.meteors, self.bolts, self.particles, self.texts):
            for obj in group:
                obj.draw(w)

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
            self.screen.blit(img, img.get_rect(center=(WIDTH / 2, 300)))

        if self.state == "paused":
            self.dim(150)
            self.screen.blit(self.cached_text(self.font_huge, "PAUSED", (255, 255, 255)),
                             self.cached_text(self.font_huge, "PAUSED", (255, 255, 255)).get_rect(center=(WIDTH / 2, 280)))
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

        # dragon health bar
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

        # time and difficulty
        draw_text(s, self.font_small, fmt_time(self.elapsed), (255, 255, 255), (WIDTH - 20, 27), anchor="midright")
        draw_text(s, self.font_small, self.difficulty, DIFFICULTIES[self.difficulty]["color"], (20, 27), anchor="midleft")

        # hearts
        for i in range(k.max_hp):
            filled = i < k.hp
            draw_heart(s, 30 + i * 34, HEIGHT - 30, 24, (235, 45, 70) if filled else (70, 55, 60))
            if filled:
                pygame.draw.circle(s, (255, 190, 200), (30 + i * 34 - 6, HEIGHT - 35), 3)

        # Dragon-Bane power meter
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

        # controls reminder for the first few seconds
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
        s.blit(self.background, (0, 0))
        self.title_dragon.draw_shadow(s)
        self.title_dragon.draw(s)
        self.title_knight.draw_shadow(s)
        self.title_knight.draw(s)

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
            r = draw_text(s, self.font_med if selected else self.font_small, name, col, (x, 456))
            if selected:
                pygame.draw.rect(s, col, r.inflate(26, 10), 2, border_radius=10)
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
