"""Still lily pads floating around the edges of the pond.

Now and then (SPAWNS_PER_HOUR on average, at random times) a pad appears
somewhere along an edge, fades in over FADE_SECONDS, floats there without
moving for LIFE_SECONDS and then fades out. Each sits with its centre within
a few px of an edge, sometimes hanging partly off screen, and never on top of
another pad. At most MAX_PADS at once; a spawn with no free spot is skipped.

Each pad is drawn once from a random shape: an OLIVE disc with the classic
notch cut towards a random direction, and now and then a small white flower
with a gold centre. The fade is a dissolve, not a palette fade: every pixel
of the pad has a random rank, and a fade step shows the pixels ranked below
it. The pond palette has no free slots, and drawing in the canvas's own slots
means the pads go gray with the CO2 shift like everything else. The pad's
stamp is only redrawn on a fade step (FADE_STEPS each way), so a frame is
one blit per pad.

Times are pond time: the clock runs on dt * time_scale (POND_TIME_SCALE), so
a sped-up pond turns its pads over faster too. Pads aren't saved; after a
restart START_PADS are back at once, part way through their hour.
"""

import random
from math import atan2, cos, log, pi, sin

from _dio import dio
from creatures.colors import GOLD, OLIVE, WHITE
from graphics import stamps

SPAWNS_PER_HOUR = 7
LIFE_SECONDS = 3600  # from the start of the fade in to the end of the fade out
FADE_SECONDS = 5
FADE_STEPS = 12
MAX_PADS = 8
START_PADS = 6  # shown fully faded in at scene start

DIAMETERS = (5, 7, 7, 9, 9, 11)
# The notch: a wedge this wide (radians, total) from the centre outwards
NOTCH_WIDTH = 0.7
FLOWER_CHANCE = 0.25
# How far a pad's centre sits from its edge, in px: negative is off screen
EDGE_OFFSET = (-1, 5)
# Space kept between pads
GAP = 1
SPOT_TRIES = 6


def _wait():
    """Pond seconds to the next spawn: exponential, so spawns are random but
    average SPAWNS_PER_HOUR."""
    return -log(1.0 - random.random()) * 3600 / SPAWNS_PER_HOUR


def _shape(diameter):
    """[(x, y, slot)] for a pad diameter px across, in a random order (the
    dissolve's ranks)."""
    c = (diameter - 1) / 2
    r2 = (diameter / 2) ** 2 + 0.3
    notch = random.uniform(-pi, pi)
    pixels = {}
    for y in range(diameter):
        for x in range(diameter):
            dx, dy = x - c, y - c
            if dx * dx + dy * dy > r2:
                continue
            # Inside the notch's wedge (the centre pixel stays)
            if dx or dy:
                a = atan2(dy, dx) - notch
                a = (a + pi) % (2 * pi) - pi
                if abs(a) < NOTCH_WIDTH / 2:
                    continue
            pixels[(x, y)] = OLIVE
    if random.random() < FLOWER_CHANCE:
        # A plus of white petals round a gold centre, off to one side of
        # the pad's middle and away from the notch
        a = notch + pi + random.uniform(-1.0, 1.0)
        d = c / 2
        fx = int(c + d * cos(a) + 0.5)
        fy = int(c + d * sin(a) + 0.5)
        for x, y, slot in (
            (fx, fy, GOLD),
            (fx - 1, fy, WHITE),
            (fx + 1, fy, WHITE),
            (fx, fy - 1, WHITE),
            (fx, fy + 1, WHITE),
        ):
            if 0 <= x < diameter and 0 <= y < diameter:
                pixels[(x, y)] = slot
    shape = [(x, y, slot) for (x, y), slot in pixels.items()]
    # Fisher-Yates (no random.shuffle on CircuitPython)
    for i in range(len(shape) - 1, 0, -1):
        j = random.randrange(i + 1)
        shape[i], shape[j] = shape[j], shape[i]
    return shape


class Pad:
    def __init__(self, x, y, diameter):
        self.x = x
        self.y = y
        self.diameter = diameter
        self.shape = _shape(diameter)
        self.bitmap = dio.Bitmap(diameter, diameter, stamps.VALUES)
        self.age = 0.0
        self.step = 0  # fade steps shown, 0..FADE_STEPS

    def target_step(self):
        """The fade step for the pad's age."""
        t = min(self.age, LIFE_SECONDS - self.age)
        if t >= FADE_SECONDS:
            return FADE_STEPS
        if t <= 0:
            return 0
        return int(t * FADE_STEPS / FADE_SECONDS) + 1

    def redraw(self):
        """Show the first step / FADE_STEPS of the pixels."""
        bitmap = self.bitmap
        bitmap.fill(0)
        shown = len(self.shape) * self.step // FADE_STEPS
        for i in range(shown):
            x, y, slot = self.shape[i]
            bitmap[x, y] = slot


class LilyPads:
    def __init__(self, canvas, width, height, time_scale=1):
        self.canvas = canvas
        self.width = width
        self.height = height
        self.time_scale = time_scale
        self.pads = []
        self._next = _wait()
        # A few already floating when the scene starts, so there's something
        # to see straight away. Random ages, so they leave at different times.
        for _ in range(START_PADS):
            self._spawn()
        for pad in self.pads:
            pad.age = random.uniform(FADE_SECONDS, LIFE_SECONDS - FADE_SECONDS)

    def _spot(self, diameter):
        """(x, y) of a free spot by a random edge for a pad's centre, or
        None."""
        r = diameter // 2
        for _ in range(SPOT_TRIES):
            edge = random.randrange(4)
            offset = random.randint(*EDGE_OFFSET)
            if edge < 2:
                y = random.randrange(self.height)
                x = offset if edge == 0 else self.width - 1 - offset
            else:
                x = random.randrange(self.width)
                y = offset if edge == 2 else self.height - 1 - offset
            for pad in self.pads:
                reach = r + pad.diameter // 2 + 1 + GAP
                if abs(pad.x - x) < reach and abs(pad.y - y) < reach:
                    break
            else:
                return x, y
        return None

    def _spawn(self):
        if len(self.pads) >= MAX_PADS:
            return
        diameter = random.choice(DIAMETERS)
        spot = self._spot(diameter)
        if spot is not None:
            self.pads.append(Pad(spot[0], spot[1], diameter))

    def tick(self, dt):
        """Age the pads, spawn and remove them. Runs while the display
        sleeps too (no drawing)."""
        dt *= self.time_scale
        self._next -= dt
        while self._next <= 0:
            self._spawn()
            self._next += _wait()
        for pad in self.pads:
            pad.age += dt
        if self.pads and self.pads[0].age >= LIFE_SECONDS:
            self.pads = [p for p in self.pads if p.age < LIFE_SECONDS]

    def update(self, dt):
        """tick, then draw every pad, redrawing its stamp on a fade step."""
        self.tick(dt)
        canvas = self.canvas
        for pad in self.pads:
            step = pad.target_step()
            if step != pad.step:
                pad.step = step
                pad.redraw()
            r = pad.diameter // 2
            stamps.blit(canvas, pad.bitmap, pad.x - r, pad.y - r)
