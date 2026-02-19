#!/usr/bin/env python3
"""
Classic QBasic Visualizers - Python Recreation
===============================================
Recreates the legendary DOS/QBasic demo-scene effects that ran on
286/386 machines in the late 80s and early 90s.

Requires:  pip install pygame numpy

Controls:
  LEFT / RIGHT arrow  - previous / next effect
  SPACE               - next effect
  A                   - toggle auto-cycle (10 sec per effect)
  F                   - toggle FPS display
  ESC or Q            - quit
  Mouse click L/R     - next / previous
"""

import sys
import math
import random
import pygame
import numpy as np

# ---------------------------------------------------------------------------
# Global config
# ---------------------------------------------------------------------------
WIDTH, HEIGHT = 800, 600
FPS_CAP      = 60
TITLE        = "Classic QBasic Visualizers  [Python Edition]"

# ---------------------------------------------------------------------------
# Palette helpers
# ---------------------------------------------------------------------------

def make_fire_palette():
    """Classic DOS fire gradient: black -> red -> yellow -> white."""
    pal = np.zeros((256, 3), dtype=np.uint8)
    for i in range(256):
        r = min(255, i * 3)
        g = min(255, max(0, i * 3 - 256))
        b = min(255, max(0, i * 3 - 512))
        pal[i] = (r, g, b)
    return pal

def make_plasma_palette():
    """Rainbow sine palette used for classic plasma."""
    pal = np.zeros((256, 3), dtype=np.uint8)
    for i in range(256):
        t = i / 256.0
        r = int(128 + 127 * math.sin(2 * math.pi * (t + 0.0 / 3)))
        g = int(128 + 127 * math.sin(2 * math.pi * (t + 1.0 / 3)))
        b = int(128 + 127 * math.sin(2 * math.pi * (t + 2.0 / 3)))
        pal[i] = (r, g, b)
    return pal

FIRE_PAL   = make_fire_palette()
PLASMA_PAL = make_plasma_palette()

# ---------------------------------------------------------------------------
# Helper: hsv -> rgb tuple
# ---------------------------------------------------------------------------

def hsv_color(h, s=1.0, v=1.0):
    """Return (r, g, b) tuple from hue [0,360], saturation, value [0,1]."""
    h = h % 360
    hi = int(h / 60) % 6
    f  = h / 60.0 - int(h / 60)
    p, q, t_ = v*(1-s), v*(1-f*s), v*(1-(1-f)*s)
    table = [(v,t_,p),(q,v,p),(p,v,t_),(p,q,v),(t_,p,v),(v,p,q)]
    r, g, b = table[hi]
    return (int(r*255), int(g*255), int(b*255))

# ===========================================================================
# EFFECT BASE
# ===========================================================================

class Effect:
    name = "EFFECT"

    def __init__(self, screen: pygame.Surface):
        self.screen = screen
        self.W, self.H = screen.get_size()
        self.t = 0.0

    def update(self, dt: float):
        self.t += dt

    def draw(self):
        raise NotImplementedError

    def get_name(self):
        return self.name

# ===========================================================================
# 1. STARFIELD
# ===========================================================================

class StarField(Effect):
    """Classic 3-D warp-speed starfield. Staple of every QBasic demo."""
    name = "STARFIELD"
    NUM_STARS = 350
    SPEED     = 2.5

    def __init__(self, screen):
        super().__init__(screen)
        self.stars = self._spawn_all()

    def _spawn_all(self):
        return [[random.uniform(-1, 1),
                 random.uniform(-1, 1),
                 random.uniform(0.05, 1.0)] for _ in range(self.NUM_STARS)]

    def _reset(self, star):
        star[0] = random.uniform(-1, 1)
        star[1] = random.uniform(-1, 1)
        star[2] = 1.0

    def update(self, dt):
        super().update(dt)
        for s in self.stars:
            s[2] -= self.SPEED * dt * 0.3
            if s[2] <= 0:
                self._reset(s)

    def draw(self):
        self.screen.fill((0, 0, 0))
        cx, cy = self.W // 2, self.H // 2
        for x, y, z in self.stars:
            sx = int(cx + x / z * cx)
            sy = int(cy + y / z * cy)
            if 0 <= sx < self.W and 0 <= sy < self.H:
                b    = int((1.0 - z) * 255)
                size = max(1, int((1.0 - z) * 4))
                pygame.draw.circle(self.screen, (b, b, b), (sx, sy), size)

