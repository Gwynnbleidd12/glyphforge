"""Every gesture with a script that must trigger it and one that must not."""

import math

import pytest

from glyphforge.core.config import DT
from glyphforge.input.gestures import Gestures
from glyphforge.input.script import ScriptInput


def play(script, extra=0.1):
    """Gesture snapshots, one dict per tick."""
    gestures, out = Gestures(), []
    for tick in range(1, round((script.seconds + extra) / DT) + 1):
        gestures.update(script.take(tick), DT)
        out.append({k: v for k, v in vars(gestures).items() if not k.startswith("_")})
    return out


def peak(ticks, name):
    return max(t[name] for t in ticks)


def test_poke_once_per_click():
    ticks = play(ScriptInput().move((0.1, 0.2)).poke().wait(0.2).poke())
    pokes = [p for t in ticks for p in t["pokes"]]
    assert [p.pos for p in pokes] == [(0.1, 0.2)] * 2
    assert not any(t["pokes"] for t in play(ScriptInput().move((0, 0)).move((1, 0))))


def test_hold_needs_time():
    ticks = play(ScriptInput().move((0.3, 0.0)).hold(1.0))
    holds = [t["hold"] for t in ticks if t["hold"]]
    assert holds[-1].duration == pytest.approx(1.0, abs=2 * DT)
    assert holds[-1].pos == (0.3, 0.0)
    assert not any(t["hold"] for t in play(ScriptInput().move((0, 0)).poke()))


def test_hold_turns_into_drag():
    script = ScriptInput().move((0.0, 0.0)).drag((0.0, 0.0), 0.5)
    script.drag((0.6, 0.0), 0.5)
    ticks = play(script)
    assert any(t["hold"] for t in ticks)
    assert not any(t["hold"] and t["drag"] for t in ticks)


def test_drag_reports_start_deltas_and_end_once():
    ticks = play(ScriptInput().move((-0.5, 0.1)).drag((0.5, -0.3), 0.4))
    drags = [t["drag"] for t in ticks if t["drag"]]
    assert [d.just_started for d in drags] == [True] + [False] * (len(drags) - 1)
    assert [d.just_ended for d in drags] == [False] * (len(drags) - 1) + [True]
    assert all(d.start == (-0.5, 0.1) for d in drags)
    assert sum(d.delta[0] for d in drags) == pytest.approx(1.0)
    assert sum(d.delta[1] for d in drags) == pytest.approx(-0.4)
    assert drags[-1].pos == pytest.approx((0.5, -0.3))


def test_trembling_while_pressed_or_moving_unpressed_is_not_a_drag():
    tremble = ScriptInput().move((0, 0)).drag((0.02, 0.01), 0.4)
    assert not any(t["drag"] for t in play(tremble))
    assert not any(t["drag"] for t in play(ScriptInput().move((0, 0)).move((1, 0), 0.4)))


def test_shake_yes():
    assert peak(play(ScriptInput().move((0, 0)).shake(1.0)), "shake") > 0.9
    ticks = play(ScriptInput().move((0, 0)).shake(1.0).wait(1.5))
    assert ticks[-1]["shake"] == 0.0


def test_shake_no():
    slow = ScriptInput().move((0, 0)).shake(3.0, amplitude=0.2, freq=0.8)
    assert peak(play(slow), "shake") == 0.0
    one_way = ScriptInput().move((-1.5, 0)).move((1.5, 0), 0.3)
    assert peak(play(one_way), "shake") == 0.0
    circle = ScriptInput().move((0.5, 0))
    for i in range(120):
        a = i * 0.25
        circle.move((0.5 * math.cos(a), 0.5 * math.sin(a)), DT)
    ticks = play(circle)
    assert peak(ticks, "speed") > 3.0
    assert peak(ticks[30:], "shake") == 0.0


def test_stillness_and_idle():
    ticks = play(ScriptInput().move((0, 0)).wait(2.0), extra=0.0)
    assert ticks[-1]["stillness"] == pytest.approx(2.0, abs=0.4)
    ticks = play(ScriptInput().move((0, 0)).wait(1.0).hold(1.0), extra=0.0)
    assert ticks[-1]["stillness"] > 1.9  # pressing is not moving
    assert ticks[-1]["idle"] == 0.0  # but it is input
    moving = play(ScriptInput().move((-1, 0)).move((1, 0), 1.0), extra=0.0)
    assert moving[-1]["stillness"] < 0.1


def test_near():
    gestures, script = Gestures(), ScriptInput().move((0.5, 0.0), 0.0).wait(0.1).leave()
    assert gestures.near((0.5, 0.0), 1.0) == 0.0
    gestures.update(script.take(1), DT)
    assert gestures.near((0.5, 0.0), 0.2) == 1.0
    assert gestures.near((0.6, 0.0), 0.2) == pytest.approx(0.5)
    assert gestures.near((2.0, 0.0), 0.2) == 0.0
    for tick in range(2, 9):
        gestures.update(script.take(tick), DT)
    assert gestures.near((0.5, 0.0), 0.2) == 0.0


def test_script_from_python_file(tmp_path):
    good = tmp_path / "demo.py"
    good.write_text(
        "from glyphforge.input.script import ScriptInput\nscript = ScriptInput().wait(1).key('a')\n"
    )
    assert ScriptInput.load(good).seconds == pytest.approx(1 + DT)
    good.write_text("x = 1")
    with pytest.raises(ValueError, match="must define"):
        ScriptInput.load(good)
