"""Animated effects on top of the pixel-art background (assets/background.png).

How it works: the picture is only 150x180 "art pixels". Every frame we
  1. copy the plain picture,
  2. draw the effects on that small copy (stars, clouds, sun glow, windows, torches, bird, fireflies),
  3. scale it up 4x with nearest-neighbour so every art pixel stays a sharp square.
Drawing on the small copy means every effect is automatically pixel-art sized.
"""

import math
import os
import random

import pygame

ANIMATE_BACKGROUND = True      # set to False to show the plain still picture

SUN = (77, 38)                 # centre of the sun, in art pixels
TORCHES = [(66, 93), (84, 93)]  # where the two torch flames are


def _brightness(c):
    return (c[0] + c[1] + c[2]) / 3


class BackgroundFX:
    def __init__(self, path, size):
        self.size = size                                   # window size (W, H)
        self.base = pygame.image.load(path).convert_alpha()   # 150 x 180
        self.w, self.h = self.base.get_size()
        self.work = self.base.copy()
        self.rng = random.Random(7)

        self.stars = self._find_stars()
        self.windows = self._find_window_glow()
        self.clouds = [
            # x, y, speed (art px per second), width
            {"x": 10, "y": 11, "v": 2.0, "w": 22},
            {"x": 70, "y": 17, "v": 3.2, "w": 16},
            {"x": 120, "y": 8, "v": 1.4, "w": 26},
        ]
        self.fireflies = [
            {"x": self.rng.uniform(5, 145), "y": self.rng.uniform(108, 172),
             "ph": self.rng.uniform(0, 6.28), "sp": self.rng.uniform(0.4, 1.0)}
            for _ in range(10)
        ]
        self.bird_t0 = 4.0          # seconds until the first bird
        self.bird_x = None

    # ----- finding things in the picture -----

    def _find_stars(self):
        """Light single pixels in the dark sky are the stars. Skip the snowy mountain tops."""
        stars = []
        for y in range(0, 44):
            for x in range(self.w):
                c = self.base.get_at((x, y))
                if _brightness(c) > 150 and c.b > 150:
                    snow = (15 <= x <= 36 and 26 <= y <= 38) or (108 <= x <= 140 and 20 <= y <= 38)
                    sun = 52 <= x <= 102 and 12 <= y <= 50
                    if not snow and not sun:
                        sky = self.base.get_at((min(self.w - 1, x + 3), y))
                        stars.append({"x": x, "y": y, "on": c, "off": sky,
                                      "ph": self.rng.uniform(0, 6.28), "sp": self.rng.uniform(1.0, 2.5)})
        return stars

    def _find_window_glow(self):
        """Bright yellow/orange pixels inside the coliseum = lit windows."""
        out = []
        for y in range(50, 102):
            for x in range(28, 122):
                c = self.base.get_at((x, y))
                if c.r > 230 and 150 < c.g < 215 and c.b < 130:
                    out.append((x, y, c))
        return out

    # ----- one frame -----

    def draw(self, screen, t):
        img = self.work
        img.blit(self.base, (0, 0))

        self._stars(img, t)
        self._sun(img, t)
        self._clouds(img, t)
        self._windows(img, t)
        self._torches(img, t)
        self._fireflies(img, t)
        self._bird(img, t)

        pygame.transform.scale(img, self.size, screen)     # nearest-neighbour 4x

    def _stars(self, img, t):
        for s in self.stars:
            k = (math.sin(t * s["sp"] + s["ph"]) + 1) / 2   # 0..1
            img.set_at((s["x"], s["y"]), s["on"] if k > 0.45 else s["off"])

    def _sun(self, img, t):
        pulse = 0.5 + 0.5 * math.sin(t * 1.2)               # slow breathing
        glow = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        pygame.draw.circle(glow, (255, 210, 120, int(25 + 35 * pulse)), SUN, int(12 + 3 * pulse))
        img.blit(glow, (0, 0))
        # the bright core stays solid
        pygame.draw.circle(img, (255, 244, 200), SUN, 5)

    def _clouds(self, img, t):
        layer = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        for c in self.clouds:
            x = (c["x"] + t * c["v"]) % (self.w + 40) - 20
            y, w = c["y"], c["w"]
            col = (190, 140, 175, 90)
            pygame.draw.rect(layer, col, (x, y, w, 2))
            pygame.draw.rect(layer, col, (x + 3, y - 2, w - 8, 2))
            pygame.draw.rect(layer, col, (x + 6, y + 2, w - 10, 1))
        img.blit(layer, (0, 0))

    def _windows(self, img, t):
        for x, y, c in self.windows:
            # neighbouring pixels share a phase, so each window flickers as one
            ph = (x // 5) * 1.7 + (y // 5) * 2.3
            k = 0.78 + 0.22 * math.sin(t * 3.0 + ph) + 0.05 * math.sin(t * 11 + ph)
            img.set_at((x, y), (min(255, int(c.r * k)), min(255, int(c.g * k)), min(255, int(c.b * k * 0.9))))

    def _torches(self, img, t):
        for i, (x, y) in enumerate(TORCHES):
            flick = math.sin(t * 9 + i * 2) + math.sin(t * 15 + i)
            tall = 1 if flick > -0.4 else 0
            img.set_at((x, y), (255, 150, 40))
            img.set_at((x, y - 1), (255, 220, 90))
            if tall:
                img.set_at((x, y - 2), (255, 200, 70))
            if flick > 1.2:
                img.set_at((x, y - 3), (255, 235, 140))

    def _fireflies(self, img, t):
        for f in self.fireflies:
            x = f["x"] + math.sin(t * f["sp"] + f["ph"]) * 5
            y = f["y"] + math.cos(t * f["sp"] * 0.7 + f["ph"]) * 3
            k = (math.sin(t * 1.5 + f["ph"] * 3) + 1) / 2
            if k > 0.35:
                img.set_at((int(x), int(y)), (235, 245, 130) if k > 0.7 else (150, 190, 90))

    def _bird(self, img, t):
        if self.bird_x is None:
            if t < self.bird_t0:
                return
            self.bird_start = t
            self.bird_y = self.rng.randint(16, 30)
        self.bird_x = -6.0 + (t - self.bird_start) * 26     # crosses the sky in about 6 s
        if self.bird_x > self.w + 6:
            self.bird_x = None
            self.bird_t0 = t + self.rng.uniform(8, 16)      # next bird in 8-16 s
            return
        x, y = int(self.bird_x), self.bird_y + int(math.sin(self.bird_x / 6))
        col = (28, 18, 48)
        if int(t * 6) % 2:                                  # wings up
            pts = [(x - 2, y - 1), (x - 1, y), (x, y + 1), (x + 1, y), (x + 2, y - 1)]
        else:                                               # wings down
            pts = [(x - 2, y + 1), (x - 1, y), (x, y), (x + 1, y), (x + 2, y + 1)]
        for p in pts:
            if 0 <= p[0] < self.w and 0 <= p[1] < self.h:
                img.set_at(p, col)