# ===========================================================================
# 2. PLASMA
# ===========================================================================

class Plasma(Effect):
    """Smooth sine-wave colour plasma — the QBasic crowd-pleaser."""
    name = "PLASMA"
    SCALE = 4   # render at 1/SCALE resolution then upscale

    def __init__(self, screen):
        super().__init__(screen)
        self.sw = self.W // self.SCALE
        self.sh = self.H // self.SCALE
        self.surf = pygame.Surface((self.sw, self.sh))
        xs = np.arange(self.sw, dtype=np.float32)
        ys = np.arange(self.sh, dtype=np.float32)
        self.X, self.Y = np.meshgrid(xs, ys)          # shape (sh, sw)
        self.D = np.sqrt((self.X - self.sw/2)**2 + (self.Y - self.sh/2)**2)

    def draw(self):
        t = self.t
        v  = np.sin(self.X * 0.13 + t)
        v += np.sin(self.Y * 0.13 + t * 1.1)
        v += np.sin((self.X + self.Y) * 0.09 + t * 0.8)
        v += np.sin(self.D * 0.18)
        idx = ((v + 4.0) / 8.0 * 255).astype(np.uint8)   # 0-255
        rgb = PLASMA_PAL[idx]                              # (sh, sw, 3)
        # pygame surfarray expects (w, h, 3)
        pygame.surfarray.blit_array(self.surf, rgb.transpose(1, 0, 2))
        scaled = pygame.transform.scale(self.surf, (self.W, self.H))
        self.screen.blit(scaled, (0, 0))

# ===========================================================================
# 3. FIRE
# ===========================================================================

class Fire(Effect):
    """Doom-style fire propagation — THE classic QBasic/DOS effect."""
    name = "FIRE"
    SCALE = 3

    def __init__(self, screen):
        super().__init__(screen)
        self.fw = self.W // self.SCALE
        self.fh = self.H // self.SCALE
        self.buf = np.zeros((self.fh, self.fw), dtype=np.int32)
        self.surf = pygame.Surface((self.fw, self.fh))

    def update(self, dt):
        super().update(dt)
        # Seed the bottom row with heat
        self.buf[-1, :] = np.random.randint(200, 256, self.fw)
        # Spread upward
        rolled = (
            np.roll(self.buf, -1, axis=0) +
            np.roll(self.buf, -1, axis=1) +
            np.roll(self.buf, -1, axis=0) +
            np.roll(self.buf, -2, axis=0)
        ) // 4
        decay = np.random.randint(0, 3, self.buf.shape)
        self.buf[:-1, :] = np.clip(rolled[:-1, :] - decay[:-1, :], 0, 255)

    def draw(self):
        idx = self.buf.astype(np.uint8)
        rgb = FIRE_PAL[idx]
        pygame.surfarray.blit_array(self.surf, rgb.transpose(1, 0, 2))
        scaled = pygame.transform.scale(self.surf, (self.W, self.H))
        self.screen.blit(scaled, (0, 0))

# ===========================================================================
# 4. TUNNEL
# ===========================================================================

