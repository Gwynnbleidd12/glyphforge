"""The window and the main loop."""

from __future__ import annotations

import json
import threading
import traceback
from datetime import datetime
from pathlib import Path
from time import perf_counter, sleep

import moderngl
import moderngl_window

from glyphforge.audio.director import Director
from glyphforge.audio.mixer import Mixer
from glyphforge.audio.output import Output
from glyphforge.core.config import DEFAULT_CELL, TICK_RATE
from glyphforge.core.frame import Frame, Shading
from glyphforge.core.grid import Viewport, fit
from glyphforge.core.profiling import Profiler
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.gpu.renderer import GlyphRenderer, Layer
from glyphforge.input.live import LiveInput
from glyphforge.input.replay import ReplayInput
from glyphforge.input.state import InputSource
from glyphforge.record.recording import Recorder, Recording
from glyphforge.runtime import overlay
from glyphforge.runtime.memory import Memory
from glyphforge.runtime.pacing import Pacer
from glyphforge.runtime.pointer import pointer
from glyphforge.runtime.reload import SceneWatcher, build, reload
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene.loader import SceneLoadError, load_scene_class
from glyphforge.scene.scene import Scene
from glyphforge.ui import Layout, Panels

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
    """Plays one scene file in a window until it is closed.

    With ``fixed`` the picture always has exactly ``size`` pixels and the window shows it
    smaller or bigger; otherwise the picture follows the window. With ``replay`` the input
    comes from a recording, which also decides everything about the picture.
    """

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
        fixed: bool = False,
        layout: str = "scene",
        handle: str = "",
        replay: Recording | None = None,
    ) -> None:
        self.replay = replay
        if replay is not None:
            path, size, cell, seed = replay.scene_path, replay.size, replay.cell, replay.seed
            layout, handle, fixed = replay.layout, replay.handle, True
            reduced_flashing = replay.reduced_flashing
        self.canvas = size if fixed else None
        self.layout = Layout(layout)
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
        self._divide()
        self.atlas = GlyphAtlas(self._cell, font=scene_class.font)
        self.renderer = GlyphRenderer(self.window.ctx, self.atlas)

        self.show_help = False
        self.show_debug = False
        self.measuring = False  # time every GPU pass, also without the overlay
        self.paused = False
        self.error: str | None = None  # last reload error, or why the scene stopped
        self.crashed = False
        self.recorder: Recorder | None = None
        self.captured = False  # the mouse belongs to the scene
        self._steps = 0
        self._quit = False
        self._notice = ("F1 help", perf_counter() + _NOTICE_SECONDS)
        self._debug_lines: list[str] = []
        self._debug_due = 0.0
        self._overlay_view = self.outer
        self._overlay_atlas: GlyphAtlas | None = None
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
        self._let_go = False  # the scene was told to open its menu and has not done so yet
        self.paused = self._needs_click()  # a game starts with a click
        if self._wants_mouse() and scene_class.has_menu:
            self._open_menu()  # it remembers being played; do not grab the mouse at once
        self._apply_cursor()
        self.mixer = Mixer(self.simulation.seed, volume)
        self.director = Director(self.mixer)
        self.director.attach(self.simulation)
        self.sound = Output(self.mixer) if audio else None
        if self.sound and self.sound.problem:
            print(f"silent: {self.sound.problem}", flush=True)
        self.panels = Panels(self.path, self.regions, handle)
        self.panels.attach(self.simulation)
        self._frame = self._compose()
        if scene_class.flashing and not reduced_flashing:
            self._say("This scene flashes. Close it and add --reduced-flashing to soften it.", 6.0)
        self.watcher = SceneWatcher(self.path)
        self._connect_events()

    def _first_build(self, scene_class: type[Scene]) -> tuple[Simulation, object]:
        def start(state: dict | None) -> tuple[Simulation, object]:
            return self._build(scene_class, state)

        if self.replay is not None:
            return start(self.replay.state)
        state = self.memory.load() if scene_class.remembers else None
        if state is None:
            return start(None)
        try:
            return start(state)
        except SceneLoadError:
            result = start(None)  # if this fails too, the memory is not to blame
            self.memory.set_aside("the scene could not use its memory")
            return result

    def _build(
        self, scene_class: type[Scene], state: dict | None, source: InputSource | None = None
    ) -> tuple[Simulation, object]:
        if self.replay is not None:
            source = ReplayInput(self.replay)
        simulation, composer = build(
            scene_class,
            self.viewport.grid(),
            source or self.input,
            self.atlas,
            self.seed,
            state,
            self.reduced_flashing,
        )
        if self.replay is not None:
            simulation.limit = self.replay.ticks
        self._compile(simulation.scene)
        return simulation, composer

    def _compile(self, scene: Scene) -> None:
        """Compile the scene's shaders now: the first time takes seconds, and a mistake in
        them must not replace a scene that works."""
        if scene.land is None:
            return
        try:
            self.renderer.landscape.prepare(scene.land)
        except (moderngl.Error, ValueError, KeyError) as error:
            raise SceneLoadError(f"shaders: {error}") from error

    # -- main loop ---------------------------------------------------------------------

    def run(self, seconds: float | None = None) -> None:
        """Run until the window closes, or for ``seconds`` when given."""
        self.watcher.start()
        self.measuring = seconds is not None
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
            self._stop_recording()
            self.capture(False)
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
            if self.simulation.scene.done and self.replay is None:
                self._quit = True
        if perf_counter() >= self._memory_due:
            self._memory_due = perf_counter() + _MEMORY_PERIOD
            self._remember()
        self.director.follow(silent=self.paused or self.crashed)
        if self.simulation.scene.land is not None:
            timed = self.show_debug or self.measuring
            self.renderer.landscape.timer.report = self.profiler.add if timed else None
        with self.profiler.stage("gpu"):
            self._draw()
        if self._shot_wanted:
            self._shot_wanted = False
            self._save_screenshot()
        with self.profiler.stage("swap"):
            self.window.swap_buffers()  # also delivers window events
            if not self._pacer.wait():
                self._apply_vsync()

    def _draw(self) -> None:
        simulation, renderer = self.simulation, self.renderer
        alpha = 1.0 if self.paused else simulation.alpha
        renderer.draw(
            self._frame,
            self.viewport,
            simulation.scene.fx,
            tick=simulation.tick_count,
            reduced=self.reduced_flashing,
            layers=self.panels.layers(self._frame, alpha),
            pointer=pointer(simulation, self.viewport) if self.replay else None,
        )
        overlay = self._overlay()
        size = self.window.buffer_size
        if overlay is not None and self.canvas is None:
            renderer.stamp(Layer(overlay, self._overlay_view, self._overlay_atlas), renderer.fbo)
        renderer.present(self.window.fbo, size)
        if overlay is not None and self.canvas is not None:  # not part of the fixed picture
            layer = Layer(overlay, self._overlay_view, self._overlay_atlas)
            renderer.stamp(layer, self.window.fbo)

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
                    if self.replay and simulation.tick_count >= self.replay.ticks:
                        self.paused = True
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
        if not scene.remembers or self.crashed or self.replay is not None:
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
        self._stop_recording()  # one recording, one version of the code
        try:
            if self.replay is not None:
                result = self._build(load_scene_class(self.path), self.replay.state)
            else:
                result = reload(
                    self.path, self.simulation, self.atlas, self.seed, self.reduced_flashing
                )
                self._compile(result[0].scene)
        except SceneLoadError as error:
            self._show_error(str(error))
            return
        self._replace(result)
        self._say("reloaded")

    def _restart(self) -> None:
        self._stop_recording()
        old = self.simulation
        try:
            state = None
            if self.replay is not None:
                state = self.replay.state
            elif old.scene.remembers:
                state = self.memory.load() if self.crashed else old.scene.save_state()
            result = self._build(type(old.scene), state)
        except SceneLoadError as error:
            self._show_error(str(error))
            return
        self._replace(result)
        self._say("restarted")

    def _replace(self, result: tuple[Simulation, object]) -> None:
        self.simulation, self.composer = result
        self.director.attach(self.simulation)
        self.panels.attach(self.simulation)
        self.error, self.crashed = None, False
        if self.replay is not None:
            self.paused = False
        self._apply_cursor()

    # -- recording ---------------------------------------------------------------------

    def _start_recording(self) -> None:
        """Start the scene again from a saved state, so that the file holds everything."""
        scene = self.simulation.scene
        if self.crashed:
            self._say("the scene has stopped; nothing to record")
            return
        note = "REC  the scene starts over and keeps what it saved"
        try:
            # What comes back from JSON is what a replay will start from.
            state = json.loads(json.dumps(scene.save_state(), allow_nan=False))
        except (TypeError, ValueError):
            state = None
        except Exception:
            self._show_error(traceback.format_exc())
            return
        if state is None:
            note = "REC  the scene starts from the beginning"
        name = self.path.parent.name if (self.path.parent / "__init__.py").is_file() else None
        recording = Recording.begin(
            self.path,
            seed=self.simulation.seed,
            size=self.canvas or (self.outer.width, self.outer.height),
            cell=self._cell,
            grid=self.simulation.grid.shape,
            state=state,
            layout=self.layout.name,
            handle=self.panels.hud.handle,
            reduced_flashing=self.reduced_flashing,
        )
        stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
        path = self.out_dir / f"{name or self.path.stem}-{stamp}.gfrec"
        self.input.discard_pending()
        recorder = Recorder(self.input, recording, path)
        try:
            result = self._build(type(scene), state, recorder)
        except SceneLoadError as error:
            recorder.close()
            path.unlink(missing_ok=True)  # only a header
            self._show_error(str(error))
            return
        self._replace(result)
        self.recorder = recorder
        self.paused = self._needs_click() and not self.captured
        self._say(note, 3.5)

    def _stop_recording(self) -> None:
        recorder, self.recorder = self.recorder, None
        if recorder is None:
            return
        if self.crashed:  # the tick that failed would fail again
            recorder.ticks = max(0, recorder.ticks - 1)
        recorder.close()
        self.simulation.source = self.input
        if recorder.problem:
            self._show_error(f"recording failed: {recorder.problem}")
            return
        seconds = recorder.ticks / TICK_RATE
        print(f"recorded {seconds:.1f} s\n  glyphforge export {recorder.path}", flush=True)
        self._say(f"saved {recorder.path.name}  {seconds:.1f} s", 5.0)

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
        chosen = self._fixed_cell or scene.cell
        if chosen is not None:
            return chosen
        return DEFAULT_CELL if self.canvas is not None else self._readable_cell()

    def _readable_cell(self) -> tuple[int, int]:
        scale = max(1.0, float(self.window._window.scale))
        return round(DEFAULT_CELL[0] * scale), round(DEFAULT_CELL[1] * scale)

    def _divide(self) -> None:
        """Work out where everything goes, from the size of the picture and of the cells."""
        self.outer = Viewport(*(self.canvas or self.window.buffer_size), self._cell)
        self.regions = self.layout.split(self.outer)
        self.viewport = self.regions.scene

    def _sync_viewport(self) -> None:
        scene = self.simulation.scene
        cell = self._wanted_cell(scene)
        before = self.outer
        if cell != self._cell or scene.font != self.atlas.font:
            self._cell = cell
            self.atlas = GlyphAtlas(cell, font=scene.font)
            self.renderer.set_atlas(self.atlas)
            self.composer.atlas = self.atlas
        self._divide()
        if self.outer == before:
            return
        self._stop_recording()  # a recording has one size
        self.panels.set_regions(self.regions)
        old_grid = self.simulation.grid
        grid = self.viewport.grid()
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
        if self.captured:
            if self._wants_mouse() and not self.crashed:
                return  # it is hidden and held
            self.capture(False)
        elif not self._wants_mouse():
            self._let_go = False
        elif not (self._needs_click() or self._let_go or self.paused or self.crashed):
            self.capture(True)
            return
        visible = self.simulation.scene.cursor != "scene"
        if self.window.cursor != visible:
            self.window.cursor = visible

    def _wants_mouse(self) -> bool:
        return self.simulation.scene.cursor == "captured" and self.replay is None

    def _needs_click(self) -> bool:
        """A scene without a menu waits for a click before it gets the mouse."""
        return self._wants_mouse() and not self.simulation.scene.has_menu

    def _open_menu(self) -> None:
        """Take the mouse back and tell the scene with an Esc of its own."""
        self._let_go = self._wants_mouse()
        self.paused = False
        self.capture(False)
        self.input.key_down("escape")
        self.input.key_up("escape")

    def capture(self, on: bool) -> None:
        """Give the mouse to the scene and run, or take it back and pause.

        A scene with a menu goes on running; it shows the menu.
        """
        if on == self.captured:
            return
        self.captured = on
        self.window.mouse_exclusivity = on
        self.input.release_all()
        if on:
            self.input.discard_pending()
            self.input.move(0.0, 0.0)  # a captured mouse has no place, only motion
        if self._needs_click():
            self.paused = not on

    # -- overlays ----------------------------------------------------------------------

    def _overlay(self) -> Frame | None:
        if self.canvas is None:
            view, atlas = self.outer, self.atlas
        else:  # the picture may be shown much smaller; engine text must stay readable
            view, atlas = Viewport(*self.window.buffer_size, self._readable_cell()), self.atlas
            if atlas.cell != view.cell:
                atlas = self._overlay_atlas
            if atlas is None or atlas.cell != view.cell:
                atlas = GlyphAtlas(view.cell)
        self._overlay_view, self._overlay_atlas = view, atlas
        blank = frame = Frame.clear(view.rows, view.cols, overlay.PANEL)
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
        elif self.replay and self.simulation.tick_count >= self.replay.ticks:
            frame = overlay.draw_panel(frame, atlas, ["END OF REPLAY  F5 again"], -2, 2)
        elif self._wants_mouse() and not self.captured and self.paused:
            line = "CLICK to play  Esc close"
            frame = overlay.draw_panel(frame, atlas, [line], -2, 2)
        elif self.paused:
            frame = overlay.draw_panel(frame, atlas, ["PAUSED  F3 resume  F4 step"], -2, 2)
        elif now < self._notice[1]:
            frame = overlay.draw_panel(frame, atlas, [self._notice[0]], -2, 2)
        if self.recorder is not None:
            seconds = self.recorder.ticks // TICK_RATE
            line = f"REC {seconds // 60}:{seconds % 60:02d}  F9 stop"
            frame = overlay.draw_panel(frame, atlas, [line], 1, 2, overlay.ERROR)
        return None if frame is blank else frame

    def _describe(self) -> list[str]:
        simulation, gestures = self.simulation, self.simulation.gestures
        grid = simulation.grid
        lines = self.profiler.report()
        lines += [
            "",
            f"grid {grid.cols}x{grid.rows}  cell {self._cell[0]}x{self._cell[1]}"
            f"  picture {self.outer.width}x{self.outer.height}",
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

        def on_move(x: float, y: float, dx: float, dy: float) -> None:
            if self.captured:
                self.input.turn(dx, dy)
            elif self._over_scene(x, y) or self.input.holding:
                self.input.move(*self._to_scene(x, y))
            else:
                self.input.leave()  # over the code or a black bar

        def on_press(x: float, y: float, button: int) -> None:
            if self.captured:
                self.input.press(_BUTTONS[button], 0.0, 0.0)
                return
            if self._wants_mouse():
                self.capture(True)  # this click is not for the scene
                self.paused = False
                return
            if not self._over_scene(x, y):
                return
            self.input.press(_BUTTONS[button], *self._to_scene(x, y))

        def on_release(x: float, y: float, button: int) -> None:
            if self.captured:
                self.input.release(_BUTTONS[button], 0.0, 0.0)
                return
            self.input.release(_BUTTONS[button], *self._to_scene(x, y))
            if not self._over_scene(x, y):
                self.input.leave()

        window.key_event_func = on_key
        window.mouse_position_event_func = on_move
        window.mouse_drag_event_func = on_move
        window.mouse_press_event_func = on_press
        window.mouse_release_event_func = on_release
        window.mouse_scroll_event_func = lambda _dx, dy: self.input.scroll(dy)
        # moderngl-window has no hooks for these two.
        window._window.push_handlers(
            on_mouse_leave=lambda _x, _y: self.captured or self.input.leave(),
            on_deactivate=self._lose_focus,
        )

    def _lose_focus(self) -> None:
        self.input.release_all()
        if self.captured and self.simulation.scene.has_menu:
            self._open_menu()
        self.capture(False)

    def _to_scene(self, x: float, y: float) -> tuple[float, float]:
        return self.viewport.to_scene(*self._to_picture(x, y))

    def _over_scene(self, x: float, y: float) -> bool:
        """The margin around a picture that fills the window counts as scene."""
        if self.layout.name == "scene" and self.canvas is None:
            return 0 <= x < self.window.width and 0 <= y < self.window.height
        return self.viewport.contains(*self._to_picture(x, y))

    def _to_picture(self, x: float, y: float) -> tuple[float, float]:
        """Window coordinates to pixels of the picture, which may be shown smaller."""
        ratio, size = self.window.pixel_ratio, (self.outer.width, self.outer.height)
        area = fit(size, self.window.buffer_size)
        k = size[0] / area.w, size[1] / area.h
        return (x * ratio - area.x) * k[0], (y * ratio - area.y) * k[1]

    def on_engine_key(self, name: str) -> None:
        """React to an F-key or Esc. Scenes never see these."""
        if name == "escape":
            if self.simulation.scene.has_menu and self.replay is None and not self.crashed:
                self._open_menu()
            elif self.captured:
                self.capture(False)
            else:
                self._quit = True
        elif name == "f1":
            self.show_help = not self.show_help
        elif name == "f2":
            self.show_debug = not self.show_debug
            self._debug_due = 0.0
        elif name == "f3" and self._wants_mouse():
            self.paused = self.captured
            self.capture(not self.captured)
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
            if self.replay is not None:
                self._say("this is a recording already")
            elif self.recorder is not None:
                self._stop_recording()
            else:
                self._start_recording()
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
