"""Tests for the macOS shortcut logic. Pure Python, so they run on Windows too."""

import pytest

from floice.platforms import HotkeyError, mac_hotkey as m


def test_parse_mac_hotkey():
    assert m.parse_hotkey("ctrl+alt+d") == (m.CONTROL | m.OPTION, 2)
    assert m.parse_hotkey("cmd+shift+space") == (m.COMMAND | m.SHIFT, 49)
    assert m.parse_hotkey("option+F9") == (m.OPTION, 101)
    assert m.parse_hotkey("win+d") == m.parse_hotkey("cmd+d")  # Windows configs keep working


@pytest.mark.parametrize("bad", ["d", "ctrl+foo", "ctrl+alt", ""])
def test_parse_mac_hotkey_rejects_bad_input(bad):
    with pytest.raises(HotkeyError):
        m.parse_hotkey(bad)


def test_every_named_key_parses():
    for name in m.KEY_NAMES.values():
        m.parse_hotkey(f"ctrl+{name}")


def test_hold_to_talk_press_and_release():
    events = []
    listener = m.HotkeyListener("ctrl+alt+d", lambda: events.append("press"),
                                on_release=lambda held: events.append("release"))
    caps_lock = 0x10000
    assert listener._on_key("down", 2, m.CONTROL | m.OPTION | caps_lock, False)  # caps lock is ignored
    assert listener._on_key("down", 2, m.CONTROL | m.OPTION, True)  # key repeat is swallowed
    assert listener._on_key("up", 2, 0, False)
    assert events == ["press", "release"]


def test_other_keys_pass_through():
    listener = m.HotkeyListener("ctrl+alt+d", lambda: None)
    assert not listener._on_key("down", 2, m.CONTROL, False)  # missing Option
    assert not listener._on_key("down", 3, m.CONTROL | m.OPTION, False)  # another key
    assert not listener._on_key("up", 2, 0, False)  # a key up we never saw go down


def test_key_recorder():
    rec = m.KeyRecorder()
    assert rec._on_key("down", 2, m.CONTROL | m.OPTION, False)
    assert rec.result == ("ok", "ctrl+alt+d")
    esc = m.KeyRecorder()
    esc._on_key("down", m.ESCAPE, 0, False)
    assert esc.result == ("cancel", None)


def test_right_option_alone():
    import time
    assert m.parse_hotkey("ralt") == (0, 61)
    events = []
    listener = m.HotkeyListener("ralt", lambda: events.append("press"),
                                on_release=lambda held: events.append("release"),
                                on_interrupt=lambda: events.append("interrupt"))
    right_option = 0x40 | m.OPTION
    assert not listener._on_key("flags", 61, right_option, False)  # never swallowed
    time.sleep(0.2)
    listener._on_key("flags", 61, 0, False)
    assert events == ["press", "release"]
    events.clear()
    listener._on_key("flags", 61, right_option, False)
    listener._on_key("down", 8, right_option, False)  # Right Option+C: not dictation
    listener._on_key("flags", 61, 0, False)
    time.sleep(0.2)
    assert events == []


def test_recorder_captures_one_modifier():
    rec = m.KeyRecorder()
    rec._on_key("flags", 61, 0x40 | m.OPTION, False)
    rec._on_key("flags", 61, 0, False)
    assert rec.result == ("ok", "ralt")
    rec = m.KeyRecorder()
    rec._on_key("flags", 61, 0x40 | m.OPTION, False)
    rec._on_key("down", 2, m.OPTION, False)  # Option+D instead
    assert rec.result == ("ok", "alt+d")


def test_mouse_side_button():
    import time
    assert m.parse_hotkey("mouse4") == (0, 3)
    events = []
    listener = m.HotkeyListener("mouse4", lambda: events.append("press"),
                                on_release=lambda held: events.append("release"))
    assert listener._on_key("mdown", 3, 0, False)        # swallowed: no "Back" in the browser
    time.sleep(0.05)
    assert listener._on_key("mup", 3, 0, False)
    assert not listener._on_key("mdown", 2, 0, False)    # middle button is not the shortcut
    assert not listener._on_key("down", 3, 0, False)     # the F key (code 3) is not the mouse
    assert events == ["press", "release"]


def test_recorder_captures_mouse_button():
    rec = m.KeyRecorder()
    assert rec._on_key("mdown", 4, 0, False)
    assert rec.result == ("ok", "mouse5")
