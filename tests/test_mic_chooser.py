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
