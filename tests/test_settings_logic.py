"""Tests for hotkey parsing, config loading and the hold / tap logic (no hardware needed)."""

import json

import pytest

from floice import app, config
from floice.hotkey import HotkeyError, parse_hotkey
from floice.platforms import IS_MAC
from floice.recorder import Recording


@pytest.mark.skipif(IS_MAC, reason="Windows key codes")
def test_parse_hotkey_windows():
    assert parse_hotkey("ctrl+alt+d") == (0x0002 | 0x0001, ord("D"))
    assert parse_hotkey("Ctrl + Shift + F9") == (0x0002 | 0x0004, 0x78)


@pytest.mark.parametrize("bad", ["space", "ctrl+foo", "ctrl+alt", ""])
def test_parse_hotkey_rejects_bad_input(bad):
    with pytest.raises(HotkeyError):
        parse_hotkey(bad)


@pytest.fixture
def appdata(tmp_path, monkeypatch):
    folder = tmp_path / "Floice"
    monkeypatch.setattr(config, "APP_DIR", folder)
    monkeypatch.setattr(config, "CONFIG_PATH", folder / "config.json")
    monkeypatch.setattr(config, "HISTORY_PATH", folder / "history.txt")
    return folder


def test_first_run_writes_all_defaults(appdata):
    cfg = config.load_config()
    saved = json.loads((appdata / "config.json").read_text(encoding="utf-8"))
    assert set(config.DEFAULTS) <= set(saved)
    from floice.platforms import DEFAULT_HOTKEY
    assert cfg["hotkey"] == DEFAULT_HOTKEY
    assert cfg["trigger_mode"] == "hold"
    assert cfg["auto_paste"] is True
    assert cfg["theme"] == "dark"


def test_old_hold_to_talk_option_is_migrated(appdata):
    appdata.mkdir(parents=True)
    (appdata / "config.json").write_text(json.dumps({"hold_to_talk": False}), encoding="utf-8")
    cfg = config.load_config()
    assert cfg["trigger_mode"] == "toggle"
    assert "hold_to_talk" not in cfg


class FakeRecorder:
    active = False
    elapsed = 0
    level = 0

    def start(self, skip_seconds=0):
        self.active = True

    def stop(self):
        self.active = False
        return Recording(b"", 0.1, False)  # too short, so no API call is made

    def abort(self):
        self.active = False


class SilentUI:
    def __getattr__(self, name):
        return lambda *args, **kwargs: None


@pytest.mark.parametrize("mode, after_tap, after_hold", [
    ("toggle", "recording", "recording"),
    ("hold", "idle", "idle"),
    ("both", "recording", "idle"),
])
def test_trigger_modes(appdata, mode, after_tap, after_hold):
    cfg = config.load_config()
    cfg["trigger_mode"] = mode
    cfg["sounds"] = False
    c = app.Controller(cfg, "test-key", SilentUI())
    c.recorder = FakeRecorder()

    c.handle(("hotkey",))
    c.handle(("hotkey_release", 0.15))
    assert c.state == after_tap
    if c.state == "recording":
        c.handle(("hotkey",))

    c.handle(("hotkey",))
    c.handle(("hotkey_release", 1.5))
    assert c.state == after_hold


def test_old_preview_default_moves_to_new(tmp_path, monkeypatch):
    import json
    from floice import config
    monkeypatch.setattr(config, "APP_DIR", tmp_path)
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.json")
    (tmp_path / "config.json").write_text(json.dumps({"preview_seconds": 4, "hotkey": "shift+x"}))
    cfg = config.load_config()
    assert cfg["preview_seconds"] == 2.5 and cfg["hotkey"] == "shift+x"
    (tmp_path / "config.json").write_text(json.dumps({"preview_seconds": 4, "auto_enter": False}))
    assert config.load_config()["preview_seconds"] == 4  # chosen in 0.3.0 or later: kept


def test_other_key_cancels_only_while_held(appdata, monkeypatch):
    import floice.app as app_mod
    watchers = []

    class FakeWatcher:
        def __init__(self, hotkey, on_other):
            self.on_other, self.stopped = on_other, False
            watchers.append(self)

        def start(self):
            pass

        def stop(self):
            self.stopped = True

    import floice.hotkey
    monkeypatch.setattr(floice.hotkey, "KeyWatcher", FakeWatcher)
    cfg = config.load_config()
    cfg["trigger_mode"] = "toggle"
    c = app_mod.Controller(cfg, "gsk_test", ui=SilentUI())
    c.recorder = FakeRecorder()
    c.handle(("hotkey",))
    assert c.state == app_mod.RECORDING
    c.handle(("hotkey_interrupt",))  # a letter pressed while holding the shortcut
    assert c.state == app_mod.IDLE
    c.handle(("hotkey",))
    c.handle(("hotkey_release", 0.1))  # let go (tap to start): typing no longer cancels
    assert watchers[-1].stopped and c.state == app_mod.RECORDING
