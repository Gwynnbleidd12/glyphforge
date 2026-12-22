"""Six small rooms, one tool each. Keys 1-6 switch; every room is a scene of its own."""

import numpy as np

from glyphforge import RAMPS, Scene, Shading, encode, palettes
from glyphforge import fields as F
from glyphforge.react import CellBuffer, Drive, Envelope, Particles, Ripples, StateMachine

# --- feel: change a number and save ----------------------------------------------------
WATER_SPEED = 0.9  # how fast waves travel
WATER_DAMPING = 0.7  # higher = calms down sooner
WATER_WAKE = 2.2  # wave made by moving the cursor
WATER_SPLASH = 26.0  # wave made by a click
RAIN_CHANCE = 0.012  # drops per tick when nobody touches the water

SWARM_SIZE = 1800
SWARM_WANDER = 1.6  # strength of the invisible current
SWARM_FEAR = 26.0  # how hard they run
SWARM_SIGHT = 0.30  # how close you may get; grows with your speed
SWARM_DRAG = 2.6
SWARM_ELBOW = 0.9  # how much they avoid each other

ROPE_STIFFNESS = 2600.0  # higher = tighter rope, faster waves
ROPE_DAMPING = 1.1  # lower = swings longer
ROPE_GRAB = 0.25  # how close to the rope you have to press

SKIN_HEAL = 5.0  # seconds until a scratch is half healed
SCRATCH_RADIUS = 0.05

HEAT_HALF_LIFE = 0.9
HEAT_AMOUNT = 0.16  # left behind per tick; pressing gives three times as much
HEAT_RISE = 0.55  # upward speed
HEAT_SPREAD = 0.004

TEXT = "SHAKE ME"
TEXT_PULL = 34.0  # how hard letters are drawn home
TEXT_DRAG = 5.5
TEXT_BLAST = 5.0
TEXT_CALM_TIME = 0.8  # seconds they float before coming back


class Water(Scene):
    """Ripples: move slowly, move fast, click."""

    palette = palettes.ICE

    def setup(self, ctx):
        self.water = Ripples(ctx.grid, WATER_SPEED, WATER_DAMPING)
        self.fx.vignette.amount = 0.4

    def update(self, ctx):
        cursor, speed = ctx.input.cursor, ctx.gestures.speed
        if cursor and speed > 0.05:
            self.water.splash(cursor, 0.07, WATER_WAKE * min(speed, 6.0) * ctx.dt * 10)
        for poke in ctx.gestures.pokes:
            self.water.splash(poke.pos, 0.10, WATER_SPLASH * poke.strength)
        if ctx.gestures.idle > 2.0 and ctx.rng.random() < RAIN_CHANCE:
            x, y = ctx.rng.uniform(-1.0, 1.0, 2)
            self.water.splash((x * ctx.grid.aspect, y), 0.06, 7.0)
        self.water.step(ctx.dt)

    def render(self, ctx):
        g = ctx.grid
        height = self.water.at(ctx.alpha)
        slope_y, slope_x = np.gradient(height, g.dy, g.dx)
        deep = F.fbm(g.x * 2 + 0.3 * slope_x, g.y * 2 + 0.3 * slope_y + ctx.t * 0.08, seed=3)
        return Shading(luma=0.12 + 0.35 * deep + 0.30 * (0.5 * slope_x + 0.9 * slope_y))


