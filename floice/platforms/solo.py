"""Shared logic for a shortcut that is one key on its own (hold Right Ctrl and talk).

The key is also an ordinary key, so pressing it together with another key (Right Ctrl+C)
must not start dictation. Dictation starts 0.12 s after the key goes down, unless another
key is pressed first. A quick tap still counts (for tap to start and stop). If another
key is pressed after dictation started, `on_interrupt` cancels it.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable

log = logging.getLogger(__name__)

DELAY = 0.12


class SoloKey:
    def __init__(self, callback: Callable[[], None], on_release: Callable[[float], None] | None,
                 on_interrupt: Callable[[], None] | None, delay: float = DELAY):
        self.callback = callback
        self.on_release = on_release
        self.on_interrupt = on_interrupt
        self.delay = delay
        self._lock = threading.Lock()
        self._down = False
        self._fired = False
        self._interrupted = False
        self._pressed = 0.0
        self._timer: threading.Timer | None = None

    @property
    def is_down(self) -> bool:
        return self._down

    def _call(self, fn, *args) -> None:
        if fn is None:
            return
        try:
            fn(*args)
        except Exception:
            log.exception("Shortcut callback failed")

    def down(self) -> None:
        with self._lock:
            if self._down:
                return  # key repeat
            self._down, self._fired, self._interrupted = True, False, False
            self._pressed = time.monotonic()
            self._timer = threading.Timer(self.delay, self._fire)
            self._timer.daemon = True
            self._timer.start()

    def _fire(self) -> None:
        with self._lock:
            if not self._down or self._interrupted or self._fired:
                return
            self._fired = True
        self._call(self.callback)

    def other_key(self) -> None:
        with self._lock:
            if not self._down or self._interrupted:
                return
            self._interrupted = True
            if self._timer is not None:
                self._timer.cancel()
            fired = self._fired
        if fired:
            self._call(self.on_interrupt)

    def up(self) -> None:
        with self._lock:
            if not self._down:
                return
            self._down = False
            if self._timer is not None:
                self._timer.cancel()
            if self._interrupted:
                return
            tap = not self._fired
            self._fired = True
            held = time.monotonic() - self._pressed
        if tap:
            self._call(self.callback)
        self._call(self.on_release, held)
