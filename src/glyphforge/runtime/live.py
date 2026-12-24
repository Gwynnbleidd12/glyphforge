"""The window and the main loop."""

from __future__ import annotations

import threading
import traceback
from datetime import datetime
from pathlib import Path
from time import perf_counter, sleep

import moderngl_window

from glyphforge.audio.director import Director
from glyphforge.audio.mixer import Mixer
from glyphforge.audio.output import Output
from glyphforge.core.config import DEFAULT_CELL
from glyphforge.core.frame import Frame, Shading
from glyphforge.core.grid import Viewport
from glyphforge.core.profiling import Profiler
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.gpu.renderer import GlyphRenderer
from glyphforge.input.live import LiveInput
from glyphforge.runtime import overlay
from glyphforge.runtime.memory import Memory
from glyphforge.runtime.pacing import Pacer
from glyphforge.runtime.reload import SceneWatcher, build, reload
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene.loader import SceneLoadError, load_scene_class
from glyphforge.scene.scene import Scene

_BUTTONS = {1: "left", 2: "right", 3: "middle"}
_SCREEN_SHARE = 0.94  # leave room for the title bar and the taskbar
_OVERLAY_PERIOD = 0.25  # seconds between refreshes of the numbers
_NOTICE_SECONDS = 2.5
_MEMORY_PERIOD = 10.0  # seconds between background saves


def key_names(keys: type) -> dict[int, str]:
    """Window key code -> scene key name: "a", "1", "space", "left", "f3"..."""
    names = {}
    for name in dir(keys):
        code = getattr(keys, name)
        if name.isupper() and isinstance(code, int) and not name.startswith("ACTION"):
            names[code] = name.lower().removeprefix("number_")
    return names


