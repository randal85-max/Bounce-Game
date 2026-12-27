"""
BOUNCE - Classic Ball Adventure
Developed by CA Randal Rodrigues

Run:      pip install pygame-ce     then     python bounce.py
Controls: Left/Right or A/D move, Space/Up/W jump (hold = higher),
          Down/S roll without bouncing, Esc pause, R restart,
          M sound on/off, F11 full screen.

Code layout:  1 constants | 2 levels | 3 world & physics | 4 save data
              5 sound     | 6 graphics | 7 screens / app  | 8 entry point
"""
import json
import math
import os
import random
import sys
from array import array

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

# =====================================================================
# 1. CONSTANTS
# =====================================================================
TITLE = "Bounce - Classic Ball Adventure"
CREDIT = "Developed by CA Randal Rodrigues"
W, H = 960, 600
T = 40                      # tile size in pixels
ROWS = 15
FPS = 60
DT = 1.0 / 120.0            # fixed physics step
R = 15                      # ball radius

GRAVITY = 1800.0
JUMP_V = 690.0
MAX_RUN = 260.0
ACCEL = 1700.0
AIR_ACCEL = 1300.0
FRICTION = 1500.0
ICE_ACCEL = 650.0
ICE_FRICTION = 90.0
MAX_FALL = 900.0
BOUNCE_LEVELS = [("Off", 0.0), ("Low", 150.0), ("Medium", 215.0), ("High", 290.0)]
POWER_TIME = {"super": 10.0, "speed": 9.0, "shield": 9.0, "magnet": 10.0, "slow": 9.0}
POWER_NAME = {"super": "Super Bounce", "speed": "Speed Boost", "shield": "Shield",
              "magnet": "Magnet", "slow": "Slow Motion", "life": "Extra Life"}
POWER_COLOR = {"super": (255, 120, 220), "speed": (255, 190, 40), "shield": (80, 200, 255),
               "magnet": (240, 70, 70), "slow": (150, 130, 255), "life": (90, 230, 110)}
START_LIVES = 5

WORLDS = ["Green Hills", "Underground Caves", "Lava World", "Ice World",
          "Industrial World", "Sky World"]

SOLID_CHARS = "#BIG/\\CVU"


