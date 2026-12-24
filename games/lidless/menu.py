"""The screens around the game: title, pause, settings. Only words and which one is chosen.

Works with the keys (up, down, left, right, Enter) and with the mouse. Where a line stands is
worked out from the grid, by the same function for drawing and for clicking.
"""

from dataclasses import dataclass

from . import tuning as T

LANGUAGES = ("tr", "en")
SENSITIVITIES = (0.4, 0.55, 0.7, 0.85, 1.0, 1.2, 1.5, 1.9, 2.4)
WIDER = (-15, -10, -5, 0, 5, 10, 15, 20)  # degrees added to the field of view
SETTLE = 20  # ticks; a mouse that was just let go jumps to the middle of the window
NUMERALS = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII")

WORDS = {
    "tr": {
        "new": "yeni oyun",
        "continue": "devam",
        "settings": "ayarlar",
        "quit": "çıkış",
        "resume": "devam",
        "restart": "bölümü baştan al",
        "title": "ana menü",
        "speed": "fare hızı",
        "fov": "görüş açısı",
        "sway": "yürüme sallantısı",
        "calm": "azaltılmış parlama",
        "language": "dil",
        "back": "geri",
        True: "açık",
        False: "kapalı",
        "tr": "türkçe",
        "en": "english",
    },
    "en": {
        "new": "new game",
        "continue": "continue",
        "settings": "settings",
        "quit": "quit",
        "resume": "resume",
        "restart": "restart level",
        "title": "main menu",
        "speed": "mouse speed",
        "fov": "field of view",
        "sway": "walking sway",
        "calm": "reduced flashing",
        "language": "language",
        "back": "back",
        True: "on",
        False: "off",
        "tr": "türkçe",
        "en": "english",
    },
}
CHOICES = {  # what the arrows go through
    "speed": SENSITIVITIES,
    "fov": WIDER,
    "sway": (False, True),
    "calm": (False, True),
    "language": LANGUAGES,
}


@dataclass
class Settings:
    """What a player may change. Kept between sessions."""

    speed: float = 1.0  # of the mouse, times tuning.SENSITIVITY
    fov: int = 0  # degrees, added to tuning.FOV
    sway: bool = True
    calm: bool = False  # no flicker, no color shift, a dimmer end
    language: str = "tr"

    @classmethod
    def of(cls, saved):
        """From saved data; whatever is unknown or damaged keeps its default."""
        found = {k: v for k, v in saved.items() if k in CHOICES and v in CHOICES[k]}
        return cls(**found)

    def change(self, name, way, around=False):
        """The next (``way`` 1) or previous (-1) choice; ``around`` starts over at the end."""
        choices = CHOICES[name]
        i = choices.index(getattr(self, name)) + way
        i = i % len(choices) if around else max(0, min(len(choices) - 1, i))
        setattr(self, name, choices[i])


class Menu:
    """One list of lines. ``screen`` is "title", "pause", "settings", or "play" for none."""

    MIDDLE = {"title": 0.86, "pause": 0.5, "settings": 0.5}  # of the picture height

    def __init__(self):
        self.screen, self.chosen = "title", 0
        self.before = "title"  # where "back" leads
        self.cursor = None  # where the mouse was; it only counts when it moves
        self.age = 0  # ticks since the screen was opened

    def open(self, screen, reached=0, at=None):
        """Show a screen with its first line chosen, or the line named ``at``."""
        if screen == "settings":
            self.before = self.screen
        self.screen, self.chosen, self.cursor = screen, 0, None
        self.age = 0
        if at is not None:
            self.chosen = self.lines(reached).index(at)

    def lines(self, reached):
        """The names of the lines. ``reached`` is the level to continue with, 0 none."""
        if self.screen == "title":
            return [*(["continue"] if reached else []), "new", "settings", "quit"]
        if self.screen == "pause":
            return ["resume", "restart", "settings", "title"]
        return [*CHOICES, "back"] if self.screen == "settings" else []

    def rows(self, count, grid):
        """The row of every line on the grid, with an empty one between if there is room."""
        step = 2 if grid.rows >= 40 else 1
        first = round(self.MIDDLE[self.screen] * grid.rows - step * (count - 1) / 2)
        first = min(first, grid.rows - 1 - step * (count - 1))
        return [first + step * i for i in range(count)]

    def text(self, name, settings, reached):
        """What a line says."""
        words = WORDS[settings.language]
        if name == "continue":
            return f"{words[name]}  {NUMERALS[reached]}"
        if name not in CHOICES:
            return words[name]
        value = getattr(settings, name)
        if name == "speed":
            shown = f"{SENSITIVITIES.index(value) + 1}"
        elif name == "fov":
            shown = f"{T.FOV + value:.0f}"
        else:
            shown = words[value]
        return f"{words[name]:<20}< {shown:^7} >"

    def step(self, state, grid, settings, reached):
        """React to one tick of input. Returns the name of a line that was used, or None."""
        names = self.lines(reached)
        self.chosen = min(self.chosen, len(names) - 1)
        keys = state.keys_pressed
        if "escape" in keys:
            return {"title": None, "pause": "resume", "settings": "back"}[self.screen]
        down = bool(keys & {"down", "s"}) - bool(keys & {"up", "w"})
        self.chosen = (self.chosen + down) % len(names)
        over = self.under(state.cursor, names, grid)
        self.age += 1
        moved = self.age > SETTLE and state.cursor != self.cursor
        if moved and over is not None:
            self.chosen = over
        self.cursor = state.cursor
        name = names[self.chosen]
        way = bool(keys & {"right", "d"}) - bool(keys & {"left", "a"})
        if name in CHOICES and way:
            settings.change(name, way)
            return name
        clicks = [p for p in state.pressed if p[0] == "left"]
        hit = self.under(clicks[-1][1:], names, grid) if clicks else None
        if hit is not None:
            self.chosen, name = hit, names[hit]
        if hit is None and not keys & {"enter", "return", "space"}:
            return None
        if name in CHOICES:
            settings.change(name, 1, around=True)
        return name

    def under(self, cursor, names, grid):
        """Index of the line under a place, or None. Its neighborhood counts, too."""
        if cursor is None:
            return None
        x, y = cursor
        rows = self.rows(len(names), grid)
        step = rows[1] - rows[0]
        i = int(((y + 1.0) / 2.0 * grid.rows - rows[0]) / step + 0.25 * (step - 1))
        inside = abs(x) < 24 * grid.dx and (y + 1.0) / 2.0 * grid.rows >= rows[0] - 0.5
        return i if inside and 0 <= i < len(names) else None