class Swarm(Scene):
    """Particles: they let a slow hand come close and run from a fast one."""

    palette = palettes.PHOSPHOR

    def setup(self, ctx):
        self.bugs = Particles(SWARM_SIZE)
        spread = (ctx.grid.aspect, 1.0)
        self.bugs.spawn(ctx.rng.uniform(-1.0, 1.0, (SWARM_SIZE, 2)) * spread)
        self.trail = CellBuffer(ctx.grid, half_life=0.12, limit=3.0)
        self.crowd = CellBuffer(ctx.grid, half_life=0.08, limit=8.0)
        self.fx.bloom.amount = 0.6

    def update(self, ctx):
        pos, vel = self.bugs.pos, self.bugs.vel
        x, y = pos[:, 0], pos[:, 1]
        push = np.empty_like(pos)
        push[:, 0] = F.gradient_noise(x * 2, y * 2 + ctx.t * 0.2, seed=1)
        push[:, 1] = F.gradient_noise(x * 2 + 50, y * 2 - ctx.t * 0.2, seed=2)
        push *= SWARM_WANDER
        if ctx.input.cursor:
            away = pos - np.asarray(ctx.input.cursor, np.float32)
            sight = SWARM_SIGHT * (1.0 + 0.2 * min(ctx.gestures.speed, 5.0))
            distance = F.length(away[:, 0], away[:, 1])[:, None] + 1e-4
            fear = np.clip(1.0 - distance / sight, 0.0, 1.0)
            push += SWARM_FEAR * fear * away / distance
        for poke in ctx.gestures.pokes:
            away = pos - np.asarray(poke.pos, np.float32)
            near = np.exp(-(away**2).sum(axis=1, keepdims=True) / 0.12)
            vel += 14.0 * poke.strength * near * away
        # Down the slope of the smoothed density, so they never pile up.
        slope_y, slope_x = np.gradient(self.crowd.value, ctx.grid.dy, ctx.grid.dx)
        row, col, on = self.bugs.cells(ctx.grid)
        push[on, 0] -= SWARM_ELBOW * slope_x[row, col]
        push[on, 1] -= SWARM_ELBOW * slope_y[row, col]
        # Walls push back softly.
        edge = np.array([ctx.grid.aspect, 1.0], np.float32) - 0.08
        push -= 40.0 * np.sign(pos) * np.maximum(np.abs(pos) - edge, 0.0)
        vel += push * ctx.dt
        self.bugs.step(ctx.dt, drag=SWARM_DRAG)
        here = self.bugs.density(ctx.grid)
        self.crowd.value += here * 0.12
        self.crowd.diffuse(0.02, ctx.dt)
        self.crowd.step(ctx.dt)
        self.trail.value += here * 0.25
        self.trail.step(ctx.dt)

    def render(self, ctx):
        here = self.bugs.density(ctx.grid, ctx.alpha)
        return Shading(luma=0.20 * self.trail.value + 0.40 * np.minimum(here, 2.0))


class Rope(Scene):
    """Drag: grab the rope, pull it, let go."""

    palette = palettes.AMBER
    points = 80

    def setup(self, ctx):
        self.on_resize(ctx.grid)
        self.shape = self.rest.copy()  # (points, 2) float32
        self.before = self.shape
        self.speed = np.zeros_like(self.rest)
        self.held = None  # index of the point in the hand
        self.glow = CellBuffer(ctx.grid, half_life=0.10, limit=2.0)
        self.fx.bloom.amount = 0.7

    def on_resize(self, grid):
        x = np.linspace(-grid.aspect * 0.9, grid.aspect * 0.9, self.points)
        self.rest = np.stack([x, 0.25 * (1 - (x / x[-1]) ** 2)], axis=1).astype(np.float32)

    def update(self, ctx):
        cursor = ctx.input.cursor
        for poke in ctx.gestures.pokes:
            distance = np.linalg.norm(self.shape - np.asarray(poke.pos, np.float32), axis=1)
            nearest = int(distance.argmin())
            if distance[nearest] < ROPE_GRAB:
                self.held = min(max(nearest, 1), self.points - 2)
        if self.held is not None and not (ctx.input.buttons and cursor):
            self.held = None
            ctx.emit("twang", strength=float(np.abs(self.shape - self.rest).max()))

        self.before = self.shape.copy()
        steps = 4  # small steps keep the tight rope stable
        h = ctx.dt / steps
        for _ in range(steps):
            offset = self.shape - self.rest
            force = np.zeros_like(offset)
            force[1:-1] = ROPE_STIFFNESS * (offset[2:] - 2 * offset[1:-1] + offset[:-2])
            force -= 6.0 * offset
            self.speed = (self.speed + force * h) * np.float32(np.exp(-ROPE_DAMPING * h))
            self.speed[[0, -1]] = 0.0
            self.shape = self.shape + self.speed * np.float32(h)
            if self.held is not None:
                self.shape[self.held] = cursor
                self.speed[self.held] = 0.0
        self.glow.value += 0.5 * np.minimum(self.draw(ctx.grid, 1.0), 1.0)
        self.glow.step(ctx.dt)

    def draw(self, grid, alpha):
        """(rows, cols) float32 number of rope samples per cell."""
        shape = self.before + (self.shape - self.before) * alpha
        at = np.linspace(0, self.points - 1, 1500)
        x, y = (np.interp(at, np.arange(self.points), shape[:, i]) for i in range(2))
        col = np.clip((x / grid.aspect + 1) * 0.5 * grid.cols, 0, grid.cols - 1).astype(int)
        row = np.clip((y + 1) * 0.5 * grid.rows, 0, grid.rows - 1).astype(int)
        count = np.bincount(row * grid.cols + col, minlength=grid.rows * grid.cols)
        return count.reshape(grid.shape).astype(np.float32)

    def render(self, ctx):
        rope = np.minimum(self.draw(ctx.grid, ctx.alpha), 1.0)
        return Shading(luma=0.75 * rope + 0.30 * self.glow.value)