# =====================================================================
# 2. LEVELS  (built from reusable segments so each one can be tested)
# =====================================================================
class Builder:
    """Builds a level left to right. `g` is the row of the current ground surface."""

    def __init__(self, world, name):
        self.world = world
        self.name = name
        self.g = 11
        self.x = 0
        self.cells = {}
        self.rings, self.powers, self.checkpoints, self.keys = [], [], [], []
        self.movers, self.blades, self.saws, self.enemies = [], [], [], []
        self.fallers, self.portals, self.signs, self.waypoints = [], [], [], []
        self.start = (2.5 * T, 10.5 * T)
        self.exit = None
        self.ground_char = "I" if world == 3 else "#"
        self._start()

    # ---- primitives -------------------------------------------------
    def set(self, x, y, ch):
        if 0 <= y < ROWS:
            self.cells[(x, y)] = ch

    def column(self, x, g=None):
        g = self.g if g is None else g
        for y in range(g, ROWS):
            self.set(x, y, self.ground_char)

    def ring(self, x, y):
        self.rings.append(((x + 0.5) * T, (y + 0.5) * T))

    def power(self, x, y, kind):
        self.powers.append(((x + 0.5) * T, (y + 0.5) * T, kind))

    def waypoint(self, x, y):
        self.waypoints.append(((x + 0.5) * T, (y + 0.5) * T))

    # ---- segments ---------------------------------------------------
    def _start(self):
        for y in range(ROWS):
            self.set(0, y, self.ground_char)
        for x in range(1, 7):
            self.column(x)
        self.x = 7

    def flat(self, n=4, rings=0, height=1):
        for i in range(n):
            self.column(self.x + i)
        if rings:
            step = n / (rings + 1)
            for k in range(rings):
                self.ring(self.x + int(step * (k + 1)), self.g - height)
        self.x += n
        return self

    def sign(self, text):
        lane = 6.6 if len(self.signs) % 2 else 5.2     # stagger so signs never overlap
        self.signs.append(((self.x + 1.5) * T, (self.g - lane) * T, text))
        return self

    def checkpoint(self):
        self.flat(3)
        self.checkpoints.append(((self.x - 2 + 0.5) * T, self.g * T))
        return self

    def gap(self, w=2, ring=True):
        if ring:
            self.ring(self.x + w // 2, self.g - 3)
        self.x += w
        return self.flat(3)

    def spikes(self, n=1, ring=True):
        self.flat(1)
        for i in range(n):
            self.column(self.x + i)
            self.set(self.x + i, self.g - 1, "^")
        if ring:
            self.ring(self.x + n // 2, self.g - 3)
        self.x += n
        return self.flat(3)

    def step(self, rise):
        """Change ground height by at most 2 tiles (positive = up)."""
        self.flat(2)
        self.g -= max(-2, min(2, rise))
        return self.flat(3)

    def hill(self, h=2, rings=2):
        for i in range(h):
            self.column(self.x, self.g - i)
            self.set(self.x, self.g - i - 1, "/")
            self.x += 1
        top = self.g - h
        for i in range(4):
            self.column(self.x, top)
            if i < rings:
                self.ring(self.x + 1, top - 1)
            self.x += 1
        for i in range(h):
            self.column(self.x, top + i + 1)
            self.set(self.x, top + i, "\\")
            self.x += 1
        return self.flat(3)

    def ledges(self, high=False):
        base = self.x
        for i in range(12):
            self.column(base + i)
        for i in range(2, 5):
            self.set(base + i, self.g - 2, "B")
        self.ring(base + 3, self.g - 3)
        for i in range(6, 9):
            self.set(base + i, self.g - 4, "B")
        self.ring(base + 7, self.g - 5)
        if high:
            self.ring(base + 10, self.g - 2)
        self.x += 12
        return self.flat(2)

    def tunnel(self, n=6, spikes=False):
        self.flat(2)
        for i in range(n):
            self.column(self.x + i)
            for y in range(0, self.g - 3):
                self.set(self.x + i, y, self.ground_char)
            if spikes and i % 3 == 1:
                self.set(self.x + i, self.g - 3, "v")
        self.ring(self.x + 1, self.g - 1)
        self.ring(self.x + n - 1, self.g - 1)
        self.x += n
        return self.flat(3)

    def water(self, w=6):
        self.flat(1)
        for i in range(w):
            self.column(self.x + i, self.g + 3)
            for y in range(self.g, self.g + 3):
                self.set(self.x + i, y, "W")
        self.ring(self.x + 1, self.g + 1)
        self.ring(self.x + w // 2, self.g + 2)
        self.ring(self.x + w - 2, self.g + 1)
        self.x += w
        return self.flat(4)

    def lava_pit(self, w):
        for i in range(w):
            for y in range(self.g + 2, ROWS):
                self.set(self.x + i, y, "L")
        self.x += w

    def lava_hops(self, n=2):
        self.flat(1)
        for k in range(n):
            self.lava_pit(3)
            if k < n - 1:
                self.column(self.x)
                self.column(self.x + 1)
                self.ring(self.x, self.g - 2)
                self.x += 2
        self.ring(self.x - 2, self.g - 3)
        return self.flat(4)

    def mover_pit(self, w=8, lava=True, period=5.0):
        self.flat(2)
        start = self.x
        if lava:
            self.lava_pit(w)
        else:
            self.x += w
        width = 3
        self.movers.append(dict(x=start * T, y=self.g * T, dx=(w - width) * T, dy=0,
                                w=width * T, period=period, phase=0.0))
        self.ring(start + w // 2, self.g - 2)
        return self.flat(4)

    def lift(self, period=5.0):
        """Vertical platform up to a high shelf holding rings."""
        self.flat(2)
        x = self.x
        for i in range(12):
            self.column(x + i)
        self.movers.append(dict(x=x * T, y=(self.g - 1) * T + 24, dx=0, dy=-5 * T + 20,
                                w=2 * T, period=period, phase=0.0))
        for i in range(3, 7):
            self.set(x + i, self.g - 6, "B")
        self.ring(x + 4, self.g - 7)
        self.ring(x + 6, self.g - 7)
        self.x += 12
        return self.flat(2)

    def crumble(self, w=6):
        self.flat(2)
        for i in range(w):
            self.set(self.x + i, self.g, "C")
        self.ring(self.x + w // 2, self.g - 2)
        self.x += w
        return self.flat(4)

    def vanish(self, pairs=3):
        self.flat(2)
        for k in range(pairs):
            ch = "V" if k % 2 == 0 else "U"
            self.x += 1
            self.set(self.x, self.g, ch)
            self.set(self.x + 1, self.g, ch)
            self.ring(self.x, self.g - 2)
            self.x += 2
        self.x += 1
        return self.flat(4)

    def sky_steps(self, n=3, movers=False):
        """Floating islands over the void."""
        self.flat(2)
        base_g = self.g
        for k in range(n):
            gy = base_g - (1 if k % 2 == 0 else 2)
            if movers and k % 2 == 1:
                self.x += 2
                self.movers.append(dict(x=self.x * T, y=gy * T, dx=0, dy=2 * T,
                                        w=3 * T, period=3.6, phase=k * 0.23))
                self.ring(self.x + 1, gy - 2)
                self.x += 3
            else:
                self.x += 2
                for i in range(3):
                    self.set(self.x + i, gy, "B")
                self.ring(self.x + 1, gy - 2)
                self.x += 3
        self.x += 2
        return self.flat(4)

    def blade(self, speed=1.7, count=1, rings=True):
        for k in range(count):
            self.flat(4)
            self.blades.append(dict(cx=(self.x + 0.5) * T, cy=(self.g - 4) * T,
                                    length=3.45 * T, speed=speed * (-1 if k % 2 else 1),
                                    phase=k * 2.1))
            if rings:
                self.ring(self.x, self.g - 1)
            self.flat(1)
            self.flat(3)
        return self

    def saw(self, period=2.6, count=1):
        for k in range(count):
            self.flat(3)
            self.saws.append(dict(x=(self.x + 0.5) * T, y=(self.g - 5) * T, dx=0,
                                  dy=5 * T - 16, rad=17, period=period, phase=k * 0.37))
            self.ring(self.x, self.g - 1)
            self.flat(3)
        return self

    def falling(self, n=3):
        self.flat(2)
        for k in range(n):
            self.flat(3)
            self.fallers.append(dict(x=self.x * T, y=(self.g - 7) * T,
                                     floor=self.g * T))
            self.ring(self.x, self.g - 1)
            self.flat(1)
        return self.flat(3)

    def enemy(self, span=6, speed=70.0, count=1):
        for k in range(count):
            self.flat(1)
            a = self.x
            self.flat(span)
            self.enemies.append(dict(a=(a + 0.5) * T, b=(a + span - 0.5) * T,
                                     y=self.g * T, speed=speed, phase=k * 0.31))
            self.ring(a + span // 2, self.g - 3)
            self.flat(2)
        return self

    def teleport(self):
        """A sealed wall that can only be crossed through the portals."""
        self.flat(6)
        ax = self.x - 3
        for i in range(3):
            for y in range(ROWS):
                self.set(self.x + i, y, self.ground_char)
        self.x += 3
        self.flat(6)
        bx = self.x - 3
        a = ((ax + 0.5) * T, (self.g - 1) * T)
        b = ((bx + 0.5) * T, (self.g - 1) * T)
        self.portals.append((a, b))
        self.waypoint(ax, self.g - 1)
        self.waypoint(bx + 2, self.g - 1)
        self.ring(bx + 1, self.g - 3)
        return self

    def keygate(self, style="ledge"):
        self.flat(2)
        x = self.x
        for i in range(9):
            self.column(x + i)
        for i in range(2, 4):
            self.set(x + i, self.g - 2, "B")
        for i in range(5, 8):
            self.set(x + i, self.g - 4, "B")
        self.keys.append(((x + 6.5) * T, (self.g - 4.5) * T))
        self.x += 9
        self.flat(2)
        for y in range(0, self.g - 4):
            self.set(self.x, y, self.ground_char)
        for y in range(self.g - 4, self.g):
            self.set(self.x, y, "G")
        self.column(self.x)
        self.x += 1
        return self.flat(3)

    def powerup(self, kind):
        self.flat(2)
        self.power(self.x, self.g - 1, kind)
        return self.flat(2)

    def finish(self):
        self.flat(5)
        self.exit = ((self.x - 2) * T + T / 2, (self.g - 1) * T)
        self.flat(2)
        for y in range(ROWS):
            self.set(self.x, y, self.ground_char)
        self.x += 1
        return self

    def build(self):
        self.width = self.x
        self.grid = [[self.cells.get((x, y), ".") for x in range(self.width)]
                     for y in range(ROWS)]
        self.par = int(self.width * T / MAX_RUN * 1.9 + 14 + 3 * len(self.blades)
                       + 6 * len(self.movers) + 4 * len(self.keys))
        # bottomless columns, shaded when drawn so that pits read as pits
        self.pits, top = {}, self.g
        for x in range(self.width):
            if self.grid[ROWS - 1][x] == ".":
                self.pits[x] = top
            else:
                for y in range(1, ROWS):
                    if self.grid[y][x] in "#I" and self.grid[y - 1][x] not in "#I":
                        top = y
                        break
        return self


def make_level(n):
    """Return level number n (0..17)."""
    world = n // 3
    names = ["First Bounce", "Rolling Meadows", "Ring Ridge",
             "Into the Dark", "Flooded Tunnels", "The Deep Lock",
             "Hot Footing", "Magma Ferry", "Inferno Run",
             "Frozen Slide", "Crystal Cracks", "Blizzard Pass",
             "Gear Works", "Saw Mill", "The Foundry",
             "Cloud Hopper", "Stormy Heights", "Final Ascent"]
    b = Builder(world, names[n])

    if n == 0:
        b.sign("Move: LEFT / RIGHT or A / D").flat(7, rings=2)
        b.sign("Hold SPACE to jump higher").flat(6, rings=1, height=3)
        b.sign("Jump over gaps").gap(2)
        b.sign("Spikes hurt!").spikes(1)
        b.sign("Flags save your place").checkpoint()
        b.sign("Collect EVERY ring").ledges()
        b.sign("Then enter the portal").flat(6, rings=2).finish()
    elif n == 1:
        b.flat(4, rings=1).hill(2).gap(2).powerup("speed").flat(6, rings=3)
        b.spikes(2).checkpoint().step(1).ledges().step(-1)
        b.enemy(6, 60).hill(2).finish()
    elif n == 2:
        b.flat(3).step(2).gap(2).step(-2).spikes(2).water(5).checkpoint()
        b.hill(3, 3).powerup("super").ledges(True).gap(3).enemy(7, 75)
        b.spikes(2).finish()
    elif n == 3:
        b.flat(3, rings=1).spikes(1).tunnel(7).gap(3).checkpoint().falling(2)
        b.powerup("shield").spikes(2).teleport().enemy(6, 70).finish()
    elif n == 4:
        b.flat(2).water(7).spikes(2).tunnel(8, True).checkpoint().water(9)
        b.powerup("magnet").falling(3).gap(3).enemy(7, 80).finish()
    elif n == 5:
        b.flat(2).keygate().spikes(3).checkpoint().falling(3).teleport()
        b.water(8).powerup("life").tunnel(9, True).checkpoint().crumble(5)
        b.enemy(6, 90, 2).finish()
    elif n == 6:
        b.flat(3, rings=1).lava_hops(2).spikes(2).mover_pit(8, True, 5.0)
        b.checkpoint().ledges().lava_hops(3).powerup("slow").saw(3.0).finish()
    elif n == 7:
        b.flat(2).mover_pit(9).checkpoint().crumble(6).spikes(2).lift()
        b.checkpoint().powerup("shield").mover_pit(10, True, 5.5)
        b.saw(2.8, 2).lava_hops(2).finish()
    elif n == 8:
        b.flat(2).lava_hops(3).vanish(3).checkpoint().keygate().falling(2)
        b.mover_pit(10, True, 5.0).checkpoint().powerup("life").blade(1.6, 2)
        b.crumble(7).enemy(6, 100).finish()
    elif n == 9:
        b.flat(8, rings=3).gap(2).flat(5, rings=2).spikes(1).checkpoint()
        b.enemy(8, 60).gap(3).ledges().water(6).flat(5, rings=2).finish()
    elif n == 10:
        b.flat(3).crumble(5).spikes(2).checkpoint().vanish(3).saw(2.8)
        b.powerup("magnet").ledges(True).crumble(7).checkpoint().gap(3)
        b.keygate().enemy(7, 90).finish()
    elif n == 11:
        b.flat(2).gap(3).spikes(2).mover_pit(9, False).checkpoint().blade(1.6, 2)
        b.falling(3).powerup("super").sky_steps(3).checkpoint().teleport()
        b.spikes(3).vanish(3).enemy(8, 90, 2).finish()
    elif n == 12:
        b.flat(2).saw(2.6, 2).checkpoint().mover_pit(9).blade(1.8, 2)
        b.powerup("speed").flat(6, rings=2).spikes(3).lift(4.6).enemy(6, 100)
        b.finish()
    elif n == 13:
        b.flat(2).saw(2.3, 3).checkpoint().keygate().crumble(6).saw(2.4, 2)
        b.checkpoint().powerup("shield").tunnel(9, True).mover_pit(11, True, 4.6)
        b.blade(2.0, 2).finish()
    elif n == 14:
        b.flat(2).blade(2.0, 3).checkpoint().falling(4).vanish(4).checkpoint()
        b.powerup("slow").saw(2.2, 3).keygate().teleport().checkpoint()
        b.mover_pit(11, True, 4.4).enemy(7, 120, 2).powerup("life").finish()
    elif n == 15:
        b.flat(2).sky_steps(3).checkpoint().gap(3).sky_steps(4, True)
        b.powerup("super").ledges(True).mover_pit(9, False).finish()
    elif n == 16:
        b.flat(2).sky_steps(4, True).checkpoint().vanish(4).crumble(7)
        b.checkpoint().blade(1.9, 2).powerup("shield").sky_steps(3)
        b.mover_pit(11, False, 4.6).checkpoint().lift(4.4).enemy(6, 110).finish()
    else:
        b.flat(2).sky_steps(4, True).checkpoint().keygate().blade(2.1, 2)
        b.crumble(8).checkpoint().powerup("life").saw(2.2, 2).teleport()
        b.vanish(4).checkpoint().mover_pit(12, False, 4.8).falling(3)
        b.powerup("super").sky_steps(5, True).checkpoint().enemy(7, 120, 2)
        b.spikes(3).finish()
    return b.build()


NUM_LEVELS = 18


# =====================================================================
# 3. WORLD SIMULATION & PHYSICS (no drawing here, fully deterministic)
# =====================================================================
class Controls:
    __slots__ = ("left", "right", "jump", "down", "jump_pressed")

    def __init__(self, left=False, right=False, jump=False, down=False,
                 jump_pressed=False):
        self.left, self.right, self.jump = left, right, jump
        self.down, self.jump_pressed = down, jump_pressed


def tri_wave(u):
    u %= 1.0
    return 2 * u if u < 0.5 else 2 - 2 * u


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    d = dx * dx + dy * dy
    t = 0.0 if d == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / d))
    cx, cy = ax + t * dx, ay + t * dy
    return math.hypot(px - cx, py - cy), cx, cy


class World:
    SNAP = ("x", "y", "vx", "vy", "grounded", "coyote", "buffer", "jumping",
            "bouncing", "lives", "deaths", "time", "otime", "dead_timer",
            "invuln", "spawn", "won", "game_over", "portal_lock", "in_water",
            "on_ice", "on_slope", "on_mover")

    def __init__(self, level, bounce_v=215.0):
        self.level = level
        self.bounce_v = bounce_v
        self.x, self.y = level.start
        self.vx = self.vy = 0.0
        self.grounded = False
        self.coyote = self.buffer = 0.0
        self.jumping = self.bouncing = False
        self.lives, self.deaths = START_LIVES, 0
        self.time = self.otime = 0.0
        self.dead_timer = 0.0
        self.invuln = 0.0
        self.spawn = level.start
        self.won = self.game_over = False
        self.portal_lock = False
        self.in_water = self.on_ice = self.on_slope = False
        self.on_mover = -1
        self.got_rings, self.got_keys = set(), set()
        self.got_powers, self.got_checks, self.dead_enemies = set(), set(), set()
        self.ring_pos = {}               # rings moved by the magnet
        self.powers = {}                 # kind -> seconds left
        self.crumbles = {}               # (x,y) -> seconds since touched
        self.fall = {}                   # index -> (state, timer, y, vy)
        self.events = []

    # ---- snapshot (used by the automated tests) ----------------------
    def snapshot(self):
        return (tuple(getattr(self, k) for k in self.SNAP),
                set(self.got_rings), set(self.got_keys), set(self.got_powers),
                set(self.got_checks), set(self.dead_enemies), dict(self.ring_pos),
                dict(self.powers), dict(self.crumbles), dict(self.fall))

    def restore(self, s):
        for k, v in zip(self.SNAP, s[0]):
            setattr(self, k, v)
        (self.got_rings, self.got_keys, self.got_powers, self.got_checks,
         self.dead_enemies) = [set(v) for v in s[1:6]]
        self.ring_pos, self.powers, self.crumbles, self.fall = [dict(v) for v in s[6:]]
        self.events = []

    # ---- queries -----------------------------------------------------
    @property
    def rings_left(self):
        return len(self.level.rings) - len(self.got_rings)

    def tile(self, tx, ty):
        lv = self.level
        if tx < 0 or tx >= lv.width:
            return "#"
        if ty < 0 or ty >= ROWS:
            return "."
        return lv.grid[ty][tx]

    def vanish_solid(self, ch, t=None):
        t = self.otime if t is None else t
        return ((t + (0.0 if ch == "V" else 1.0)) % 4.0) < 2.8

    def is_solid(self, tx, ty):
        ch = self.tile(tx, ty)
        if ch not in SOLID_CHARS:
            return False
        if ch == "C":
            return self.crumbles.get((tx, ty), 0.0) < 0.55
        if ch in "VU":
            return self.vanish_solid(ch)
        if ch == "G":
            return len(self.got_keys) < len(self.level.keys)
        return True

    def mover_rect(self, m, t=None):
        t = self.otime if t is None else t
        k = 0.5 - 0.5 * math.cos(2 * math.pi * (t / m["period"] + m["phase"]))
        return (m["x"] + m["dx"] * k, m["y"] + m["dy"] * k, m["w"], 18)

    def saw_pos(self, s):
        k = 0.5 - 0.5 * math.cos(2 * math.pi * (self.otime / s["period"] + s["phase"]))
        return s["x"] + s["dx"] * k, s["y"] + s["dy"] * k

    def blade_tip(self, bl):
        a = bl["phase"] + bl["speed"] * self.otime
        return (bl["cx"] + math.cos(a) * bl["length"],
                bl["cy"] + math.sin(a) * bl["length"])

    def enemy_pos(self, e):
        span = e["b"] - e["a"]
        u = self.otime * e["speed"] / (2 * span) + e["phase"]
        return e["a"] + span * tri_wave(u), e["y"] - 15

    def faller_state(self, i):
        return self.fall.get(i, ("idle", 0.0, self.level.fallers[i]["y"], 0.0))

    def ring_position(self, i):
        return self.ring_pos.get(i, self.level.rings[i])

    def ground_below(self, depth):
        for off in (-R * 0.6, 0, R * 0.6):
            tx = int((self.x + off) // T)
            y = self.y
            while y <= self.y + depth:
                ty = int(y // T)
                if self.is_solid(tx, ty):
                    return True
                y += T / 2
        for m in self.level.movers:
            mx, my, mw, _ = self.mover_rect(m)
            if mx - R < self.x < mx + mw + R and 0 <= my - self.y <= depth:
                return True
        return False

    # ---- collision ---------------------------------------------------
    def _contacts(self):
        """Deepest contact between the ball and any solid: (depth, nx, ny, kind, ref)."""
        x, y = self.x, self.y
        best = None
        x0, x1 = int((x - R) // T), int((x + R) // T)
        y0, y1 = int((y - R) // T), int((y + R) // T)
        for ty in range(y0, y1 + 1):
            for tx in range(x0, x1 + 1):
                if not self.is_solid(tx, ty):
                    continue
                ch = self.tile(tx, ty)
                if ch == "/" or ch == "\\":
                    c = self._tri_contact(tx, ty, ch)
                else:
                    left, top = tx * T, ty * T
                    c = self._rect_contact(left, top, T, T, tx, ty)
                if c and (best is None or c[0] > best[0]):
                    best = (c[0], c[1], c[2], ch, (tx, ty))
        for i, m in enumerate(self.level.movers):
            mx, my, mw, mh = self.mover_rect(m)
            if mx - R < x < mx + mw + R and my - R < y < my + mh + R:
                c = self._rect_contact(mx, my, mw, mh)
                if c and y > my + mh / 2 and self.is_solid(int(x // T), int((y + R + 3) // T)):
                    # pinned between a descending platform and the floor:
                    # slide the ball out sideways instead of squashing it through
                    side = -1.0 if x < mx + mw / 2 else 1.0
                    edge = mx - R - 0.5 if side < 0 else mx + mw + R + 0.5
                    c = (abs(edge - x), side, 0.0)
                if c and (best is None or c[0] > best[0]):
                    best = (c[0], c[1], c[2], "M", i)
        return best

    def _rect_contact(self, left, top, w, h, tx=None, ty=None):
        x, y = self.x, self.y
        cx = min(max(x, left), left + w)
        cy = min(max(y, top), top + h)
        dx, dy = x - cx, y - cy
        d2 = dx * dx + dy * dy
        if d2 >= R * R:
            return None
        if d2 > 1e-9:
            d = math.sqrt(d2)
            return (R - d, dx / d, dy / d)
        # centre is inside the box: leave through the nearest open face
        faces = [(y - top, 0.0, -1.0, 0, -1), (top + h - y, 0.0, 1.0, 0, 1),
                 (x - left, -1.0, 0.0, -1, 0), (left + w - x, 1.0, 0.0, 1, 0)]
        if tx is not None:
            open_faces = [f for f in faces if not self.is_solid(tx + f[3], ty + f[4])]
            faces = open_faces or faces
        dist, nx, ny, _, _ = min(faces)
        return (R + dist, nx, ny)

    def _tri_contact(self, tx, ty, ch):
        left, top = tx * T, ty * T
        right, bot = left + T, top + T
        x, y = self.x, self.y
        if ch == "/":
            pts = ((left, bot), (right, top), (right, bot))
            nx, ny = -0.70710678, -0.70710678
            inside = left <= x <= right and y <= bot and (x - left) + (y - top) >= T
        else:
            pts = ((left, top), (right, bot), (left, bot))
            nx, ny = 0.70710678, -0.70710678
            inside = left <= x <= right and y <= bot and (y - top) >= (x - left)
        if inside:
            depth = R + abs((x - pts[0][0]) * nx + (y - pts[0][1]) * ny)
            return (depth, nx, ny)
        best = None
        for i in range(3):
            a, b = pts[i], pts[(i + 1) % 3]
            d, cx, cy = seg_dist(x, y, a[0], a[1], b[0], b[1])
            if d < R and (best is None or R - d > best[0]) and d > 1e-9:
                best = (R - d, (x - cx) / d, (y - cy) / d)
        return best

    # ---- main step ---------------------------------------------------
    def step(self, c, dt=DT):
        if self.won or self.game_over:
            return
        if self.dead_timer > 0:
            self.dead_timer -= dt
            if self.dead_timer <= 0:
                self._respawn()
            return
        self.time += dt
        slow = 0.4 if "slow" in self.powers else 1.0
        prev_ot = self.otime
        self.otime += dt * slow
        for k in list(self.powers):
            self.powers[k] -= dt
            if self.powers[k] <= 0:
                del self.powers[k]
        self.invuln = max(0.0, self.invuln - dt)

        # carried by a moving platform
        if 0 <= self.on_mover < len(self.level.movers):
            m = self.level.movers[self.on_mover]
            a = self.mover_rect(m, prev_ot)
            b = self.mover_rect(m)
            self.x += b[0] - a[0]
            self.y += b[1] - a[1]

        self.in_water = self.tile(int(self.x // T), int(self.y // T)) == "W"
        speed = MAX_RUN * (1.45 if "speed" in self.powers else 1.0)
        jump_v = JUMP_V * (1.28 if "super" in self.powers else 1.0)

        # horizontal control with acceleration, momentum and friction
        move = (1 if c.right else 0) - (1 if c.left else 0)
        ice = self.on_ice
        if move:
            acc = (ICE_ACCEL if ice else ACCEL) if self.grounded else AIR_ACCEL
            if self.vx * move < speed:
                self.vx += move * acc * dt
                if self.vx * move > speed:
                    self.vx = move * speed
        elif self.grounded and not self.on_slope:
            f = (ICE_FRICTION if ice else FRICTION) * dt
            self.vx = max(0.0, abs(self.vx) - f) * (1 if self.vx > 0 else -1)
        elif not self.grounded and not self.on_slope:
            self.vx *= 1.0 - (0.2 if ice else 1.6) * dt
        if abs(self.vx) > speed and not self.on_slope:
            self.vx -= math.copysign(min(abs(self.vx) - speed, 600 * dt), self.vx)

        # jumping (with input buffering and coyote time)
        if c.jump_pressed:
            self.buffer = 0.12
        else:
            self.buffer = max(0.0, self.buffer - dt)
        self.coyote = 0.10 if self.grounded else max(0.0, self.coyote - dt)
        if self.buffer > 0 and not self.in_water:
            if self.coyote > 0 or (self.bouncing and self.ground_below(R + 34)):
                self._jump(jump_v)
        if self.in_water:
            self.vy += GRAVITY * 0.28 * dt
            if c.jump:
                self.vy -= GRAVITY * 0.95 * dt
            elif not c.down:
                self.vy -= GRAVITY * 0.40 * dt
            self.vy *= 1.0 - 2.2 * dt
            self.vx *= 1.0 - 1.2 * dt
            surface = self.tile(int(self.x // T), int((self.y - R) // T)) != "W"
            if surface and c.jump:
                self.vy = -jump_v * 0.86
                self.events.append(("jump", self.x, self.y))
            self.jumping = self.bouncing = False
        else:
            self.vy += GRAVITY * dt
            if self.jumping and not c.jump and self.vy < -230:
                self.vy = -230.0            # released early: shorter jump
                self.jumping = False
        self.vy = max(-1200.0, min(MAX_FALL, self.vy))

        # move in small slices so nothing can be tunnelled through
        dist = max(abs(self.vx), abs(self.vy)) * dt
        slices = max(1, int(dist / 5.0) + 1)
        was_grounded = self.grounded
        self.grounded = False
        self.on_slope = False
        self.on_mover = -1
        landing = 0.0
        flat_ground = False
        for _ in range(slices):
            self.x += self.vx * dt / slices
            self.y += self.vy * dt / slices
            for _it in range(4):
                hit = self._contacts()
                if not hit:
                    break
                depth, nx, ny, kind, ref = hit
                self.x += nx * depth
                self.y += ny * depth
                vn = self.vx * nx + self.vy * ny
                if ny < -0.6:
                    self.grounded = True
                    impact = -vn
                    landing = max(landing, impact)
                    if kind == "/" or kind == "\\":
                        self.on_slope = True
                    else:
                        flat_ground = True
                    if kind == "M":
                        self.on_mover = ref
                    elif kind == "C":
                        self.crumbles.setdefault(ref, 0.0001)
                    self.on_ice = kind == "I"
                if vn < 0:
                    self.vx -= vn * nx
                    self.vy -= vn * ny
                if ny > 0.6:
                    self.jumping = False
        # a step off a crest keeps the ball on the slope
        if landing > 420:
            self.events.append(("land", self.x, self.y + R, landing))
        if self.grounded:
            self.jumping = False
            if c.jump and self.buffer <= 0 and not self.in_water and was_grounded is False \
                    and flat_ground:
                self._jump(jump_v)          # holding jump keeps bouncing high
            elif self.buffer > 0 and not self.in_water:
                self._jump(jump_v)
            elif (flat_ground and not self.on_slope and self.bounce_v > 0 and not c.down
                  and not self.in_water and (not was_grounded or landing > 5)):
                if landing > 60 or abs(self.vy) < 1:
                    self.vy = -self.bounce_v
                    self.bouncing = True
                    self.events.append(("bounce", self.x, self.y + R, landing))
            else:
                self.bouncing = False

        self._objects(c, dt)

    def _jump(self, jump_v):
        self.vy = -jump_v
        self.jumping = True
        self.bouncing = False
        self.grounded = False
        self.coyote = self.buffer = 0.0
        self.on_mover = -1
        self.events.append(("jump", self.x, self.y))

    # ---- objects, pickups, hazards -----------------------------------
    def _objects(self, c, dt):
        lv = self.level
        x, y = self.x, self.y
        for key in list(self.crumbles):
            self.crumbles[key] += dt
            if self.crumbles[key] > 3.5:
                left, top = key[0] * T, key[1] * T
                if not (left - R < x < left + T + R and top - R < y < top + T + R):
                    del self.crumbles[key]

        # falling blocks
        for i, f in enumerate(lv.fallers):
            state, timer, fy, fv = self.faller_state(i)
            cx = f["x"] + T / 2
            if state == "idle":
                if -70 < cx - x < 70 and y > fy:
                    state, timer = "shake", 0.28
                    self.events.append(("warn", cx, fy))
            elif state == "shake":
                timer -= dt
                if timer <= 0:
                    state = "fall"
            elif state == "fall":
                fv += GRAVITY * dt * (0.4 if "slow" in self.powers else 1.0)
                fy += fv * dt
                if fy >= f["floor"] - T:
                    fy, state, timer = f["floor"] - T, "rest", 0.5
                    self.events.append(("crash", cx, f["floor"]))
            elif state == "rest":
                timer -= dt
                if timer <= 0:
                    state, timer = "gone", 1.8
            else:
                timer -= dt
                if timer <= 0:
                    state, fy, fv = "idle", f["y"], 0.0
            self.fall[i] = (state, timer, fy, fv)
            if state in ("fall", "rest", "idle", "shake"):
                nx = min(max(x, f["x"] + 3), f["x"] + T - 3)
                ny = min(max(y, fy + 2), fy + T - 2)
                if (x - nx) ** 2 + (y - ny) ** 2 < (R - 2) ** 2:
                    self._hurt()

        # magnet and rings
        magnet = "magnet" in self.powers
        for i in range(len(lv.rings)):
            if i in self.got_rings:
                continue
            rx, ry = self.ring_position(i)
            d = math.hypot(rx - x, ry - y)
            if magnet and 1 < d < 4.2 * T:
                step = min(d, 340 * dt)
                rx += (x - rx) / d * step
                ry += (y - ry) / d * step
                self.ring_pos[i] = (rx, ry)
                d = math.hypot(rx - x, ry - y)
            if d < R + 12:
                self.got_rings.add(i)
                self.events.append(("ring", rx, ry))
                if self.rings_left == 0:
                    self.events.append(("open", lv.exit[0], lv.exit[1]))

        for i, (kx, ky) in enumerate(lv.keys):
            if i not in self.got_keys and math.hypot(kx - x, ky - y) < R + 14:
                self.got_keys.add(i)
                self.events.append(("key", kx, ky))
        for i, (px, py, kind) in enumerate(lv.powers):
            if i not in self.got_powers and math.hypot(px - x, py - y) < R + 14:
                self.got_powers.add(i)
                if kind == "life":
                    self.lives += 1
                else:
                    self.powers[kind] = POWER_TIME[kind]
                self.events.append(("power", px, py, kind))
        for i, (cx, cy) in enumerate(lv.checkpoints):
            if i not in self.got_checks and abs(cx - x) < 30 and cy - 110 < y < cy + 5:
                self.got_checks.add(i)
                self.spawn = (cx, cy - R - 1)
                self.events.append(("check", cx, cy))

        # portals
        inside = False
        for a, b in lv.portals:
            for src, dst in ((a, b), (b, a)):
                if math.hypot(src[0] - x, src[1] + 12 - y) < 30:
                    inside = True
                    if not self.portal_lock:
                        self.events.append(("teleport", x, y))
                        self.x, self.y = dst[0], dst[1] + T - R - 1
                        self.portal_lock = True
                        self.events.append(("teleport", self.x, self.y))
                        return
        if not inside:
            self.portal_lock = False

        # spikes and lava
        for ty in range(int((y - R) // T), int((y + R) // T) + 1):
            for tx in range(int((x - R) // T), int((x + R) // T) + 1):
                ch = self.tile(tx, ty)
                if ch == "^" or ch == "v":
                    top = ty * T + (18 if ch == "^" else 0)
                    nx = min(max(x, tx * T + 6), tx * T + T - 6)
                    ny = min(max(y, top), top + 22)
                    if (x - nx) ** 2 + (y - ny) ** 2 < (R - 3) ** 2:
                        self._hurt()
                elif ch == "L" and y + R * 0.5 > ty * T + 8:
                    self._die()
                    return
        if y - R > ROWS * T:
            self._die()
            return

        for s in lv.saws:
            sx, sy = self.saw_pos(s)
            if math.hypot(sx - x, sy - y) < R + s["rad"] - 5:
                self._hurt()
        for bl in lv.blades:
            tx_, ty_ = self.blade_tip(bl)
            if seg_dist(x, y, bl["cx"], bl["cy"], tx_, ty_)[0] < R + 3:
                self._hurt()
        for i, e in enumerate(lv.enemies):
            if i in self.dead_enemies:
                continue
            ex, ey = self.enemy_pos(e)
            if math.hypot(ex - x, ey - y) < R + 13:
                stomp = self.vy > 60 and y < ey - 6
                if stomp or "shield" in self.powers:
                    self.dead_enemies.add(i)
                    if stomp:
                        self.vy = -430.0
                        self.bouncing = False
                    self.events.append(("stomp", ex, ey))
                else:
                    self._hurt()

        if (self.rings_left == 0 and self.dead_timer <= 0
                and math.hypot(lv.exit[0] - x, lv.exit[1] + 8 - y) < 30):
            self.won = True
            self.events.append(("win", x, y))

    def _hurt(self):
        if "shield" in self.powers or self.invuln > 0:
            return
        self._die()

    def _die(self):
        if self.dead_timer > 0 or self.game_over:
            return
        self.lives -= 1
        self.deaths += 1
        self.events.append(("die", self.x, self.y))
        self.dead_timer = 1.0

    def _respawn(self):
        self.dead_timer = 0.0
        if self.lives <= 0:
            self.game_over = True
            self.events.append(("gameover", self.x, self.y))
            return
        self.x, self.y = self.spawn
        self.vx = self.vy = 0.0
        self.grounded = self.jumping = self.bouncing = False
        self.on_slope = self.on_ice = self.portal_lock = False
        self.on_mover = -1
        self.coyote = self.buffer = 0.0
        self.powers.clear()
        self.crumbles.clear()
        self.fall.clear()
        self.invuln = 1.2

    def stars(self):
        return 1 + (self.deaths == 0) + (self.time <= self.level.par)


# =====================================================================
# 4. SAVE DATA
# =====================================================================
def save_path():
    override = os.environ.get("BOUNCE_SAVE")
    if override:
        return override
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "BounceRandal", "save.json")


class Save:
    def __init__(self, path=None):
        self.path = path or save_path()
        self.reset(write=False)
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            self.unlocked = max(1, min(NUM_LEVELS, int(d.get("unlocked", 1))))
            self.stars = {str(k): max(0, min(3, int(v)))
                          for k, v in dict(d.get("stars", {})).items()}
            self.best = {str(k): float(v) for k, v in dict(d.get("best", {})).items()}
            self.sound = bool(d.get("sound", True))
            self.music = bool(d.get("music", True))
            self.bounce = int(d.get("bounce", 2)) % len(BOUNCE_LEVELS)
            self.touch = bool(d.get("touch", False))
        except Exception:
            self.reset(write=False)       # missing or damaged file: start fresh

    def reset(self, write=True):
        self.unlocked, self.stars, self.best = 1, {}, {}
        if not hasattr(self, "sound"):
            self.sound, self.music, self.bounce, self.touch = True, True, 2, False
        if write:
            self.write()
        else:
            self.sound, self.music, self.bounce, self.touch = True, True, 2, False

    def write(self):
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(dict(unlocked=self.unlocked, stars=self.stars, best=self.best,
                               sound=self.sound, music=self.music, bounce=self.bounce,
                               touch=self.touch), f)
            os.replace(tmp, self.path)
        except OSError:
            pass                          # read-only disk: keep playing

    def complete(self, n, stars, seconds):
        key = str(n)
        new_best = key not in self.best or seconds < self.best[key]
        if new_best:
            self.best[key] = round(seconds, 2)
        self.stars[key] = max(stars, self.stars.get(key, 0))
        self.unlocked = max(self.unlocked, min(NUM_LEVELS, n + 2))
        self.write()
        return new_best


# =====================================================================
# 5. SOUND  (everything is synthesised, no asset files)
# =====================================================================
RATE = 22050


def synth(freq, dur, vol=0.4, shape="sine", end=None, decay=3.0):
    n = int(RATE * dur)
    out = array("h", bytes(2 * n))
    end = freq if end is None else end
    ph = 0.0
    rnd = random.Random(int(freq * 7 + n))
    for i in range(n):
        k = i / n
        ph += (freq + (end - freq) * k) / RATE
        u = ph % 1.0
        if shape == "sine":
            s = math.sin(2 * math.pi * u)
        elif shape == "square":
            s = 0.6 if u < 0.5 else -0.6
        elif shape == "tri":
            s = 4 * abs(u - 0.5) - 1
        else:
            s = rnd.uniform(-1, 1)
        env = min(1.0, i / 90.0) * (1 - k) ** (decay * 0.5)
        out[i] = int(s * env * vol * 32000)
    return out


def note(semi, base=220.0):
    return base * 2 ** (semi / 12.0)


def make_music(world):
    """A short looping tune; world -1 is the menu theme."""
    specs = {
        -1: (112, 0, [0, 4, 5, 3], [0, 2, 4, 7, 9], "tri"),
        0: (128, 3, [0, 3, 4, 3], [0, 2, 4, 7, 9], "tri"),
        1: (84, -4, [0, 5, 3, 4], [0, 2, 3, 7, 8], "sine"),
        2: (138, -2, [0, 1, 0, 4], [0, 1, 4, 5, 7], "square"),
        3: (100, 5, [0, 4, 3, 4], [0, 4, 7, 11, 14], "sine"),
        4: (132, -5, [0, 0, 3, 4], [0, 3, 5, 6, 7], "square"),
        5: (116, 7, [0, 4, 5, 4], [0, 2, 4, 6, 9], "tri"),
    }
    bpm, root, chords, scale, lead = specs[world]
    beat = 60.0 / bpm
    total = int(RATE * beat * 16)
    mix = [0] * total
    rnd = random.Random(world + 42)
    degrees = [0, 2, 4, 5, 7, 9, 11]

    def add(samples, at):
        start = int(at * RATE)
        for i, s in enumerate(samples[:max(0, total - start)]):
            mix[start + i] += s

    for bar in range(4):
        chord = root + degrees[chords[bar]]
        for b in range(4):
            t = (bar * 4 + b) * beat
            add(synth(note(chord - 12 if b % 2 == 0 else chord - 5, 220), beat * 0.9,
                      0.16, "tri", decay=2), t)
            add(synth(100, 0.05, 0.07 if b % 2 else 0.11, "noise", decay=6), t)
            for half in range(2):
                if rnd.random() < 0.72:
                    s = root + rnd.choice(scale) + (12 if rnd.random() < 0.3 else 0)
                    add(synth(note(s, 440), beat * 0.48, 0.07 if lead == "square" else 0.13,
                              lead, decay=2.5), t + half * beat / 2)
    return array("h", [max(-32000, min(32000, v)) for v in mix])


class Audio:
    def __init__(self, save):
        self.save = save
        self.ok = False
        self.sfx, self.tracks = {}, {}
        self.current = None
        self.channel = None
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(RATE, -16, 1, 512)
            freq, size, chans = pygame.mixer.get_init()
            self.chans = chans
            self.ok = True
        except pygame.error:
            return
        pygame.mixer.set_num_channels(16)
        pygame.mixer.set_reserved(1)
        self.channel = pygame.mixer.Channel(0)
        cat = lambda *parts: sum(parts[1:], parts[0])
        self.sfx = {
            "bounce": self._snd(synth(190, 0.08, 0.16, "sine", 120)),
            "jump": self._snd(synth(260, 0.16, 0.28, "tri", 640)),
            "ring": self._snd(cat(synth(1318, 0.06, 0.25), synth(1976, 0.16, 0.25))),
            "land": self._snd(synth(120, 0.12, 0.35, "noise", decay=6)),
            "die": self._snd(cat(synth(520, 0.16, 0.3, "square", 300),
                                 synth(300, 0.34, 0.3, "square", 70))),
            "win": self._snd(cat(synth(523, 0.11, 0.3, "tri"), synth(659, 0.11, 0.3, "tri"),
                                 synth(784, 0.11, 0.3, "tri"),
                                 synth(1046, 0.4, 0.35, "tri"))),
            "power": self._snd(synth(400, 0.35, 0.3, "square", 1300, 1.5)),
            "check": self._snd(cat(synth(660, 0.09, 0.3), synth(990, 0.18, 0.3))),
            "key": self._snd(cat(synth(880, 0.07, 0.3, "tri"), synth(1174, 0.2, 0.3, "tri"))),
            "teleport": self._snd(synth(900, 0.3, 0.25, "sine", 200, 1.0)),
            "stomp": self._snd(synth(300, 0.14, 0.35, "square", 90)),
            "crash": self._snd(synth(80, 0.25, 0.45, "noise", decay=4)),
            "warn": self._snd(synth(150, 0.12, 0.2, "square", 130)),
            "open": self._snd(cat(synth(784, 0.1, 0.3), synth(1046, 0.1, 0.3),
                                  synth(1568, 0.25, 0.3))),
            "click": self._snd(synth(700, 0.05, 0.2, "tri")),
        }

    def _snd(self, mono):
        if self.chans > 1:
            data = array("h", bytes(2 * len(mono) * self.chans))
            for ch in range(self.chans):
                data[ch::self.chans] = mono
        else:
            data = mono
        return pygame.mixer.Sound(buffer=data.tobytes())

    def play(self, name):
        if self.ok and self.save.sound and name in self.sfx:
            self.sfx[name].play()

    def music(self, world):
        if not self.ok:
            return
        if not (self.save.sound and self.save.music):
            self.channel.stop()
            self.current = None
            return
        if world == self.current:
            return
        if world not in self.tracks:
            self.tracks[world] = self._snd(make_music(world))
        self.channel.play(self.tracks[world], loops=-1)
        self.channel.set_volume(0.6)
        self.current = world


# =====================================================================
# 6. GRAPHICS
# =====================================================================
THEMES = [
    dict(sky=((110, 190, 255), (215, 242, 255)), far=(130, 190, 170), mid=(80, 165, 100),
         ground=(150, 95, 55), top=(75, 190, 70), brick=(200, 135, 70), style="hills"),
    dict(sky=((14, 12, 30), (40, 30, 55)), far=(45, 36, 66), mid=(62, 47, 75),
         ground=(92, 75, 95), top=(145, 118, 140), brick=(110, 90, 115), style="cave"),
    dict(sky=((55, 8, 8), (200, 70, 20)), far=(90, 25, 20), mid=(55, 18, 18),
         ground=(72, 45, 45), top=(215, 90, 35), brick=(120, 60, 45), style="peaks"),
    dict(sky=((90, 150, 220), (225, 245, 255)), far=(165, 205, 240), mid=(205, 232, 252),
         ground=(110, 165, 215), top=(240, 252, 255), brick=(150, 205, 240), style="peaks"),
    dict(sky=((35, 42, 52), (105, 115, 125)), far=(62, 70, 80), mid=(45, 52, 62),
         ground=(100, 105, 112), top=(235, 185, 40), brick=(130, 135, 145), style="city"),
    dict(sky=((60, 120, 235), (255, 215, 190)), far=(240, 235, 250), mid=(255, 255, 255),
         ground=(185, 160, 215), top=(255, 225, 150), brick=(225, 200, 240), style="clouds"),
]


def lerp(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def radial(radius, color):
    s = pygame.Surface((radius * 2, radius * 2))
    for r in range(radius, 0, -3):
        k = min(1.0, (1 - r / radius) * 1.7)
        pygame.draw.circle(s, shade(color, k), (radius, radius), r)
    return s


class Art:
    def __init__(self):
        self.fonts = {}
        self.ball = self._make_ball(128)
        self.ball_small = pygame.transform.smoothscale(self.ball, (R * 2 + 2, R * 2 + 2))
        self.cache = {}
        self.lights = {}
        self.pit_shade = pygame.Surface((T, ROWS * T), pygame.SRCALPHA)
        for y in range(ROWS * T):
            pygame.draw.line(self.pit_shade, (10, 8, 20, min(215, 70 + y)), (0, y), (T, y))

    def font(self, size):
        if size not in self.fonts:
            self.fonts[size] = pygame.font.Font(None, size)
        return self.fonts[size]

    def text(self, surf, msg, size, pos, color=(255, 255, 255), center=True, shadow=True):
        f = self.font(size)
        img = f.render(msg, True, color)
        rect = img.get_rect(center=pos) if center else img.get_rect(topleft=pos)
        if shadow:
            surf.blit(f.render(msg, True, (20, 20, 30)), rect.move(2, 2))
        surf.blit(img, rect)
        return rect

    def _make_ball(self, size):
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        c = size // 2
        for r in range(c, 0, -1):
            k = 1 - r / c
            col = lerp((135, 8, 20), (255, 60, 55), min(1, k * 1.6))
            pygame.draw.circle(s, col, (int(c - k * size * 0.13), int(c - k * size * 0.13)), r)
        gloss = pygame.Surface((size, size), pygame.SRCALPHA)
        for i in range(12):
            a = 22 + i * 17
            w, h = size * (0.40 - i * 0.022), size * (0.26 - i * 0.015)
            pygame.draw.ellipse(gloss, (255, 255, 255, a),
                                (size * 0.33 - w / 2, size * 0.27 - h / 2, w, h))
        s.blit(gloss, (0, 0))
        pygame.draw.arc(s, (255, 150, 140, 150), (size * 0.1, size * 0.1, size * 0.8, size * 0.8),
                        math.radians(285), math.radians(345), max(2, size // 26))
        return s

    def light(self, radius, color):
        key = (radius, color)
        if key not in self.lights:
            self.lights[key] = radial(radius, color)
        return self.lights[key]

    # ---- world art, rendered once per theme --------------------------
    def theme(self, w):
        if w in self.cache:
            return self.cache[w]
        th = THEMES[w]
        rnd = random.Random(w * 99 + 1)
        sky = pygame.Surface((W, H))
        for y in range(H):
            pygame.draw.line(sky, lerp(th["sky"][0], th["sky"][1], y / H), (0, y), (W, y))
        if th["style"] in ("hills", "clouds"):
            sky.blit(self.light(110, (90, 80, 45)), (660, 10), special_flags=pygame.BLEND_RGB_ADD)
            pygame.draw.circle(sky, (255, 250, 215), (770, 120), 38)
        if th["style"] == "cave":
            for _ in range(90):
                sky.set_at((rnd.randrange(W), rnd.randrange(H)), (150, 130, 200))
        layers = [self._layer(th["style"], th["far"], rnd, 360, 0.8),
                  self._layer(th["style"], th["mid"], rnd, 450, 1.0)]
        tiles = {}
        for ch in "#BIC":
            tiles[ch] = [self._tile(th, ch, False, rnd), self._tile(th, ch, True, rnd)]
        self.cache[w] = (sky, layers, tiles)
        return self.cache[w]

    def _layer(self, style, color, rnd, base, scale):
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        if style in ("hills", "peaks", "cave"):
            count = 6
            for i in range(count):
                cx = i * W // count + rnd.randrange(-40, 60)
                h = rnd.randrange(110, 230) * scale
                wd = rnd.randrange(150, 250)
                for off in (-W, 0, W):
                    x = cx + off
                    if style == "hills":
                        pygame.draw.ellipse(s, color, (x - wd, base + 70 - h, wd * 2, h * 2))
                    else:
                        pygame.draw.polygon(s, color, [(x - wd, H), (x - 20, base + 90 - h),
                                                       (x + 15, base + 110 - h), (x + wd, H)])
                        if style == "cave":
                            pygame.draw.polygon(s, color, [(x, 0), (x + 90, 0),
                                                           (x + 45, h * 0.8)])
            pygame.draw.rect(s, color, (0, base + 70, W, H))
        elif style == "city":
            x = 0
            while x < W:
                wd = rnd.randrange(50, 120)
                h = int(rnd.randrange(120, 300) * scale)
                pygame.draw.rect(s, color, (x, base + 120 - h, wd, H))
                pygame.draw.rect(s, shade(color, 0.8), (x + wd // 3, base + 90 - h, 12, 30))
                for yy in range(base + 140 - h, base + 80, 26):
                    for xx in range(x + 8, x + wd - 10, 18):
                        if rnd.random() < 0.18:
                            pygame.draw.rect(s, (245, 200, 90), (xx, yy, 7, 9))
                x += wd + 6
        else:
            for i in range(9):
                cx = i * W // 9 + rnd.randrange(-30, 30)
                cy = rnd.randrange(int(base - 190), int(base + 60))
                for off in (-W, 0, W):
                    for k in range(5):
                        pygame.draw.circle(s, color + (int(130 * scale),),
                                           (cx + off + k * 28 - 56, cy - (k % 2) * 14),
                                           int((24 + (2 - abs(k - 2)) * 9) * scale))
        return s

    def _tile(self, th, ch, is_top, rnd):
        s = pygame.Surface((T, T), pygame.SRCALPHA)
        base = th["ground"]
        if ch == "B":
            base = th["brick"]
        if ch == "I":
            base = (120, 190, 235)
        if ch == "C":
            base = shade(th["brick"], 1.15)
        s.fill(base)
        if ch == "B":
            for y in (0, 20):
                off = 0 if y == 0 else 10
                pygame.draw.line(s, shade(base, 0.65), (0, y + 19), (T, y + 19), 2)
                for x in range(off, T, 20):
                    pygame.draw.line(s, shade(base, 0.65), (x, y), (x, y + 19), 2)
            pygame.draw.line(s, shade(base, 1.35), (0, 1), (T, 1), 3)
        elif ch == "C":
            pygame.draw.rect(s, shade(base, 0.7), (0, 0, T, T), 2)
            pygame.draw.lines(s, shade(base, 0.45), False, [(8, 0), (17, 14), (12, 25), (20, T)], 2)
            pygame.draw.line(s, shade(base, 0.45), (17, 14), (33, 22), 2)
        elif ch == "I":
            for _ in range(4):
                x, y = rnd.randrange(30), rnd.randrange(26)
                pygame.draw.line(s, (215, 245, 255), (x, y + 10), (x + 10, y), 2)
            pygame.draw.rect(s, (95, 165, 215), (0, 0, T, T), 1)
        else:
            for _ in range(9):
                pygame.draw.circle(s, shade(base, rnd.choice((0.8, 1.15))),
                                   (rnd.randrange(4, 36), rnd.randrange(4, 36)), rnd.randrange(2, 5))
        if is_top and ch in "#I":
            pygame.draw.rect(s, th["top"] if ch == "#" else (245, 253, 255), (0, 0, T, 9))
            pygame.draw.line(s, shade(th["top"], 1.3), (0, 1), (T, 1), 2)
            for x in range(3, T, 9):
                pygame.draw.circle(s, th["top"] if ch == "#" else (245, 253, 255), (x, 9), 4)
        return s


class Particle:
    __slots__ = ("x", "y", "vx", "vy", "life", "max", "color", "size", "grav")

    def __init__(self, x, y, vx, vy, life, color, size, grav=600.0):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.life = self.max = life
        self.color, self.size, self.grav = color, size, grav


# =====================================================================
# 7. SCREENS / APPLICATION
# =====================================================================
class Button:
    def __init__(self, rect, label, action, enabled=True):
        self.rect = pygame.Rect(rect)
        self.label, self.action, self.enabled = label, action, enabled


class App:
    TOUCH = {"left": (80, 525), "right": (200, 525), "jump": (875, 525)}

    def __init__(self, save=None, headless=False):
        pygame.mixer.pre_init(RATE, -16, 1, 512)
        pygame.init()
        pygame.display.set_caption(TITLE + "  |  " + CREDIT)
        flags = 0 if headless else (pygame.SCALED | pygame.RESIZABLE)
        try:
            self.screen = pygame.display.set_mode((W, H), flags, vsync=0)
        except pygame.error:
            self.screen = pygame.display.set_mode((W, H))
        self.canvas = pygame.Surface((W, H))
        self.art = Art()
        pygame.display.set_icon(self.art.ball_small)
        self.save = save or Save()
        self.audio = Audio(self.save)
        self.clock = pygame.time.Clock()
        self.running = True
        self.state = "menu"
        self.world = None
        self.level_index = 0
        self.buttons, self.focus = [], 0
        self.particles = []
        self.cam_x = self.cam_y = 0.0
        self.shake = 0.0
        self.squash = 0.0
        self.roll = 0.0
        self.trans = 0.0
        self.anim = 0.0
        self.acc = 0.0
        self.jump_queued = False
        self.fingers = {}
        self.new_best = False
        self.win_delay = 0.0
        self.go("menu")

    # ---- navigation ---------------------------------------------------
    def go(self, state):
        previous = self.state
        self.state = state
        self.focus = 0
        self.buttons = []
        cx = W // 2
        if state == "menu":
            for i, (label, act) in enumerate((
                    ("PLAY", lambda: self.start_level(self.save.unlocked - 1)),
                    ("LEVELS", lambda: self.go("levels")),
                    ("SETTINGS", lambda: self.go("settings")),
                    ("QUIT", self.quit))):
                self.buttons.append(Button((cx - 130, 250 + i * 66, 260, 52), label, act))
            self.audio.music(-1)
        elif state == "levels":
            for n in range(NUM_LEVELS):
                col, row = n // 3, n % 3
                self.buttons.append(Button((35 + col * 150, 150 + row * 112, 140, 100), str(n + 1),
                                           lambda n=n: self.start_level(n),
                                           n < self.save.unlocked))
            self.buttons.append(Button((cx - 90, 510, 180, 48), "BACK", lambda: self.go("menu")))
            self.focus = self.save.unlocked - 1
            self.audio.music(-1)
        elif state == "settings":
            self._settings_buttons()
        elif state == "confirm":
            self.buttons = [Button((cx - 190, 330, 170, 52), "CANCEL", lambda: self.go("settings")),
                            Button((cx + 20, 330, 170, 52), "ERASE", self._erase)]
        elif state == "paused":
            items = (("RESUME", self.resume), ("RESTART", self.restart),
                     ("SOUND: " + ("ON" if self.save.sound else "OFF"), self.toggle_sound),
                     ("LEVELS", lambda: self.go("levels")), ("MAIN MENU", lambda: self.go("menu")))
            for i, (label, act) in enumerate(items):
                self.buttons.append(Button((cx - 130, 180 + i * 62, 260, 50), label, act))
        elif state == "complete":
            n = self.level_index
            items = []
            if n + 1 < NUM_LEVELS:
                items.append(("NEXT LEVEL", lambda: self.start_level(n + 1)))
            items += [("REPLAY", self.restart), ("LEVELS", lambda: self.go("levels"))]
            x = cx - len(items) * 105
            for i, (label, act) in enumerate(items):
                self.buttons.append(Button((x + i * 210 + 10, 430, 190, 54), label, act))
        elif state == "gameover":
            self.buttons = [Button((cx - 200, 370, 190, 54), "TRY AGAIN", self.restart),
                            Button((cx + 10, 370, 190, 54), "MAIN MENU", lambda: self.go("menu"))]
        if previous != state and state in ("levels",):
            self.trans = 0.35

    def _settings_buttons(self):
        cx = W // 2
        s = self.save
        items = (("SOUND: " + ("ON" if s.sound else "OFF"), self.toggle_sound),
                 ("MUSIC: " + ("ON" if s.music else "OFF"), self.toggle_music),
                 ("AUTO BOUNCE: " + BOUNCE_LEVELS[s.bounce][0].upper(), self.cycle_bounce),
                 ("TOUCH BUTTONS: " + ("ON" if s.touch else "OFF"), self.toggle_touch),
                 ("ERASE PROGRESS", lambda: self.go("confirm")),
                 ("BACK", lambda: self.go("menu")))
        focus = self.focus
        self.buttons = [Button((cx - 170, 150 + i * 62, 340, 50), label, act)
                        for i, (label, act) in enumerate(items)]
        self.focus = min(focus, len(items) - 1)

    def _erase(self):
        self.save.reset()
        self.go("settings")

    def toggle_sound(self):
        self.save.sound = not self.save.sound
        self.save.write()
        self._refresh_toggle()

    def toggle_music(self):
        self.save.music = not self.save.music
        self.save.write()
        self._refresh_toggle()

    def toggle_touch(self):
        self.save.touch = not self.save.touch
        self.save.write()
        self._refresh_toggle()

    def cycle_bounce(self):
        self.save.bounce = (self.save.bounce + 1) % len(BOUNCE_LEVELS)
        self.save.write()
        self._refresh_toggle()

    def _refresh_toggle(self):
        focus = self.focus
        if self.state in ("settings", "paused"):
            self.go(self.state)
            self.focus = focus
        playing = self.world is not None and self.state in ("play", "paused", "complete", "gameover")
        self.audio.music(self.world.level.world if playing else -1)

    def start_level(self, n):
        n = max(0, min(NUM_LEVELS - 1, n))
        self.level_index = n
        self.world = World(make_level(n), BOUNCE_LEVELS[self.save.bounce][1])
        self.particles = []
        self.acc = 0.0
        self.jump_queued = False
        self.win_delay = 0.0
        self.shake = self.squash = 0.0
        self.cam_x = 0.0
        self.cam_y = max(0.0, ROWS * T - H)
        self.go("play")
        self.trans = 0.7
        self.audio.music(self.world.level.world)

    def restart(self):
        self.start_level(self.level_index)

    def pause(self):
        if self.state == "play":
            self.go("paused")

    def resume(self):
        self.go("play")
        self.acc = 0.0
        self.jump_queued = False

    def quit(self):
        self.running = False

    # ---- input ---------------------------------------------------------
    def touch_at(self, pos):
        for name, (x, y) in self.TOUCH.items():
            if (pos[0] - x) ** 2 + (pos[1] - y) ** 2 <= 62 ** 2:
                return name
        return None

    def pointer_down(self, pos, ident):
        if self.state == "play":
            if pygame.Rect(W - 56, 10, 46, 40).collidepoint(pos):
                self.pause()
                return
            if self.save.touch:
                t = self.touch_at(pos)
                if t:
                    self.fingers[ident] = t
                    if t == "jump":
                        self.jump_queued = True
            return
        for b in self.buttons:
            if b.enabled and b.rect.collidepoint(pos):
                self.audio.play("click")
                b.action()
                return

    def handle(self, e):
        if e.type == pygame.QUIT:
            self.quit()
        elif e.type == pygame.KEYDOWN:
            self.key(e.key)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and not getattr(e, "touch", False):
            self.pointer_down(e.pos, "mouse")
        elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
            self.fingers.pop("mouse", None)
        elif e.type == pygame.MOUSEMOTION and not getattr(e, "touch", False):
            for i, b in enumerate(self.buttons):
                if b.enabled and b.rect.collidepoint(e.pos):
                    self.focus = i
            if "mouse" in self.fingers:
                t = self.touch_at(e.pos)
                if t:
                    self.fingers["mouse"] = t
        elif e.type == pygame.FINGERDOWN:
            if not self.save.touch:
                self.save.touch = True
            self.pointer_down((e.x * W, e.y * H), e.finger_id)
        elif e.type == pygame.FINGERMOTION and e.finger_id in self.fingers:
            t = self.touch_at((e.x * W, e.y * H))
            if t:
                self.fingers[e.finger_id] = t
        elif e.type == pygame.FINGERUP:
            self.fingers.pop(e.finger_id, None)
        elif e.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWMINIMIZED):
            self.fingers.clear()
            self.pause()

    def key(self, k):
        if k == pygame.K_F11:
            try:
                pygame.display.toggle_fullscreen()
            except pygame.error:
                pass
            return
        if k == pygame.K_m:
            self.toggle_sound()
            return
        if self.state == "play":
            if k in (pygame.K_ESCAPE, pygame.K_p):
                self.pause()
            elif k in (pygame.K_SPACE, pygame.K_UP, pygame.K_w):
                self.jump_queued = True
            elif k == pygame.K_r:
                self.restart()
            return
        if k == pygame.K_ESCAPE:
            if self.state == "paused":
                self.resume()
            elif self.state in ("levels", "settings", "complete", "gameover"):
                self.go("menu")
            elif self.state == "confirm":
                self.go("settings")
            return
        if k == pygame.K_r and self.state in ("paused", "complete", "gameover"):
            self.restart()
            return
        if not self.buttons:
            return
        if k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
            b = self.buttons[self.focus]
            if b.enabled:
                self.audio.play("click")
                b.action()
            return
        step = 0
        if self.state == "levels":
            step = {pygame.K_LEFT: -3, pygame.K_RIGHT: 3, pygame.K_UP: -1, pygame.K_DOWN: 1,
                    pygame.K_a: -3, pygame.K_d: 3, pygame.K_w: -1, pygame.K_s: 1}.get(k, 0)
        else:
            step = {pygame.K_UP: -1, pygame.K_w: -1, pygame.K_LEFT: -1, pygame.K_a: -1,
                    pygame.K_DOWN: 1, pygame.K_s: 1, pygame.K_RIGHT: 1, pygame.K_d: 1}.get(k, 0)
        if step:
            n = len(self.buttons)
            i = (self.focus + step) % n
            for _ in range(n):
                if self.buttons[i].enabled:
                    break
                i = (i + (1 if step > 0 else -1)) % n
            self.focus = i

    def controls(self):
        k = pygame.key.get_pressed()
        held = set(self.fingers.values())
        return Controls(
            left=k[pygame.K_LEFT] or k[pygame.K_a] or "left" in held,
            right=k[pygame.K_RIGHT] or k[pygame.K_d] or "right" in held,
            jump=k[pygame.K_SPACE] or k[pygame.K_UP] or k[pygame.K_w] or "jump" in held,
            down=k[pygame.K_DOWN] or k[pygame.K_s])

    # ---- update ----------------------------------------------------------
    def update(self, dt, ctl=None):
        self.anim += dt
        self.trans = max(0.0, self.trans - dt)
        if self.state == "play":
            w = self.world
            ctl = ctl or self.controls()
            self.acc = min(0.1, self.acc + dt)
            while self.acc >= DT - 1e-9:
                self.acc -= DT
                ctl.jump_pressed = self.jump_queued
                if self.jump_queued:
                    ctl.jump = True
                self.jump_queued = False
                w.step(ctl)
                self.consume_events()
                if w.won or w.game_over:
                    break
            if w.won:
                self.win_delay += dt
                if self.win_delay > 0.7:
                    self.new_best = self.save.complete(self.level_index, w.stars(), w.time)
                    self.go("complete")
            elif w.game_over:
                self.go("gameover")
            self.update_camera(dt)
            self.roll += w.vx * dt / R
            self.squash *= max(0.0, 1 - 9 * dt)
        if self.state != "paused":
            self.shake = max(0.0, self.shake - 30 * dt)
            for p in self.particles:
                p.life -= dt
                p.vy += p.grav * dt
                p.x += p.vx * dt
                p.y += p.vy * dt
            self.particles = [p for p in self.particles if p.life > 0]

    def update_camera(self, dt):
        w = self.world
        tx = w.x - W * 0.42 + max(-90, min(90, w.vx * 0.3))
        tx = max(0.0, min(w.level.width * T - W, tx))
        ty = max(0.0, min(ROWS * T - H, w.y - H * 0.55))
        k = min(1.0, 7 * dt)
        if abs(tx - self.cam_x) > W:
            k = 1.0
        self.cam_x += (tx - self.cam_x) * k
        self.cam_y += (ty - self.cam_y) * k

    def burst(self, x, y, color, n=14, speed=220, grav=600.0):
        for _ in range(n):
            a = random.uniform(0, 2 * math.pi)
            v = random.uniform(speed * 0.3, speed)
            self.particles.append(Particle(x, y, math.cos(a) * v, math.sin(a) * v,
                                           random.uniform(0.3, 0.8), color,
                                           random.randrange(2, 6), grav))
        del self.particles[:-400]

    def consume_events(self):
        w = self.world
        for ev in w.events:
            kind, x, y = ev[0], ev[1], ev[2]
            if kind == "open":
                self.audio.play("open")
                continue
            self.audio.play(kind)
            if kind == "ring":
                self.burst(x, y, (255, 215, 60), 18)
                self.burst(x, y, (255, 255, 220), 6, 120, 0)
            elif kind == "bounce":
                self.squash = max(self.squash, 0.16)
            elif kind == "jump":
                self.squash = -0.22
                self.burst(x, y + R, (220, 220, 220), 5, 90)
            elif kind == "land":
                self.squash = min(0.35, ev[3] / 2200)
                self.burst(x, y, (200, 190, 170), 8, 130)
                if ev[3] > 650:
                    self.shake = max(self.shake, 6)
            elif kind == "die":
                self.burst(x, y, (240, 40, 50), 40, 380)
                self.shake = 14
            elif kind == "crash":
                self.burst(x, y, (150, 130, 120), 20)
                if abs(x - w.x) < W:
                    self.shake = max(self.shake, 8)
            elif kind == "power":
                self.burst(x, y, POWER_COLOR[ev[3]], 30, 260, 0)
            elif kind in ("check", "key", "teleport", "stomp", "win"):
                color = {"check": (100, 255, 140), "key": (255, 220, 80),
                         "teleport": (170, 120, 255), "stomp": (190, 90, 210),
                         "win": (120, 230, 255)}[kind]
                self.burst(x, y, color, 30, 260, 100)
        w.events.clear()

    # ---- drawing -----------------------------------------------------
    def draw(self):
        s = self.canvas
        if self.state in ("play", "paused", "complete", "gameover"):
            self.draw_game(s)
            if self.state == "play":
                self.draw_hud(s)
                if self.save.touch:
                    self.draw_touch(s)
            else:
                self.draw_overlay(s)
        else:
            self.draw_menu_bg(s)
            getattr(self, "draw_" + self.state)(s)
        if self.state != "play":
            self.draw_buttons(s)
        if self.trans > 0:
            self.draw_iris(s, 1 - self.trans / 0.7)
        self.screen.blit(s, (0, 0))
        pygame.display.flip()

    def draw_iris(self, s, k):
        cx, cy = W // 2, H // 2
        if self.world and self.state == "play":
            cx, cy = int(self.world.x - self.cam_x), int(self.world.y - self.cam_y)
        radius = max(0, int(k * 1150))
        mask = pygame.Surface((W, H))
        mask.fill((0, 0, 0))
        pygame.draw.circle(mask, (255, 0, 255), (cx, cy), radius)
        mask.set_colorkey((255, 0, 255))
        s.blit(mask, (0, 0))

    def draw_parallax(self, s, world, cam):
        sky, layers, _ = self.art.theme(world)
        s.blit(sky, (0, 0))
        for layer, factor in zip(layers, (0.15, 0.4)):
            off = -int(cam * factor) % W
            s.blit(layer, (off - W, 0))
            s.blit(layer, (off, 0))

    def draw_menu_bg(self, s):
        self.draw_parallax(s, 0, self.anim * 60)
        pygame.draw.rect(s, (75, 190, 70), (0, H - 34, W, 34))
        pygame.draw.rect(s, (150, 95, 55), (0, H - 24, W, 24))
        self.art.text(s, CREDIT, 30, (W // 2, H - 12), (255, 245, 200))

    def draw_menu(self, s):
        self.art.text(s, "BOUNCE", 150, (W // 2, 95), (255, 70, 60))
        self.art.text(s, "CLASSIC BALL ADVENTURE", 44, (W // 2, 165))
        self.art.text(s, CREDIT, 36, (W // 2, 208), (255, 235, 130))
        u = abs(math.sin(self.anim * 3.2))
        y = H - 80 - u * 190
        sq = max(0.0, 0.25 - u)
        for x in (180, W - 180):
            img = pygame.transform.smoothscale(self.art.ball, (int(90 * (1 + sq)), int(90 * (1 - sq))))
            s.blit(img, img.get_rect(midbottom=(x, int(y) + 45)))

    def draw_levels(self, s):
        self.art.text(s, "SELECT LEVEL", 66, (W // 2, 55))
        for i, name in enumerate(WORLDS):
            words = name.split(" ")
            self.art.text(s, words[0], 24, (105 + i * 150, 112))
            self.art.text(s, " ".join(words[1:]), 24, (105 + i * 150, 132))
        self.art.text(s, "%d / %d stars" % (sum(self.save.stars.values()), NUM_LEVELS * 3),
                      28, (W - 90, 40), (255, 230, 100))

    def draw_settings(self, s):
        self.art.text(s, "SETTINGS", 70, (W // 2, 85))
        self.art.text(s, "Arrows/A,D move   Space jump   S roll   Esc pause   R restart   F11 full screen",
                      24, (W // 2, H - 48))

    def draw_confirm(self, s):
        self.art.text(s, "Erase all stars, times and unlocked levels?", 40, (W // 2, 250))

    def star(self, s, x, y, r, filled):
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            rr = r if i % 2 == 0 else r * 0.45
            pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
        pygame.draw.polygon(s, (255, 210, 40) if filled else (90, 90, 110), pts)
        pygame.draw.polygon(s, (120, 80, 0) if filled else (50, 50, 60), pts, 2)

    def draw_buttons(self, s):
        for i, b in enumerate(self.buttons):
            focused = i == self.focus and b.enabled
            r = b.rect.inflate(8, 6) if focused else b.rect
            col = (235, 70, 60) if focused else (45, 65, 115)
            if not b.enabled:
                col = (80, 80, 92)
            pygame.draw.rect(s, (20, 20, 40), r.move(0, 5), border_radius=14)
            pygame.draw.rect(s, col, r, border_radius=14)
            pygame.draw.rect(s, shade(col, 1.45), (r.x + 8, r.y + 4, r.w - 16, r.h // 4),
                             border_radius=8)
            pygame.draw.rect(s, (255, 255, 255), r, 2, border_radius=14)
            if self.state == "levels" and i < NUM_LEVELS:
                self.art.text(s, b.label, 48, (r.centerx, r.y + 30))
                if b.enabled:
                    for k in range(3):
                        self.star(s, r.centerx - 30 + k * 30, r.y + 62, 12,
                                  k < self.save.stars.get(str(i), 0))
                    best = self.save.best.get(str(i))
                    self.art.text(s, "Best %.1fs" % best if best is not None else "Not finished",
                                  21, (r.centerx, r.y + 87))
                else:
                    pygame.draw.arc(s, (210, 210, 220), (r.centerx - 11, r.y + 49, 22, 26),
                                    0, math.pi, 4)
                    pygame.draw.rect(s, (210, 210, 220), (r.centerx - 15, r.y + 61, 30, 23),
                                     border_radius=4)
            else:
                self.art.text(s, b.label, 34, r.center)

    def draw_overlay(self, s):
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((10, 10, 30, 170))
        s.blit(veil, (0, 0))
        w = self.world
        if self.state == "paused":
            self.art.text(s, "PAUSED", 90, (W // 2, 110))
        elif self.state == "gameover":
            self.art.text(s, "GAME OVER", 110, (W // 2, 200), (255, 80, 70))
            self.art.text(s, "Rings collected: %d / %d" % (len(w.got_rings), len(w.level.rings)),
                          40, (W // 2, 285))
        else:
            title = "ALL LEVELS COMPLETE!" if self.level_index == NUM_LEVELS - 1 else "LEVEL COMPLETE!"
            self.art.text(s, title, 80, (W // 2, 90), (255, 225, 90))
            for k in range(3):
                self.star(s, W // 2 - 90 + k * 90, 180 - (20 if k == 1 else 0), 40, k < w.stars())
            self.art.text(s, "Time %.1fs   (target %ds)" % (w.time, w.level.par), 38, (W // 2, 260))
            if self.new_best:
                self.art.text(s, "NEW BEST TIME!", 34, (W // 2, 298), (120, 255, 160))
            self.art.text(s, "Stars: finish  +  no lives lost  +  beat the target time", 26,
                          (W // 2, 345), (210, 210, 230))
            if self.level_index == NUM_LEVELS - 1:
                self.art.text(s, "You are a Bounce champion!", 34, (W // 2, 385))
        self.art.text(s, CREDIT, 30, (W // 2, H - 28), (255, 235, 130))

    def draw_hud(self, s):
        w = self.world
        panel = pygame.Surface((W, 52), pygame.SRCALPHA)
        panel.fill((0, 0, 0, 110))
        s.blit(panel, (0, 0))
        for i in range(min(w.lives, 7)):
            small = pygame.transform.smoothscale(self.art.ball, (22, 22))
            s.blit(small, (12 + i * 26, 15))
        if w.lives > 7:
            self.art.text(s, "+%d" % (w.lives - 7), 28, (212, 27))
        pygame.draw.ellipse(s, (255, 200, 40), (245, 11, 22, 30), 6)
        self.art.text(s, "%d / %d" % (len(w.got_rings), len(w.level.rings)), 36, (318, 27))
        if w.level.keys:
            self.draw_key(s, 385, 26, bool(w.got_keys))
        self.art.text(s, "%d. %s" % (self.level_index + 1, w.level.name), 32, (W // 2 + 40, 18))
        self.art.text(s, WORLDS[w.level.world], 22, (W // 2 + 40, 40), (200, 220, 255))
        self.art.text(s, "%02d:%04.1f" % (int(w.time) // 60, w.time % 60), 36, (W - 120, 27))
        pygame.draw.rect(s, (255, 255, 255), (W - 46, 16, 8, 24))
        pygame.draw.rect(s, (255, 255, 255), (W - 30, 16, 8, 24))
        y = 66
        for kind, left in w.powers.items():
            pygame.draw.rect(s, (30, 30, 50), (12, y, 190, 22), border_radius=8)
            pygame.draw.rect(s, POWER_COLOR[kind],
                             (12, y, int(190 * min(1, left / POWER_TIME[kind])), 22), border_radius=8)
            self.art.text(s, POWER_NAME[kind], 24, (107, y + 11))
            y += 28
        self.art.text(s, CREDIT, 22, (W // 2, H - 10), (255, 255, 255))

    def draw_touch(self, s):
        held = set(self.fingers.values())
        for name, (x, y) in self.TOUCH.items():
            disc = pygame.Surface((124, 124), pygame.SRCALPHA)
            pygame.draw.circle(disc, (255, 255, 255, 120 if name in held else 65), (62, 62), 55)
            pygame.draw.circle(disc, (255, 255, 255, 180), (62, 62), 55, 3)
            pts = {"left": [(40, 62), (76, 40), (76, 84)], "right": [(84, 62), (48, 40), (48, 84)],
                   "jump": [(62, 36), (38, 78), (86, 78)]}[name]
            pygame.draw.polygon(disc, (255, 255, 255, 220), pts)
            s.blit(disc, (x - 62, y - 62))

    def draw_key(self, s, x, y, have=True):
        col = (255, 215, 60) if have else (110, 110, 120)
        pygame.draw.circle(s, col, (x - 8, y), 9, 5)
        pygame.draw.line(s, col, (x, y), (x + 17, y), 5)
        pygame.draw.line(s, col, (x + 15, y), (x + 15, y + 8), 4)
        pygame.draw.line(s, col, (x + 8, y), (x + 8, y + 6), 4)

    def draw_game(self, s):
        w, lv, art = self.world, self.world.level, self.art
        sx = random.uniform(-self.shake, self.shake) if self.state == "play" else 0
        sy = random.uniform(-self.shake, self.shake) if self.state == "play" else 0
        cx, cy = int(self.cam_x + sx), int(self.cam_y + sy)
        theme = THEMES[lv.world]
        _, _, tiles = art.theme(lv.world)
        self.draw_parallax(s, lv.world, self.cam_x)
        for x, y, msg in lv.signs:
            if -300 < x - cx < W + 300:
                f = art.font(28)
                wd, ht = f.size(msg)
                pygame.draw.rect(s, (60, 40, 20), (x - cx - wd / 2 - 12, y - cy - ht / 2 - 8,
                                                   wd + 24, ht + 16), border_radius=8)
                art.text(s, msg, 28, (x - cx, y - cy))

        first, last = max(0, cx // T - 1), min(lv.width, (cx + W) // T + 2)
        if lv.world != 5:
            for tx in range(first, last):
                if tx in lv.pits:
                    s.blit(art.pit_shade, (tx * T - cx, lv.pits[tx] * T - cy))
        t = self.anim
        for ty in range(ROWS):
            py = ty * T - cy
            row = lv.grid[ty]
            for tx in range(first, last):
                ch = row[tx]
                if ch == ".":
                    continue
                px = tx * T - cx
                if ch in "#BI":
                    top = ty == 0 or lv.grid[ty - 1][tx] not in "#I/\\"
                    s.blit(tiles[ch][top], (px, py))
                elif ch == "C":
                    age = w.crumbles.get((tx, ty), 0)
                    if age < 0.55:
                        j = random.randrange(-2, 3) if age else 0
                        s.blit(tiles["C"][0], (px + j, py))
                elif ch in "VU":
                    solid = w.vanish_solid(ch)
                    warn = solid and not w.vanish_solid(ch, w.otime + 0.6)
                    col = (80, 230, 220) if ch == "V" else (250, 150, 230)
                    if solid and not (warn and int(t * 12) % 2):
                        pygame.draw.rect(s, col, (px + 1, py, T - 2, T // 2), border_radius=6)
                        pygame.draw.rect(s, (255, 255, 255), (px + 1, py, T - 2, T // 2), 2,
                                         border_radius=6)
                        pygame.draw.rect(s, shade(col, 0.55), (px + 6, py + 20, T - 12, 20),
                                         border_radius=4)
                    else:
                        pygame.draw.rect(s, col, (px + 2, py + 1, T - 4, T - 2), 1, border_radius=6)
                elif ch in "/\\":
                    pts = [(px, py + T), (px + T, py), (px + T, py + T)] if ch == "/" else \
                          [(px, py), (px + T, py + T), (px, py + T)]
                    ice = lv.world == 3
                    pygame.draw.polygon(s, (120, 190, 235) if ice else theme["ground"], pts)
                    pygame.draw.line(s, theme["top"], pts[0], pts[1], 9)
                elif ch == "^" or ch == "v":
                    for i in range(3):
                        bx = px + i * 13 + 1
                        if ch == "^":
                            tri = [(bx, py + T), (bx + 6, py + 14), (bx + 12, py + T)]
                        else:
                            tri = [(bx, py), (bx + 6, py + 26), (bx + 12, py)]
                        pygame.draw.polygon(s, (205, 210, 225), tri)
                        pygame.draw.polygon(s, (80, 80, 100), tri, 2)
                elif ch == "L" or ch == "W":
                    surface = ty == 0 or lv.grid[ty - 1][tx] != ch
                    lava = ch == "L"
                    wave = int(math.sin(t * (3 if lava else 2) + tx * 0.9) * 4) + 6 if surface else 0
                    if lava:
                        pygame.draw.rect(s, (225, 70, 15), (px, py + wave, T, T - wave))
                        if surface:
                            pygame.draw.rect(s, (255, 190, 40), (px, py + wave, T, 6))
                            if random.random() < 0.004 and self.state == "play":
                                self.particles.append(Particle(tx * T + 20, ty * T + 8,
                                                               random.uniform(-20, 20), -130,
                                                               0.9, (255, 160, 40), 4, 200))
                        else:
                            pygame.draw.circle(s, (255, 130, 30),
                                               (px + 20, py + int(20 + 8 * math.sin(t * 2 + tx))), 6)
                elif ch == "G":
                    if len(w.got_keys) < len(lv.keys):
                        pygame.draw.rect(s, (70, 72, 82), (px, py, T, T))
                        for i in range(5, T, 11):
                            pygame.draw.line(s, (185, 188, 200), (px + i, py), (px + i, py + T), 5)
                        pygame.draw.circle(s, (255, 215, 60), (px + 20, py + 18), 6)
                    else:
                        pygame.draw.rect(s, (110, 110, 120), (px, py, T, 4))

        for i, m in enumerate(lv.movers):
            mx, my, mw, mh = w.mover_rect(m)
            r = pygame.Rect(int(mx - cx), int(my - cy), mw, mh)
            pygame.draw.rect(s, shade(theme["brick"], 0.55), r.move(0, 5), border_radius=7)
            pygame.draw.rect(s, theme["brick"], r, border_radius=7)
            pygame.draw.rect(s, (255, 255, 255), (r.x + 4, r.y + 3, r.w - 8, 3))
            for bx in (r.x + 9, r.right - 9):
                pygame.draw.circle(s, (60, 60, 70), (bx, r.y + 10), 4)

        for i, f in enumerate(lv.fallers):
            state, timer, fy, _ = w.faller_state(i)
            if state == "gone":
                continue
            j = random.randrange(-3, 4) if state == "shake" else 0
            r = pygame.Rect(int(f["x"] - cx + j), int(fy - cy), T, T)
            pygame.draw.rect(s, (115, 105, 110), r, border_radius=5)
            pygame.draw.rect(s, (60, 52, 60), r, 3, border_radius=5)
            for ex in (12, 28):
                pygame.draw.circle(s, (255, 90, 60), (r.x + ex, r.y + 17), 4)
            pygame.draw.line(s, (60, 52, 60), (r.x + 12, r.y + 29), (r.x + 28, r.y + 29), 3)

        for a, b in lv.portals:
            for (px, py), col in ((a, (175, 110, 255)), (b, (255, 160, 60))):
                for k in range(4):
                    rr = 26 - k * 6 + int(math.sin(t * 5 + k) * 2)
                    pygame.draw.ellipse(s, col, (px - cx - rr * 0.7, py - cy + 8 - rr,
                                                 rr * 1.4, rr * 2), 3)
        ex, ey = lv.exit
        open_ = w.rings_left == 0
        col = (90, 235, 255) if open_ else (120, 115, 130)
        for k in range(4):
            rr = 34 - k * 8 + (int(math.sin(t * 6 + k) * 3) if open_ else 0)
            pygame.draw.ellipse(s, col, (ex - cx - rr * 0.75, ey - cy + 2 - rr, rr * 1.5, rr * 2), 4)
        art.text(s, "EXIT" if open_ else "%d ring%s left" % (w.rings_left, "" if w.rings_left == 1 else "s"),
                 24, (ex - cx, ey - cy - 48))

        for i, (px, py) in enumerate(lv.checkpoints):
            on = i in w.got_checks
            x, y = px - cx, py - cy
            pygame.draw.line(s, (230, 230, 235), (x, y), (x, y - 62), 4)
            wave = math.sin(t * 6) * 4
            pygame.draw.polygon(s, (60, 220, 100) if on else (160, 160, 170),
                                [(x + 2, y - 62), (x + 30, y - 52 + wave), (x + 2, y - 42)])

        for i in range(len(lv.rings)):
            if i in w.got_rings:
                continue
            rx, ry = w.ring_position(i)
            if not -40 < rx - cx < W + 40:
                continue
            wd = max(7, int(abs(math.cos(t * 3 + i)) * 22))
            box = (int(rx - cx - wd / 2), int(ry - cy - 14), wd, 28)
            s.blit(art.light(24, (80, 60, 10)), (rx - cx - 24, ry - cy - 24),
                   special_flags=pygame.BLEND_RGB_ADD)
            pygame.draw.ellipse(s, (185, 120, 0), box, min(6, wd // 2))
            pygame.draw.ellipse(s, (255, 215, 50), box, min(4, wd // 2))
            pygame.draw.circle(s, (255, 255, 230), (int(rx - cx - wd * 0.2), int(ry - cy - 9)), 2)

        for i, (px, py) in enumerate(lv.keys):
            if i not in w.got_keys:
                self.draw_key(s, int(px - cx), int(py - cy + math.sin(t * 3) * 4))
        for i, (px, py, kind) in enumerate(lv.powers):
            if i in w.got_powers:
                continue
            x, y = int(px - cx), int(py - cy + math.sin(t * 3 + i) * 4)
            s.blit(art.light(34, shade(POWER_COLOR[kind], 0.45)), (x - 34, y - 34),
                   special_flags=pygame.BLEND_RGB_ADD)
            pygame.draw.circle(s, POWER_COLOR[kind], (x, y), 15)
            pygame.draw.circle(s, (255, 255, 255), (x, y), 15, 2)
            art.text(s, {"super": "J", "speed": "S", "shield": "D", "magnet": "M",
                         "slow": "T", "life": "+1"}[kind], 26, (x, y + 1))
            art.text(s, POWER_NAME[kind], 19, (x, y - 27))

        for sw in lv.saws:
            x, y = w.saw_pos(sw)
            x, y = x - cx, y - cy
            pygame.draw.line(s, (90, 90, 100), (sw["x"] - cx, sw["y"] - cy - 10), (x, y), 3)
            self.draw_saw(s, x, y, sw["rad"], w.otime * 9)
        for bl in lv.blades:
            tx_, ty_ = w.blade_tip(bl)
            a = (bl["cx"] - cx, bl["cy"] - cy)
            b = (tx_ - cx, ty_ - cy)
            pygame.draw.line(s, (90, 95, 110), a, b, 10)
            pygame.draw.line(s, (230, 235, 245), a, b, 4)
            self.draw_saw(s, b[0], b[1], 8, w.otime * 12)
            pygame.draw.circle(s, (60, 60, 75), a, 11)
            pygame.draw.circle(s, (240, 200, 60), a, 5)

        for i, e in enumerate(lv.enemies):
            if i in w.dead_enemies:
                continue
            x, y = w.enemy_pos(e)
            x, y = int(x - cx), int(y - cy)
            bob = int(math.sin(t * 9 + i) * 2)
            pygame.draw.ellipse(s, (120, 50, 150), (x - 17, y - 14 + bob, 34, 29 - bob))
            pygame.draw.ellipse(s, (170, 95, 200), (x - 11, y - 11 + bob, 18, 9))
            for side in (-7, 7):
                pygame.draw.circle(s, (255, 255, 255), (x + side, y - 2 + bob), 5)
                pygame.draw.circle(s, (20, 0, 0), (x + side, y - 1 + bob), 2)
                pygame.draw.line(s, (30, 0, 40), (x + side * 1.7, y - 12 + bob), (x + side * 0.3, y - 7 + bob), 3)
                pygame.draw.circle(s, (50, 20, 60), (x + side * 2 - side // 2, y + 14), 4)

        if w.dead_timer <= 0 and not w.game_over:
            self.draw_ball(s, w, cx, cy)

        # water is drawn over the ball so it looks submerged
        water = pygame.Surface((T, T), pygame.SRCALPHA)
        water.fill((40, 130, 230, 120))
        for ty in range(ROWS):
            for tx in range(first, last):
                if lv.grid[ty][tx] == "W":
                    surf = lv.grid[ty - 1][tx] != "W"
                    wave = int(math.sin(t * 2.5 + tx) * 3) + 4 if surf else 0
                    s.blit(water, (tx * T - cx, ty * T - cy + wave), (0, 0, T, T - wave))
                    if surf:
                        pygame.draw.line(s, (200, 235, 255), (tx * T - cx, ty * T - cy + wave),
                                         (tx * T - cx + T, ty * T - cy + wave), 3)

        for p in self.particles:
            size = max(1, int(p.size * p.life / p.max) + 1)
            pygame.draw.circle(s, p.color, (int(p.x - cx), int(p.y - cy)), size)

        if lv.world == 1:
            self.draw_darkness(s, w, cx, cy)
        elif lv.world == 2:
            for tx in range(first, last, 2):
                for ty in range(ROWS):
                    if lv.grid[ty][tx] == "L":
                        s.blit(art.light(90, (70, 22, 0)), (tx * T - cx - 70, ty * T - cy - 90),
                               special_flags=pygame.BLEND_RGB_ADD)
                        break

    def draw_darkness(self, s, w, cx, cy):
        dark = pygame.Surface((W, H))
        dark.fill((70, 68, 95))

        def lamp(x, y, radius, color):
            dark.blit(self.art.light(radius, color), (x - cx - radius, y - cy - radius),
                      special_flags=pygame.BLEND_RGB_ADD)

        lamp(w.x, w.y, 260, (230, 215, 190))
        for i in range(len(w.level.rings)):
            if i not in w.got_rings:
                x, y = w.ring_position(i)
                if -80 < x - cx < W + 80:
                    lamp(x, y, 60, (190, 150, 60))
        for a, b in w.level.portals:
            lamp(a[0], a[1], 110, (150, 100, 220))
            lamp(b[0], b[1], 110, (220, 150, 80))
        lamp(w.level.exit[0], w.level.exit[1], 120, (110, 200, 220))
        for x, y in w.level.checkpoints:
            lamp(x, y - 40, 90, (120, 160, 120))
        s.blit(dark, (0, 0), special_flags=pygame.BLEND_RGB_MULT)

    def draw_saw(self, s, x, y, rad, angle):
        pts = []
        for i in range(16):
            a = angle + i * math.pi / 8
            r = rad + 3 if i % 2 == 0 else rad * 0.68
            pts.append((x + math.cos(a) * r, y + math.sin(a) * r))
        pygame.draw.polygon(s, (195, 200, 215), pts)
        pygame.draw.polygon(s, (70, 70, 90), pts, 2)
        pygame.draw.circle(s, (200, 60, 50), (int(x), int(y)), max(3, rad // 3))

    def draw_ball(self, s, w, cx, cy):
        x, y = w.x - cx, w.y - cy
        # soft shadow projected on the floor below
        tx = int(w.x // T)
        for ty in range(max(0, int((w.y + R) // T)), min(ROWS, int(w.y // T) + 7)):
            if w.is_solid(tx, ty):
                d = max(0, ty * T - (w.y + R))
                k = max(0.25, 1 - d / 220)
                sh = pygame.Surface((int(32 * k), int(10 * k)), pygame.SRCALPHA)
                pygame.draw.ellipse(sh, (0, 0, 0, int(100 * k)), sh.get_rect())
                s.blit(sh, sh.get_rect(center=(x, ty * T - cy + 2)))
                break
        sq = self.squash
        if not w.grounded:
            sq = sq - min(0.14, abs(w.vy) / 5200)
        sq = max(-0.28, min(0.35, sq))
        bw, bh = int((R * 2 + 1) * (1 + sq)), int((R * 2 + 1) * (1 - sq * 0.85))
        img = pygame.transform.smoothscale(self.art.ball, (bw, bh))
        if w.invuln > 0 and int(self.anim * 14) % 2:
            img.set_alpha(110)
        rect = img.get_rect(midbottom=(int(x), int(y + R + 1)))
        s.blit(img, rect)
        dx, dy = math.cos(self.roll), math.sin(self.roll)
        pygame.draw.circle(s, (130, 0, 15), (int(rect.centerx + dx * bw * 0.28),
                                             int(rect.centery + dy * bh * 0.28)), 3)
        if "shield" in w.powers:
            pygame.draw.circle(s, (120, 220, 255), rect.center, R + 8, 3)
        if "magnet" in w.powers:
            pygame.draw.circle(s, (255, 90, 90), rect.center, R + 12 + int(math.sin(self.anim * 10) * 3), 1)
        if "speed" in w.powers and abs(w.vx) > 100:
            for i in range(1, 4):
                pygame.draw.circle(s, (255, 190, 80), (int(x - w.vx * 0.02 * i), int(y)), R - i * 3, 2)

    # ---- loop ------------------------------------------------------------
    def run(self):
        while self.running:
            dt = min(0.1, self.clock.tick(FPS) / 1000.0)
            for e in pygame.event.get():
                self.handle(e)
            self.update(dt)
            self.draw()
        self.save.write()
        pygame.quit()


# =====================================================================
# 8. ENTRY POINT
# =====================================================================
def replay(level_index, runs, bounce_v=215.0):
    """Replay recorded inputs [(direction, jump, steps), ...] and return the World."""
    w = World(make_level(level_index), bounce_v)
    prev = False
    for direction, jump, steps in runs:
        for _ in range(steps):
            c = Controls(left=direction < 0, right=direction > 0, jump=bool(jump),
                         jump_pressed=bool(jump) and not prev)
            prev = bool(jump)
            w.step(c)
            w.events.clear()
    return w


def self_test(solutions_file, report_file):
    """Used to verify a built .exe: runs every screen and replays all levels."""
    report = {"ok": False, "credit": CREDIT}
    try:
        with open(solutions_file, "r", encoding="utf-8") as f:
            solutions = json.load(f)
        app = App(Save(report_file + ".save"), headless=True)
        report["audio"] = app.audio.ok
        results = []
        for n in range(NUM_LEVELS):
            app.start_level(n)
            app.trans = 0
            for _ in range(30):
                app.update(1 / 60, Controls(right=True))
                app.draw()
            w = replay(n, solutions[str(n)])
            results.append(dict(level=n + 1, won=w.won, deaths=w.deaths,
                                rings_left=w.rings_left, time=round(w.time, 1)))
        for state in ("menu", "levels", "settings", "confirm", "paused"):
            app.go(state)
            app.draw()
        report["levels"] = results
        report["ok"] = all(r["won"] for r in results)
        pygame.quit()
    except Exception:
        import traceback
        report["error"] = traceback.format_exc()
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    return 0 if report["ok"] else 1


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--selftest":
        return self_test(sys.argv[2], sys.argv[3])
    try:
        App().run()
    except Exception:
        import traceback
        msg = traceback.format_exc()
        try:
            log = os.path.join(os.path.dirname(save_path()) or ".", "crash.log")
            os.makedirs(os.path.dirname(log), exist_ok=True)
            with open(log, "w", encoding="utf-8") as f:
                f.write(msg)
        except OSError:
            pass
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
