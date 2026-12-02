import time

from floice.platforms import pretty_hotkey, solo_key
from floice.platforms.solo import SoloKey


def make(events):
    return SoloKey(lambda: events.append("press"), lambda held: events.append("release"),
                   lambda: events.append("interrupt"), delay=0.05)


def test_hold_and_release():
    events = []
    k = make(events)
    k.down()
    time.sleep(0.1)
    k.down()  # key repeat is ignored
    k.up()
    assert events == ["press", "release"]


def test_quick_tap_still_counts():
    events = []
    k = make(events)
    k.down()
    k.up()
    assert events == ["press", "release"]


def test_used_with_another_key_does_nothing():
    events = []
    k = make(events)
    k.down()
    k.other_key()  # Right Ctrl+C
    time.sleep(0.1)
    k.up()
    assert events == []


def test_other_key_after_start_cancels():
    events = []
    k = make(events)
    k.down()
    time.sleep(0.1)
    k.other_key()
    k.up()
    assert events == ["press", "interrupt"]


def test_solo_names():
    assert solo_key("rctrl") == "rctrl"
    assert solo_key("F8") == "f8"
    assert solo_key("ctrl+alt+d") is None
    assert solo_key("d") is None  # a letter alone would break typing
    assert pretty_hotkey("rctrl") in ("Right Ctrl", "Right Control")


def test_mouse_names():
    assert solo_key("mouse4") == "mouse4"
    assert solo_key("mouse1") is None  # left and right buttons are never allowed
    assert pretty_hotkey("mouse4") == "Mouse Back button"
