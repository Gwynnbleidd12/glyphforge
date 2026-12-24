from glyphforge.runtime.pacing import Pacer


def test_windowed_waits_for_the_compositor_and_fullscreen_for_the_driver():
    calls = []
    pacer = Pacer(True, flush=lambda: calls.append(1) or 0)
    assert pacer.choose(fullscreen=False) is False
    assert pacer.wait() and calls == [1]
    assert pacer.choose(fullscreen=True) is True
    assert pacer.wait() and calls == [1]  # never both waits


def test_without_vsync_nothing_waits():
    pacer = Pacer(False, flush=lambda: 1 / 0)
    assert pacer.choose(fullscreen=False) is False
    assert pacer.wait()


def test_a_failing_compositor_falls_back_to_the_driver():
    pacer = Pacer(True, flush=lambda: -1)
    pacer.choose(fullscreen=False)
    assert not pacer.wait()
    assert pacer.choose(fullscreen=False) is True
    assert pacer.wait()