class Scratch(Scene):
    """CellBuffer.line: press and scratch the surface, then watch it heal."""

    palette = palettes.CRIMSON

    def setup(self, ctx):
        self.wounds = CellBuffer(ctx.grid, half_life=SKIN_HEAL)
        self.soreness = Drive(rise=0.5, decay=0.15)
        self.last = None
        self.fx.grain.amount = 0.35

    def update(self, ctx):
        cursor = ctx.input.cursor if ctx.input.buttons else None
        moved = min(1.0, ctx.gestures.speed / 2.0) if cursor else 0.0
        if cursor:
            depth = 0.15 + 0.6 * moved  # a fast stroke cuts deeper
            self.wounds.line(self.last or cursor, cursor, SCRATCH_RADIUS, depth)
        self.last = cursor
        self.soreness.step(ctx.dt, feed=moved)
        self.wounds.diffuse(0.0006, ctx.dt)
        self.wounds.step(ctx.dt)

    def render(self, ctx):
        g, wound = ctx.grid, self.wounds.value
        pulse = 1.0 + 0.5 * self.soreness.value * F.bump((ctx.t * 1.6) % 1.0, 0.2, 0.15)
        fibres = F.fbm(g.x * 3, g.y * 14, seed=9)
        flesh = F.fbm(g.x * 12, g.y * 12, seed=4)
        whole = F.smoothstep(0.45, 0.15, wound)
        luma = 0.5 * fibres * whole + (0.35 + 0.8 * flesh) * (1 - whole) * pulse
        color = self.palette.ramp(0.15 + 0.5 * fibres) * 0.7
        blood = self.palette["blood"] * (0.8 + 0.7 * flesh)[..., None]
        return Shading(luma=luma, color=F.mix(blood, color, whole[..., None]))


class Heat(Scene):
    """CellBuffer.advect and diffuse: the cursor leaves heat that rises and cools."""

    palette = palettes.AMBER

    def setup(self, ctx):
        self.heat = CellBuffer(ctx.grid, half_life=HEAT_HALF_LIFE, limit=1.6)
        self.last = None
        self.fx.bloom.amount = 0.8

    def update(self, ctx):
        g, cursor = ctx.grid, ctx.input.cursor
        if cursor:
            pressed = 3.0 if ctx.input.buttons else 1.0
            amount = HEAT_AMOUNT * (0.4 + min(ctx.gestures.speed, 4.0)) * pressed
            self.heat.line(self.last or cursor, cursor, 0.06, amount)
        self.last = cursor
        sway = F.gradient_noise(g.x * 3, g.y * 3 + ctx.t * 1.5, seed=5)
        self.heat.advect(0.5 * sway, -HEAT_RISE * (0.4 + self.heat.value), ctx.dt)
        self.heat.diffuse(HEAT_SPREAD, ctx.dt)
        self.heat.step(ctx.dt)

    def render(self, ctx):
        g = ctx.grid
        embers = F.fbm(g.x * 6, g.y * 6 + ctx.t * 0.8, seed=6)
        return Shading(luma=0.05 * embers + self.heat.value * (0.55 + 0.9 * embers))


FONT = {  # 5 rows of 4 columns
    "S": (" ###", "#   ", " ## ", "   #", "### "),
    "H": ("#  #", "#  #", "####", "#  #", "#  #"),
    "A": (" ## ", "#  #", "####", "#  #", "#  #"),
    "K": ("#  #", "# # ", "##  ", "# # ", "#  #"),
    "E": ("####", "#   ", "### ", "#   ", "####"),
    "M": ("#   #", "## ##", "# # #", "#   #", "#   #"),
    " ": ("    ", "    ", "    ", "    ", "    "),
}


