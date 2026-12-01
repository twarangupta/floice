from floice import recorder


def test_new_mic_is_used_and_dropped(monkeypatch):
    present = ["Laptop mic"]
    monkeypatch.setattr(recorder, "input_names", lambda: list(present))
    chooser = recorder.MicChooser()
    assert chooser.choose("") is None            # nothing new: system default
    present.append("Headset (Buds)")
    assert chooser.choose("") == "Headset (Buds)"  # earbuds connected: use them
    present.append("USB mic")
    assert chooser.choose(None) == "USB mic"       # newest wins
    present.remove("USB mic")
    assert chooser.choose("") == "Headset (Buds)"
    present.remove("Headset (Buds)")
    assert chooser.choose("") is None              # unplugged: back to default


def test_choice_in_settings_wins(monkeypatch):
    monkeypatch.setattr(recorder, "input_names", lambda: ["Laptop mic", "New mic"])
    chooser = recorder.MicChooser()
    assert chooser.choose("Laptop mic") == "Laptop mic"


def test_short_mic_name():
    assert recorder.short_mic_name("Headset (realme Buds T310)") == "realme Buds T310"
    assert recorder.short_mic_name("Microphone Array (Realtek(R) Audio)") == "Realtek(R) Audio"
    assert recorder.short_mic_name("Built-in Microphone") == "Built-in Microphone"


def test_voice_threshold_adapts_to_quiet_mics():
    quiet_room = [20.0] * 10 + [150.0] * 10   # soft speech on a quiet mic
    assert recorder.voice_threshold_for(quiet_room, 300) == 60
    assert any(r >= recorder.voice_threshold_for(quiet_room, 300) for r in quiet_room[10:])
    noisy_room = [200.0] * 10 + [900.0] * 10  # background noise stays below the bar
    assert recorder.voice_threshold_for(noisy_room, 300) == 300
    assert recorder.voice_threshold_for([], 300) == 300
