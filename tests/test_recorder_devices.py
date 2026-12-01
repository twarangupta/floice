from floice import recorder

DEVICES = [
    {"name": "Microphone Array (Realtek)", "hostapi": 0, "max_input_channels": 2},
    {"name": "Headset (realme Buds T310)", "hostapi": 0, "max_input_channels": 1},
    {"name": "Speakers", "hostapi": 0, "max_input_channels": 0},
    {"name": "Headset (realme Buds T310)", "hostapi": 1, "max_input_channels": 1},
    {"name": "Headset (realme Buds T310)", "hostapi": 2, "max_input_channels": 1},
]


def fake_query(device=None, kind=None):
    if kind == "input":
        return DEVICES[0]
    return DEVICES


def test_same_name_in_several_audio_systems(monkeypatch):
    monkeypatch.setattr(recorder.sd, "query_devices", fake_query)
    assert recorder.resolve_device("Headset (realme Buds T310)") == 1


def test_default_and_missing(monkeypatch):
    monkeypatch.setattr(recorder.sd, "query_devices", fake_query)
    assert recorder.resolve_device(None) is None
    assert recorder.resolve_device("") is None
    assert recorder.resolve_device("Gone mic") is None
    assert recorder.resolve_device("realme") == 1
