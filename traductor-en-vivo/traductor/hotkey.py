"""Atajo global Ctrl+Alt+P: funciona aunque la ventana activa sea otra."""
import ctypes
import threading
from collections.abc import Callable

MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012


class GlobalHotkey:
    def __init__(self, on_press: Callable[[], None], on_error: Callable[[str], None]):
        self._on_press = on_press
        self._on_error = on_error
        self.thread_id = 0
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32")
        self.thread_id = ctypes.WinDLL("kernel32").GetCurrentThreadId()
        if not user32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("P")):
            self._on_error("Otro programa ya usa Ctrl+Alt+P; usa el botón para pausar.")
            return
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY:
                self._on_press()
        user32.UnregisterHotKey(None, 1)

    def close(self) -> None:
        if self.thread_id:
            ctypes.WinDLL("user32").PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