class Letters(Scene):
    """Shake and StateMachine: the words fall apart, float, and find their way back."""

    palette = palettes.MONO

    def setup(self, ctx):
        self.on_resize(ctx.grid)
        self.blast = Envelope(attack=0.0, decay=0.7)
        self.shake = 0.0
        self.mood = mood = StateMachine("whole")
        mood.add("whole")
        mood.add("scattered", min_time=TEXT_CALM_TIME)
        mood.when("whole", "scattered", lambda: self.shake > 0.6)
        mood.when("scattered", "whole", lambda: self.shake < 0.1)

    def on_resize(self, grid):
        picture = np.array([list(" ".join(FONT[c][row] for c in TEXT)) for row in range(5)])
        scale = max(1, int(grid.cols * 0.85) // picture.shape[1])
        big = picture.repeat(max(1, round(scale / 2 * 1.3)), axis=0).repeat(scale, axis=1)
        row, col = np.nonzero(big == "#")
        row = np.clip(row + (grid.rows - big.shape[0]) // 2, 0, grid.rows - 1)
        col = np.clip(col + (grid.cols - big.shape[1]) // 2, 0, grid.cols - 1)
        self.home = np.stack([grid.x[row, col], grid.y[row, col]], axis=1)
        self.bits = Particles(len(row))
        self.bits.spawn(self.home)
        words = (TEXT.replace(" ", "") * len(row))[: len(row)]
        self.glyphs = encode(words)

    def update(self, ctx):
        self.shake = ctx.gestures.shake
        self.mood.step(ctx.dt)
        bits = self.bits
        if self.mood.state == "scattered":
            kick = ctx.rng.normal(size=bits.vel.shape).astype(np.float32)
            bits.vel += TEXT_BLAST * self.shake * kick * ctx.dt * 12
            self.blast.trigger(self.shake)
            drag = 2.0
        else:
            bits.vel += TEXT_PULL * (self.home - bits.pos) * ctx.dt
            drag = TEXT_DRAG
        for poke in ctx.gestures.pokes:
            away = bits.pos - np.asarray(poke.pos, np.float32)
            near = np.exp(-(away**2).sum(axis=1, keepdims=True) / 0.04)
            bits.vel += 45.0 * poke.strength * near * away
        bits.step(ctx.dt, drag)
        self.blast.step(ctx.dt)
        self.fx.chroma.amount = 0.35 * self.blast.value
        self.fx.glitch.amount = 0.5 * self.blast.value
        self.fx.scanlines.amount = 0.4

    def render(self, ctx):
        override = np.full(ctx.grid.shape, -1, np.int32)
        self.bits.stamp(override, self.glyphs, ctx.grid, ctx.alpha)
        return Shading(luma=np.float32(0.9) * (override >= 0), glyph_override=override)


class Playground(Scene):
    """Shows one room at a time."""

    ramp = RAMPS["dense"]
    seed = 11
    rooms_in_order = (Water, Swarm, Rope, Scratch, Heat, Letters)

    def setup(self, ctx):
        self.rooms = []
        for room_class in self.rooms_in_order:
            room = room_class()
            room.fx = type(self.fx)()  # each room keeps its own effects
            room.setup(ctx)
            self.rooms.append(room)
        self.arrive = Envelope(attack=0.0, decay=0.5)
        self.open(0)

    def open(self, index):
        self.index = index
        self.fx = self.rooms[index].fx
        self.arrive.trigger()

    def update(self, ctx):
        for i in range(len(self.rooms)):
            if str(i + 1) in ctx.input.keys_pressed and i != self.index:
                self.open(i)
        self.arrive.step(ctx.dt)
        self.fx.fade.amount = self.arrive.value
        self.rooms[self.index].update(ctx)

    def render(self, ctx):
        room = self.rooms[self.index]
        shading = room.render(ctx)
        shading.palette = room.palette
        self.write_title(shading, ctx.grid, f"{self.index + 1}/6  {room.__doc__}")
        return shading

    def write_title(self, shading, grid, text):
        text = text[: grid.cols - 4]
        if shading.glyph_override is None:
            shading.glyph_override = np.full(grid.shape, -1, np.int32)
        text = f" {text} "
        area = np.s_[grid.rows - 2, 1 : 1 + len(text)]
        shading.glyph_override[area] = encode(text)
        shading.luma[area] = 0.8
        if shading.color is not None:
            shading.color[area] = shading.palette.ramp(np.float32(0.8))

    def save_state(self):
        return {"room": self.index}

    def load_state(self, state):
        self.open(state["room"])

    def debug(self):
        room = self.rooms[self.index]
        extra = {"mood": room.mood.state} if hasattr(room, "mood") else {}
        return {"room": type(room).__name__, **extra}