class Tunnel(Effect):
    """Infinite zooming tunnel — required viewing for any 90s demo."""
    name = "TUNNEL"
    SCALE = 4
    TEX   = 64

    def __init__(self, screen):
        super().__init__(screen)
        self.sw = self.W // self.SCALE
        self.sh = self.H // self.SCALE
        self.surf = pygame.Surface((self.sw, self.sh))
        self._build_lut()
        self._build_texture()

    def _build_texture(self):
        T = self.TEX
        self.tex = np.zeros((T, T, 3), dtype=np.uint8)
        for y in range(T):
            for x in range(T):
                if (x // 8 + y // 8) % 2 == 0:
                    self.tex[y, x] = (220, 180, 0)
                else:
                    self.tex[y, x] = (0, 20, 120)

    def _build_lut(self):
        T = self.TEX
        sw, sh = self.sw, self.sh
        cx, cy = sw / 2, sh / 2
        xs = np.arange(sw, dtype=np.float32) - cx + 0.5
        ys = np.arange(sh, dtype=np.float32) - cy + 0.5
        X, Y = np.meshgrid(xs, ys)
        r = np.sqrt(X**2 + Y**2)
        r[sh//2, sw//2] = 0.001   # avoid div0
        self.ang_lut  = (np.arctan2(Y, X) / np.pi * T / 2).astype(np.int32)
        self.dist_lut = (T * 32.0 / r).astype(np.int32) % T

    def draw(self):
        t = self.t
        sx = int(self.TEX * t * 0.6)
        sy = int(self.TEX * t * 0.25)
        u = (self.dist_lut + sx) % self.TEX
        v = (self.ang_lut  + sy) % self.TEX
        # index texture
        rgb = self.tex[v, u]                       # (sh, sw, 3)
        pygame.surfarray.blit_array(self.surf, rgb.transpose(1, 0, 2))
        scaled = pygame.transform.scale(self.surf, (self.W, self.H))
        self.screen.blit(scaled, (0, 0))

# ===========================================================================
# 5. ROTOZOOM
# ===========================================================================

class Rotozoom(Effect):
    """Rotating + zooming checkerboard — demo-scene 101."""
    name = "ROTOZOOM"
    SCALE = 3
    TEX   = 128

    def __init__(self, screen):
        super().__init__(screen)
        self.sw = self.W // self.SCALE
        self.sh = self.H // self.SCALE
        self.surf = pygame.Surface((self.sw, self.sh))
        # Texture
        T = self.TEX
        self.tex = np.zeros((T, T, 3), dtype=np.uint8)
        for y in range(T):
            for x in range(T):
                if (x // 16 + y // 16) % 2 == 0:
                    self.tex[y, x] = (255, 220, 0)
                else:
                    self.tex[y, x] = (0, 20, 160)
        xs = np.arange(self.sw, dtype=np.float32) - self.sw / 2
        ys = np.arange(self.sh, dtype=np.float32) - self.sh / 2
        self.X, self.Y = np.meshgrid(xs, ys)

    def draw(self):
        T   = self.TEX
        ang = self.t * 0.9
        z   = 1.4 + math.sin(self.t * 0.6) * 0.8
        ca  = math.cos(ang) / z
        sa  = math.sin(ang) / z
        u = ((ca * self.X - sa * self.Y).astype(np.int32)) % T
        v = ((sa * self.X + ca * self.Y).astype(np.int32)) % T
        rgb = self.tex[v, u]
        pygame.surfarray.blit_array(self.surf, rgb.transpose(1, 0, 2))
        scaled = pygame.transform.scale(self.surf, (self.W, self.H))
        self.screen.blit(scaled, (0, 0))

# ===========================================================================
# 6. BOUNCING LINES
# ===========================================================================

class BouncingLines(Effect):
    """Coloured trailing lines bouncing off the screen edges."""
    name = "BOUNCING LINES"
    MAX_TRAIL = 70
    NUM_LINES = 3

    def __init__(self, screen):
        super().__init__(screen)
        self.endpoints = []
        for _ in range(self.NUM_LINES * 2):
            self.endpoints.append({
                'x': random.uniform(0, self.W),
                'y': random.uniform(0, self.H),
                'vx': random.uniform(-180, 180),
                'vy': random.uniform(-180, 180),
            })
        self.trail = []

    def update(self, dt):
        super().update(dt)
        for ep in self.endpoints:
            ep['x'] += ep['vx'] * dt
            ep['y'] += ep['vy'] * dt
            if ep['x'] < 0:      ep['x'] = 0;       ep['vx'] *= -1
            if ep['x'] > self.W: ep['x'] = self.W;  ep['vx'] *= -1
            if ep['y'] < 0:      ep['y'] = 0;       ep['vy'] *= -1
            if ep['y'] > self.H: ep['y'] = self.H;  ep['vy'] *= -1
        snapshot = [(ep['x'], ep['y']) for ep in self.endpoints]
        self.trail.append(snapshot)
        if len(self.trail) > self.MAX_TRAIL:
            self.trail.pop(0)

    def draw(self):
        self.screen.fill((0, 0, 0))
        n = len(self.trail)
        for i, frame in enumerate(self.trail):
            alpha = i / n
            hue   = (self.t * 50 + i * 4) % 360
            color = hsv_color(hue, 1.0, alpha)
            for j in range(0, len(frame) - 1, 2):
                p1 = (int(frame[j][0]),   int(frame[j][1]))
                p2 = (int(frame[j+1][0]), int(frame[j+1][1]))
                pygame.draw.line(self.screen, color, p1, p2, 1)

# ===========================================================================
# 7. LISSAJOUS
# ===========================================================================

class Lissajous(Effect):
    """Animated Lissajous figures — math made beautiful."""
    name = "LISSAJOUS"
    MAX_TRAIL = 3000

    def __init__(self, screen):
        super().__init__(screen)
        self.trail = []
        self.combos = [(3,4),(5,4),(3,2),(5,6),(7,6)]
        self.combo_idx = 0
        self.combo_timer = 0.0

    def update(self, dt):
        super().update(dt)
        self.combo_timer += dt
        if self.combo_timer > 8.0:
            self.combo_timer = 0.0
            self.combo_idx   = (self.combo_idx + 1) % len(self.combos)
            self.trail.clear()
        a, b = self.combos[self.combo_idx]
        delta = self.t * 0.4
        tt    = self.t * 1.8
        x = int(self.W / 2 + self.W * 0.42 * math.sin(a * tt + delta))
        y = int(self.H / 2 + self.H * 0.42 * math.sin(b * tt))
        self.trail.append((x, y))
        if len(self.trail) > self.MAX_TRAIL:
            self.trail.pop(0)

    def draw(self):
        self.screen.fill((0, 0, 0))
        n = len(self.trail)
        if n < 2:
            return
        for i in range(1, n):
            alpha = i / n
            hue   = (alpha * 360 + self.t * 25) % 360
            color = hsv_color(hue, 1.0, alpha)
            pygame.draw.line(self.screen, color, self.trail[i-1], self.trail[i], 2)

# ===========================================================================
# 8. SINE SCROLLER
# ===========================================================================

class SineScroller(Effect):
    """Classic copper-bar sine scroller — see it in every BASIC demo."""
    name = "SINE SCROLLER"
    SPEED     = 130
    AMPLITUDE = 90
    TEXT      = ("*** HELLO WORLD *** CLASSIC QBASIC DEMO SCENE ***  "
                 "10 PRINT CHR$(205.5+RND(1)); : GOTO 10  *** "
                 "PYTHON RULES *** GREETINGS TO ALL CODERS ***  ")

    def __init__(self, screen):
        super().__init__(screen)
        self.font      = pygame.font.SysFont("Courier New", 38, bold=True)
        self.char_w    = self.font.size("A")[0]
        self.scroll_x  = float(self.W)

    def update(self, dt):
        super().update(dt)
        self.scroll_x -= self.SPEED * dt
        total = len(self.TEXT) * self.char_w
        if self.scroll_x < -total:
            self.scroll_x = float(self.W)

    def draw(self):
        self.screen.fill((0, 0, 30))
        # Animated background waves
        for k in range(6):
            pts = []
            for x in range(0, self.W, 4):
                y = self.H // 2 + int(45 * math.sin(x * 0.015 * (k+1) + self.t * (k*0.3+0.4)))
                pts.append((x, y))
            if len(pts) > 1:
                color = hsv_color((k * 60 + self.t * 18) % 360, 0.8, 0.35)
                pygame.draw.lines(self.screen, color, False, pts, 1)
        # Draw each character on a sine curve
        cy = self.H // 2
        for i, ch in enumerate(self.TEXT):
            x = int(self.scroll_x + i * self.char_w)
            if -self.char_w < x < self.W + self.char_w:
                y = cy + int(self.AMPLITUDE * math.sin(i * 0.28 + self.t * 2.5))
                hue   = (i * 8 + self.t * 55) % 360
                color = hsv_color(hue)
                surf  = self.font.render(ch, True, color)
                self.screen.blit(surf, (x, y - surf.get_height() // 2))

# ===========================================================================
# 9. EXPANDING CIRCLES (MOIRE)
# ===========================================================================

class ExpandingCircles(Effect):
    """Ripple rings expanding from a drifting origin — easy moire magic."""
    name = "EXPANDING CIRCLES"
    SPAWN_EVERY = 0.28
    FADE_RATE   = 0.25

    def __init__(self, screen):
        super().__init__(screen)
        self.rings = []
        self.spawn_t = 0.0

    def update(self, dt):
        super().update(dt)
        self.spawn_t += dt
        if self.spawn_t >= self.SPAWN_EVERY:
            self.spawn_t = 0.0
            cx = self.W//2 + int(math.sin(self.t * 0.7) * self.W * 0.22)
            cy = self.H//2 + int(math.cos(self.t * 0.5) * self.H * 0.22)
            hue = (self.t * 55) % 360
            self.rings.append({'x': cx, 'y': cy, 'r': 0.0, 'hue': hue, 'life': 1.0})
        for ring in self.rings:
            ring['r']    += 210 * dt
            ring['life'] -= self.FADE_RATE * dt
        self.rings = [r for r in self.rings if r['life'] > 0]

    def draw(self):
        self.screen.fill((0, 0, 0))
        for ring in self.rings:
            color = hsv_color(ring['hue'], 1.0, ring['life'])
            r = int(ring['r'])
            if r > 0:
                pygame.draw.circle(self.screen, color, (ring['x'], ring['y']), r, 2)

# ===========================================================================
# 10. DNA HELIX
# ===========================================================================

class DNAHelix(Effect):
    """Spinning double-helix — looked futuristic on a 256-colour screen."""
    name = "DNA HELIX"
    SEGMENTS = 44
    RADIUS   = 160

    def __init__(self, screen):
        super().__init__(screen)

    def draw(self):
        self.screen.fill((0, 0, 0))
        cx       = self.W // 2
        seg_h    = self.H / self.SEGMENTS
        for i in range(self.SEGMENTS):
            y     = int(i * seg_h + seg_h / 2)
            phase = i * math.pi / 5.5 + self.t * 2.0
            x1    = int(cx + self.RADIUS * math.sin(phase))
            z1    = math.cos(phase)
            x2    = int(cx + self.RADIUS * math.sin(phase + math.pi))
            z2    = math.cos(phase + math.pi)
            r1    = max(3, int(9 * (z1 + 1.6) / 2.6))
            r2    = max(3, int(9 * (z2 + 1.6) / 2.6))
            h1    = (i * 9  + self.t * 28) % 360
            h2    = (h1 + 180) % 360
            c1    = hsv_color(h1, 1.0, 0.5 + 0.5 * z1)
            c2    = hsv_color(h2, 1.0, 0.5 + 0.5 * z2)
            # Connecting rung
            pygame.draw.line(self.screen, (30, 30, 70), (x1, y), (x2, y), 1)
            pygame.draw.circle(self.screen, c1, (x1, y), r1)
            pygame.draw.circle(self.screen, c2, (x2, y), r2)

# ===========================================================================
# 11. MATRIX RAIN
# ===========================================================================

class MatrixRain(Effect):
    """Falling green glyphs — every 90s programmer's screensaver."""
    name = "MATRIX RAIN"

    def __init__(self, screen):
        super().__init__(screen)
        self.font   = pygame.font.SysFont("Courier New", 16, bold=True)
        self.cw, self.ch = 16, 18
        self.cols   = self.W // self.cw
        self.rows   = self.H // self.ch
        self.drops  = [random.randint(-self.rows, 0) for _ in range(self.cols)]
        self.speeds = [random.uniform(8, 22) for _ in range(self.cols)]
        self.bright = np.zeros((self.rows, self.cols), dtype=np.float32)
        self.glyphs = np.full((self.rows, self.cols), ' ', dtype='U1')
        self.CHARS  = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789@#$%^&"

    def update(self, dt):
        super().update(dt)
        for col in range(self.cols):
            self.drops[col] += self.speeds[col] * dt
            row = int(self.drops[col])
            if 0 <= row < self.rows:
                self.bright[row, col] = 1.0
                self.glyphs[row, col] = random.choice(self.CHARS)
            if row >= self.rows:
                self.drops[col]  = random.randint(-self.rows // 2, 0)
                self.speeds[col] = random.uniform(8, 22)
        self.bright = np.maximum(0.0, self.bright - dt * 0.6)

    def draw(self):
        self.screen.fill((0, 0, 0))
        for row in range(self.rows):
            for col in range(self.cols):
                b = float(self.bright[row, col])
                if b < 0.04:
                    continue
                head = int(self.drops[col]) == row
                if head:
                    color = (210, 255, 210)
                else:
                    g = int(b * 210)
                    color = (0, g, 0)
                surf = self.font.render(self.glyphs[row, col], True, color)
                self.screen.blit(surf, (col * self.cw, row * self.ch))

# ===========================================================================
# 12. COLOUR BARS
# ===========================================================================

class ColourBars(Effect):
    """Animated HUES/colour bars — the QBasic 'LINE' command at its finest."""
    name = "COLOUR BARS"
    NUM_BARS = 24

    def draw(self):
        bar_h = self.H / self.NUM_BARS
        for i in range(self.NUM_BARS):
            hue   = (i / self.NUM_BARS * 360 + self.t * 40) % 360
            color = hsv_color(hue)
            rect  = pygame.Rect(0, int(i * bar_h), self.W, int(bar_h) + 1)
            pygame.draw.rect(self.screen, color, rect)
        # Animated scan line overlay
        scan_y = int((self.t * 90) % self.H)
        for dy in range(8):
            y = (scan_y + dy) % self.H
            bright = 1.0 - dy / 8.0
            overlay = pygame.Surface((self.W, 1), pygame.SRCALPHA)
            overlay.fill((255, 255, 255, int(bright * 80)))
            self.screen.blit(overlay, (0, y))

# ===========================================================================
# 13. BOUNCING BALL
# ===========================================================================

class BouncingBall(Effect):
    """Simple ball bouncing off walls — the first thing you wrote in BASIC."""
    name = "BOUNCING BALL"
    TRAIL_LEN = 80

    def __init__(self, screen):
        super().__init__(screen)
        self.x  = float(self.W // 2)
        self.y  = float(self.H // 2)
        self.vx = random.uniform(200, 360)
        self.vy = random.uniform(150, 280)
        self.r  = 28
        self.trail = []

    def update(self, dt):
        super().update(dt)
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.x - self.r < 0:      self.x = self.r;         self.vx = abs(self.vx)
        if self.x + self.r > self.W: self.x = self.W - self.r; self.vx = -abs(self.vx)
        if self.y - self.r < 0:      self.y = self.r;         self.vy = abs(self.vy)
        if self.y + self.r > self.H: self.y = self.H - self.r; self.vy = -abs(self.vy)
        self.trail.append((int(self.x), int(self.y)))
        if len(self.trail) > self.TRAIL_LEN:
            self.trail.pop(0)

    def draw(self):
        self.screen.fill((0, 0, 0))
        n = len(self.trail)
        for i, pos in enumerate(self.trail):
            alpha = i / n
            hue   = (self.t * 60 + i * 3) % 360
            color = hsv_color(hue, 1.0, alpha * 0.7)
            size  = max(1, int(self.r * alpha * 0.8))
            pygame.draw.circle(self.screen, color, pos, size)
        hue   = (self.t * 60) % 360
        color = hsv_color(hue)
        pygame.draw.circle(self.screen, color, (int(self.x), int(self.y)), self.r)
        pygame.draw.circle(self.screen, (255,255,255), (int(self.x)-8, int(self.y)-8), 6)

# ===========================================================================
# 14. SIERPINSKI
# ===========================================================================

class Sierpinski(Effect):
    """Sierpinski triangle drawn with the chaos game — recursive beauty."""
    name = "SIERPINSKI"
    MAX_DOTS = 80000
    BATCH    = 800

    def __init__(self, screen):
        super().__init__(screen)
        margin = 40
        self.vertices = [
            (self.W // 2,          margin),
            (margin,               self.H - margin),
            (self.W - margin,      self.H - margin),
        ]
        self.px, self.py = float(self.W // 2), float(self.H // 2)
        self.surf = pygame.Surface((self.W, self.H))
        self.surf.fill((0, 0, 0))
        self.dot_count = 0
        self.hue = 0.0

    def update(self, dt):
        super().update(dt)
        self.hue = (self.hue + dt * 30) % 360
        if self.dot_count < self.MAX_DOTS:
            for _ in range(self.BATCH):
                vx, vy = random.choice(self.vertices)
                self.px = (self.px + vx) / 2
                self.py = (self.py + vy) / 2
                color = hsv_color(self.hue, 1.0, 0.9)
                self.surf.set_at((int(self.px), int(self.py)), color)
                self.dot_count += 1
                self.hue = (self.hue + 0.02) % 360

    def draw(self):
        self.screen.blit(self.surf, (0, 0))
        if self.dot_count >= self.MAX_DOTS:
            # Gentle colour cycle — re-draw entire surface over time
            fade = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
            fade.fill((0, 0, 0, 4))
            self.surf.blit(fade, (0, 0))
            self.dot_count = 0

# ===========================================================================
# 15. WAVEFORM GARDEN
# ===========================================================================

class WaveformGarden(Effect):
    """Overlapping animated sine waves — the QBasic SCREEN 12 garden."""
    name = "WAVEFORM GARDEN"
    NUM_WAVES = 14

    def draw(self):
        self.screen.fill((0, 0, 0))
        for k in range(self.NUM_WAVES):
            pts = []
            freq  = 0.008 + k * 0.004
            amp   = 60    + k * 12
            phase = self.t * (0.4 + k * 0.12) + k * 1.1
            cy    = self.H // 2 + int(math.sin(self.t * 0.3 + k) * 80)
            for x in range(0, self.W, 3):
                y = cy + int(amp * math.sin(freq * x + phase))
                pts.append((x, y))
            if len(pts) > 1:
                hue   = (k * 26 + self.t * 22) % 360
                color = hsv_color(hue, 0.9, 0.9)
                pygame.draw.lines(self.screen, color, False, pts, 2)

# ===========================================================================
# MAIN VISUALIZER ENGINE
# ===========================================================================

EFFECT_CLASSES = [
    StarField,
    Plasma,
    Fire,
    Tunnel,
    Rotozoom,
    BouncingLines,
    Lissajous,
    SineScroller,
    ExpandingCircles,
    DNAHelix,
    MatrixRain,
    ColourBars,
    BouncingBall,
    Sierpinski,
    WaveformGarden,
]

class Visualizer:
    AUTO_CYCLE_TIME = 12.0   # seconds per effect in auto mode

    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption(TITLE)
        self.clock  = pygame.time.Clock()
        self.font   = pygame.font.SysFont("Courier New", 20, bold=True)
        self.sfont  = pygame.font.SysFont("Courier New", 14)
        self.idx       = 0
        self.effects   = [cls(self.screen) for cls in EFFECT_CLASSES]
        self.ui_timer  = 0.0
        self.auto      = False
        self.auto_t    = 0.0
        self.show_fps  = False
        self.fps_buf   = []

    # -----------------------------------------------------------------------

    def _effect(self):
        return self.effects[self.idx]

    def _next(self):
        self.idx     = (self.idx + 1) % len(self.effects)
        self.ui_timer = 0.0
        self.auto_t   = 0.0

    def _prev(self):
        self.idx     = (self.idx - 1) % len(self.effects)
        self.ui_timer = 0.0
        self.auto_t   = 0.0

    # -----------------------------------------------------------------------

    def _draw_ui(self, alpha):
        eff    = self._effect()
        name   = eff.get_name()
        num    = f"{self.idx + 1}/{len(self.effects)}"
        title  = f"[ {name} ]  {num}"
        surf   = self.font.render(title, True, (255, 255, 80))
        surf.set_alpha(int(alpha * 255))
        self.screen.blit(surf, (10, 8))

        ctrl  = "LEFT/RIGHT: change   SPACE: next   A: auto-cycle   F: fps   ESC: quit"
        cs    = self.sfont.render(ctrl, True, (160, 160, 160))
        cs.set_alpha(int(alpha * 210))
        self.screen.blit(cs, (10, HEIGHT - 24))

        # Dot indicators
        for i in range(len(self.effects)):
            active = (i == self.idx)
            color  = (255, 240, 0) if active else (70, 70, 70)
            r      = 7 if active else 4
            pygame.draw.circle(self.screen, color, (14 + i * 20, 40), r)

        if self.auto:
            bar_w  = int((1.0 - self.auto_t / self.AUTO_CYCLE_TIME) * 140)
            pygame.draw.rect(self.screen, (0, 180, 0), (WIDTH - 155, 8, 140, 12), 1)
            pygame.draw.rect(self.screen, (0, 220, 0), (WIDTH - 155, 8, bar_w, 12))
            lbl = self.sfont.render("AUTO", True, (0, 240, 0))
            lbl.set_alpha(int(alpha * 255))
            self.screen.blit(lbl, (WIDTH - 155, 22))

    # -----------------------------------------------------------------------

    def run(self):
        running = True
        while running:
            dt = min(self.clock.tick(FPS_CAP) / 1000.0, 0.05)

            # --- Events ---
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    if   ev.key in (pygame.K_ESCAPE, pygame.K_q):
                        running = False
                    elif ev.key in (pygame.K_RIGHT, pygame.K_SPACE):
                        self._next()
                    elif ev.key == pygame.K_LEFT:
                        self._prev()
                    elif ev.key == pygame.K_a:
                        self.auto   = not self.auto
                        self.auto_t = 0.0
                    elif ev.key == pygame.K_f:
                        self.show_fps = not self.show_fps
                elif ev.type == pygame.MOUSEBUTTONDOWN:
                    if   ev.button == 1: self._next()
                    elif ev.button == 3: self._prev()

            # --- Auto-cycle ---
            if self.auto:
                self.auto_t += dt
                if self.auto_t >= self.AUTO_CYCLE_TIME:
                    self._next()

            # --- UI fade ---
            self.ui_timer += dt

            # --- Update & Draw ---
            eff = self._effect()
            eff.update(dt)
            eff.draw()

            # --- Overlay UI ---
            fade_start = 2.5
            fade_dur   = 1.8
            if self.ui_timer < fade_start + fade_dur:
                alpha = 1.0
                if self.ui_timer > fade_start:
                    alpha = max(0.0, 1.0 - (self.ui_timer - fade_start) / fade_dur)
                if alpha > 0:
                    self._draw_ui(alpha)

            # --- FPS ---
            if self.show_fps:
                self.fps_buf.append(self.clock.get_fps())
                if len(self.fps_buf) > 30:
                    self.fps_buf.pop(0)
                fps  = sum(self.fps_buf) / len(self.fps_buf)
                fs   = self.sfont.render(f"FPS {fps:.0f}", True, (200, 200, 200))
                self.screen.blit(fs, (WIDTH - 80, HEIGHT - 24))

            pygame.display.flip()

        pygame.quit()
        sys.exit()


# ===========================================================================
# ENTRY POINT
# ===========================================================================

if __name__ == "__main__":
    Visualizer().run()
