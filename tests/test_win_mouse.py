import ctypes
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows mouse hook")


def test_mouse_event_decoding():
    from floice.platforms import win_hotkey as w
    info = w.MSLLHOOKSTRUCT()
    info.mouseData = 1 << 16  # XBUTTON1 = Back
    addr = ctypes.addressof(info)
    assert w.mouse_event(w.WM_XBUTTONDOWN, addr) == (4, True)
    info.mouseData = 2 << 16  # XBUTTON2 = Forward
    assert w.mouse_event(w.WM_XBUTTONUP, addr) == (5, False)
    assert w.mouse_event(w.WM_MBUTTONDOWN, addr) == (3, True)
    assert w.mouse_event(w.WM_MOUSEMOVE, addr) is None
    info.flags = w.LLMHF_INJECTED  # clicks sent by software are ignored
    assert w.mouse_event(w.WM_XBUTTONDOWN, addr) is None
    assert w.parse_hotkey("mouse5") == (0, 5)