class LiveApp:
    """Plays one scene file in a window until it is closed."""

    def __init__(
        self,
        path: Path,
        size: tuple[int, int] = (1600, 900),
        cell: tuple[int, int] | None = None,
        seed: int | None = None,
        vsync: bool = True,
        reduced_flashing: bool = False,
        out_dir: Path = Path("out"),
        forget: bool = False,
        audio: bool = True,
        volume: float = 0.7,
    ) -> None:
        self.path = Path(path).resolve()
        self.seed = seed
        self.reduced_flashing = reduced_flashing
        self.out_dir = out_dir
        self.profiler = Profiler()
        self.input = LiveInput()
        scene_class = load_scene_class(self.path)  # fail before opening a window

        window_class = moderngl_window.get_local_window_cls("pyglet")
        self.window = window_class(
            title=f"glyphforge - {self.path.stem}",
            size=self._fit_to_screen(size),
            gl_version=(3, 3),
            vsync=vsync,
            resizable=True,
        )
        self._pacer = Pacer(vsync)
        self._apply_vsync()
        self._fixed_cell = cell
        self._cell = self._wanted_cell(scene_class)
        self.viewport = Viewport(*self.window.buffer_size, self._cell)
        self.atlas = GlyphAtlas(self._cell, font=scene_class.font)
        self.renderer = GlyphRenderer(self.window.ctx, self.atlas)

        self.show_help = False
        self.show_debug = False
        self.paused = False
        self.error: str | None = None  # last reload error, or why the scene stopped
        self.crashed = False
        self._steps = 0
        self._quit = False
        self._notice = ("F1 help", perf_counter() + _NOTICE_SECONDS)
        self._debug_lines: list[str] = []
        self._debug_due = 0.0
        self._shot_wanted = False

        self.memory = Memory(self.path)
        self._memory_due = perf_counter() + _MEMORY_PERIOD
        if forget and self.memory.forget():
            print("memory deleted", flush=True)
        try:
            self.simulation, self.composer = self._first_build(scene_class)
        except SceneLoadError:
            self.window.close()
            raise
        self._apply_cursor()
        self.mixer = Mixer(self.simulation.seed, volume)
        self.director = Director(self.mixer)
        self.director.attach(self.simulation)
        self.sound = Output(self.mixer) if audio else None
        if self.sound and self.sound.problem:
            print(f"silent: {self.sound.problem}", flush=True)
        self._frame = self._compose()
        if scene_class.flashing and not reduced_flashing:
            self._say("This scene flashes. Close it and add --reduced-flashing to soften it.", 6.0)
        self.watcher = SceneWatcher(self.path)
        self._connect_events()

    def _first_build(self, scene_class: type[Scene]) -> tuple[Simulation, object]:
        def start(state: dict | None) -> tuple[Simulation, object]:
            return build(
                scene_class,
                self.viewport.grid(),
                self.input,
                self.atlas,
                self.seed,
                state,
                self.reduced_flashing,
            )

        state = self.memory.load() if scene_class.remembers else None
        if state is None:
            return start(None)
        try:
            return start(state)
        except SceneLoadError:
            result = start(None)  # if this fails too, the memory is not to blame
            self.memory.set_aside("the scene could not use its memory")
            return result

    # -- main loop ---------------------------------------------------------------------

    def run(self, seconds: float | None = None) -> None:
        """Run until the window closes, or for ``seconds`` when given."""
        self.watcher.start()
        start = last = perf_counter()
        try:
            while not (self._quit or self.window.is_closing):
                now = perf_counter()
                elapsed, last = now - last, now
                if seconds is not None and now - start >= seconds:
                    break
                if 0 in self.window.buffer_size or not self.window.visible:
                    sleep(0.02)  # minimized
                    self.window._window.dispatch_events()
                    continue
                self.profiler.add("frame", elapsed)
                self._frame_step(elapsed)
        finally:
            if self.sound:
                self.sound.close()
            self._remember(wait=True)
            self.watcher.stop()
            self.renderer.release()
            self.window.close()

    def _frame_step(self, elapsed: float) -> None:
        self._sync_viewport()
        if self.watcher.changed():
            self._reload()
        if not self.crashed:
            self._simulate_and_draw_cells(elapsed)
            self._apply_cursor()
        if perf_counter() >= self._memory_due:
            self._memory_due = perf_counter() + _MEMORY_PERIOD
            self._remember()
        self.director.follow(silent=self.paused or self.crashed)
        with self.profiler.stage("gpu"):
            fbo = self.renderer.draw(
                self._frame,
                self.viewport,
                self.simulation.scene.fx,
                self._overlay(),
                self.simulation.tick_count,
                self.reduced_flashing,
            )
            ctx = self.window.ctx
            ctx.copy_framebuffer(self.window.fbo, fbo)
        if self._shot_wanted:
            self._shot_wanted = False
            self._save_screenshot()
        with self.profiler.stage("swap"):
            self.window.swap_buffers()  # also delivers window events
            if not self._pacer.wait():
                self._apply_vsync()

    def _simulate_and_draw_cells(self, elapsed: float) -> None:
        simulation = self.simulation
        try:
            with self.profiler.stage("update"):
                if self.paused:
                    for _ in range(self._steps):
                        simulation.tick()
                    self._steps = 0
                else:
                    simulation.advance(elapsed)
            with self.profiler.stage("render"):
                alpha = 1.0 if self.paused else simulation.alpha
                shading = simulation.render(alpha)
            with self.profiler.stage("map"):
                self._frame = self._compose(shading, alpha)
        except Exception:
            self.crashed = True
            self._show_error(traceback.format_exc())

    def _compose(self, shading: Shading | None = None, alpha: float = 1.0) -> Frame:
        simulation = self.simulation
        shading = shading or simulation.render(alpha)
        return self.composer.compose(
            shading, simulation.scene.fx, simulation.clock, simulation.render_time(alpha)
        )

    # -- memory ------------------------------------------------------------------------

    def _remember(self, wait: bool = False) -> None:
        """Save what the scene wants to keep. A stopped scene keeps its last good memory."""
        scene = self.simulation.scene
        if not scene.remembers or self.crashed:
            return
        try:
            state = scene.save_state()
            if state is not None:
                self.memory.save(state, wait)
        except Exception as error:  # a bug in the scene must not stop the loop or the exit
            self.memory.problem = f"cannot save: {error}"
        if self.memory.problem:
            message, self.memory.problem = self.memory.problem, None
            print(f"memory: {message}", flush=True)
            self._say(f"memory: {message}", 6.0)

    # -- scene lifecycle ---------------------------------------------------------------

    def _reload(self) -> None:
        try:
            result = reload(
                self.path, self.simulation, self.atlas, self.seed, self.reduced_flashing
            )
        except SceneLoadError as error:
            self._show_error(str(error))
            return
        self._replace(result)
        self._say("reloaded")

    def _restart(self) -> None:
        old = self.simulation
        try:
            state = None
            if old.scene.remembers:
                state = self.memory.load() if self.crashed else old.scene.save_state()
            result = build(
                type(old.scene),
                old.grid,
                self.input,
                self.atlas,
                self.seed,
                state,
                self.reduced_flashing,
            )
        except SceneLoadError as error:
            self._show_error(str(error))
            return
        self._replace(result)
        self._say("restarted")

    def _replace(self, result: tuple[Simulation, object]) -> None:
        self.simulation, self.composer = result
        self.director.attach(self.simulation)
        self.error, self.crashed = None, False
        self._apply_cursor()

    def _show_error(self, message: str) -> None:
        self.error = message
        print(message, flush=True)

    def _say(self, text: str, seconds: float = _NOTICE_SECONDS) -> None:
        self._notice = (text, perf_counter() + seconds)

    # -- size, DPI, cursor -------------------------------------------------------------

    def _fit_to_screen(self, size: tuple[int, int]) -> tuple[int, int]:
        import pyglet

        screen = pyglet.display.get_display().get_default_screen()
        k = min(1.0, _SCREEN_SHARE * min(screen.width / size[0], screen.height / size[1]))
        return round(size[0] * k), round(size[1] * k)

    def _wanted_cell(self, scene: Scene | type[Scene]) -> tuple[int, int]:
        """``--cell``, else the scene's, else 8x16 scaled to the monitor's DPI."""
        fixed = self._fixed_cell or scene.cell
        if fixed is not None:
            return fixed
        scale = max(1.0, float(self.window._window.scale))
        return round(DEFAULT_CELL[0] * scale), round(DEFAULT_CELL[1] * scale)

    def _sync_viewport(self) -> None:
        scene = self.simulation.scene
        cell = self._wanted_cell(scene)
        viewport = Viewport(*self.window.buffer_size, cell)
        if cell != self._cell or scene.font != self.atlas.font:
            self._cell = cell
            self.atlas = GlyphAtlas(cell, font=scene.font)
            self.renderer.set_atlas(self.atlas)
            self.composer.atlas = self.atlas
        if viewport == self.viewport:
            return
        old_grid = self.simulation.grid
        self.viewport = viewport
        grid = viewport.grid()
        if grid.shape != old_grid.shape or grid.aspect != old_grid.aspect:
            try:
                self.simulation.resize(grid)
                if self.crashed:
                    return
                self._frame = self._compose()
            except Exception:
                self.crashed = True
                self._show_error(traceback.format_exc())

    def _apply_vsync(self) -> None:
        # pyglet turns vsync off for windowed mode on Windows 8+ and puts nothing in its place,
        # so the loop would run at hundreds of fps. Ask the driver directly.
        driver = self._pacer.choose(bool(self.window.fullscreen))
        self.window._window.context.set_vsync(driver)

    def _apply_cursor(self) -> None:
        """Show or hide the system cursor. A scene may change its mind while it runs."""
        visible = self.simulation.scene.cursor != "scene"
        if self.window.cursor != visible:
            self.window.cursor = visible

    # -- overlays ----------------------------------------------------------------------

    def _overlay(self) -> Frame | None:
        blank = frame = Frame.clear(*self._frame.shape, overlay.PANEL)
        atlas = self.atlas
        now = perf_counter()
        if self.show_debug:
            if now >= self._debug_due:
                self._debug_due = now + _OVERLAY_PERIOD
                self._debug_lines = self._describe()
            frame = overlay.draw_panel(frame, atlas, self._debug_lines, 1, 2)
        if self.show_help:
            col = max(0, frame.shape[1] - 42)
            frame = overlay.draw_panel(frame, atlas, overlay.HELP, 1, col)
        if self.error:
            head = (
                "SCENE STOPPED - fix and save, or F5"
                if self.crashed
                else ("RELOAD FAILED - the previous version keeps running")
            )
            lines = [head, "", *overlay.error_lines(self.error, frame.shape[1] - 4)]
            frame = overlay.draw_panel(frame, atlas, lines, -2, 2, overlay.ERROR)
        elif self.paused:
            frame = overlay.draw_panel(frame, atlas, ["PAUSED  F3 resume  F4 step"], -2, 2)
        elif now < self._notice[1]:
            frame = overlay.draw_panel(frame, atlas, [self._notice[0]], -2, 2)
        return None if frame is blank else frame

    def _describe(self) -> list[str]:
        simulation, gestures = self.simulation, self.simulation.gestures
        grid = simulation.grid
        lines = self.profiler.report()
        lines += [
            "",
            f"grid {grid.cols}x{grid.rows}  cell {self._cell[0]}x{self._cell[1]}"
            f"  window {self.viewport.width}x{self.viewport.height}",
            f"tick {simulation.tick_count}  seed {simulation.seed}",
            f"velocity {gestures.velocity[0]:+6.2f} {gestures.velocity[1]:+6.2f}"
            f"  speed {gestures.speed:5.2f}",
        ]
        for event in simulation.events[-3:]:
            data = " ".join(f"{k}={_short(v)}" for k, v in event.data.items())
            lines.append(f"{event.tick:>6} {event.name} {data}")
        try:
            debug = simulation.scene.debug()
        except Exception as error:
            debug = {"debug()": repr(error)}
        if debug:
            lines.append("")
            lines += [f"{key} = {_short(value)}" for key, value in debug.items()]
        return lines

    def _save_screenshot(self) -> None:
        image = self.renderer.read()
        path = self.out_dir / f"{self.path.stem}-{datetime.now():%Y%m%d-%H%M%S-%f}.png"

        def write() -> None:  # PNG compression is slow; keep it off the main loop
            path.parent.mkdir(parents=True, exist_ok=True)
            image.save(path)
            print(f"saved {path}", flush=True)

        threading.Thread(target=write).start()
        self._say(f"saved {path.name}")

    # -- window events -----------------------------------------------------------------

    def _connect_events(self) -> None:
        window = self.window
        window.exit_key = None  # handled below, together with the other engine keys
        window.fullscreen_key = None
        names = key_names(window.keys)
        press, release = window.keys.ACTION_PRESS, window.keys.ACTION_RELEASE

        def on_key(code: int, action: object, _modifiers: object) -> None:
            name = names.get(code)
            if name is None:
                return
            if name == "escape" or (name[0] == "f" and name[1:].isdigit()):
                if action == press:
                    self.on_engine_key(name)
            elif action == press:
                self.input.key_down(name)
            elif action == release:
                self.input.key_up(name)

        def on_move(x: float, y: float, _dx: float, _dy: float) -> None:
            self.input.move(*self._to_scene(x, y))

        def on_press(x: float, y: float, button: int) -> None:
            self.input.press(_BUTTONS[button], *self._to_scene(x, y))

        def on_release(x: float, y: float, button: int) -> None:
            self.input.release(_BUTTONS[button], *self._to_scene(x, y))
            if not (0 <= x < window.width and 0 <= y < window.height):
                self.input.leave()

        window.key_event_func = on_key
        window.mouse_position_event_func = on_move
        window.mouse_drag_event_func = on_move
        window.mouse_press_event_func = on_press
        window.mouse_release_event_func = on_release
        window.mouse_scroll_event_func = lambda _dx, dy: self.input.scroll(dy)
        # moderngl-window has no hooks for these two.
        window._window.push_handlers(
            on_mouse_leave=lambda _x, _y: self.input.leave(),
            on_deactivate=self.input.release_all,
        )

    def _to_scene(self, x: float, y: float) -> tuple[float, float]:
        ratio = self.window.pixel_ratio
        return self.viewport.to_scene(x * ratio, y * ratio)

    def on_engine_key(self, name: str) -> None:
        """React to an F-key or Esc. Scenes never see these."""
        if name == "escape":
            self._quit = True
        elif name == "f1":
            self.show_help = not self.show_help
        elif name == "f2":
            self.show_debug = not self.show_debug
            self._debug_due = 0.0
        elif name == "f3":
            self.paused = not self.paused
            if not self.paused:
                self.input.discard_pending()
        elif name == "f4":
            self.paused = True
            self._steps += 1
        elif name == "f5":
            self._restart()
        elif name == "f9":
            self._say("recording arrives in v0.5")
        elif name == "f10":
            self.mixer.muted = not self.mixer.muted
            silent = not (self.sound and self.sound.active)
            self._say("no sound" if silent else "muted" if self.mixer.muted else "sound on")
        elif name == "f11":
            self.window.fullscreen = not self.window.fullscreen
            self._apply_vsync()
        elif name == "f12":
            self._shot_wanted = True


def _short(value: object) -> str:
    if isinstance(value, float):
        return f"{value:.3f}"
    if isinstance(value, tuple):
        return "(" + ", ".join(_short(v) for v in value) + ")"
    return str(value)
