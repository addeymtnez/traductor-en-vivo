"""Convierte texto en voz con las voces de Windows (SAPI). El sonido lo reproduce player.py."""
import threading
from collections import deque
from collections.abc import Callable

from .speech import trim_silence

RATE = 22050
FORMAT_22K_16BIT_MONO = 22  # SpeechAudioFormatType.SAFT22kHz16BitMono
LANGUAGES = {"en": 0x09, "es": 0x0A}  # idioma principal en los códigos de Windows
ONECORE = r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices"
NO_VOICE = (
    "Windows no tiene una voz en {}. Agrégala en Configuración → Hora e idioma → Voz → "
    "Agregar voces, y vuelve a elegir la salida."
)
NAMES = {"en": "inglés", "es": "español"}


def is_language(attribute: str, primary: int) -> bool:
    """`attribute` es como «80A» o «40A;C0A»."""
    for code in attribute.split(";"):
        try:
            if int(code, 16) & 0x3FF == primary:
                return True
        except ValueError:
            pass
    return False


class Voice:
    def __init__(self, on_audio: Callable[[int, bytes, str], None], on_error: Callable[[str, str], None]):
        """`on_audio(turno, pcm, idioma)` llega desde otro hilo; si `turno` ya no es `self.turn`, se canceló.

        `on_error(mensaje, idioma)` avisa de que ese idioma no se puede decir en voz alta.
        """
        self._on_audio = on_audio
        self._on_error = on_error
        self._cond = threading.Condition()
        self._pending: deque[tuple[str, str, int]] = deque()
        self._closed = False
        self._thread: threading.Thread | None = None
        self.turn = 0

    def say(self, text: str, language: str = "es", speed: int = 2) -> None:
        """`speed`: de -10 (muy lenta) a 10 (muy rápida)."""
        with self._cond:
            self._pending.append((text, language, speed))
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True)
                self._thread.start()
            self._cond.notify_all()

    def silence(self) -> None:
        with self._cond:
            self._pending.clear()
            self.turn += 1

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def _run(self) -> None:
        import pythoncom

        pythoncom.CoInitialize()
        try:
            # Los objetos de Windows viven solo dentro de _session: usarlos o
            # liberarlos después de CoUninitialize puede cerrar el programa.
            error = self._session()
        finally:
            pythoncom.CoUninitialize()
        with self._cond:
            self._thread = None
            self._pending.clear()
        if error:
            self._on_error(*error)

    def _session(self) -> tuple[str, str] | None:
        """Genera voz hasta que se cierre. Devuelve el error que la detuvo (mensaje, idioma)."""
        from win32com.client import Dispatch

        language = "es"
        tokens = {}
        try:
            sapi = Dispatch("SAPI.SpVoice")
            while True:
                with self._cond:
                    self._cond.wait_for(lambda: self._closed or self._pending)
                    if self._closed:
                        return None
                    (text, language, speed), turn = self._pending.popleft(), self.turn
                if tokens.get(language) is None:
                    tokens[language] = self._find_voice(sapi, Dispatch, LANGUAGES[language])
                if tokens[language] is None:
                    self._on_error(NO_VOICE.format(NAMES[language]), language)
                    continue
                sapi.Voice = tokens[language]
                sapi.Rate = speed
                stream = Dispatch("SAPI.SpMemoryStream")
                stream.Format.Type = FORMAT_22K_16BIT_MONO
                sapi.AudioOutputStream = stream
                sapi.Speak(text)
                self._on_audio(turn, trim_silence(bytes(stream.GetData()), RATE), language)
        except Exception as exc:
            return f"La voz falló: {exc}", language

    def _find_voice(self, sapi, dispatch, language: int):
        groups = [sapi.GetVoices()]
        try:
            category = dispatch("SAPI.SpObjectTokenCategory")
            category.SetId(ONECORE, False)
            groups.append(category.EnumerateTokens())
        except Exception:
            pass  # este Windows no tiene voces OneCore
        for group in groups:
            for i in range(group.Count):
                token = group.Item(i)
                if is_language(token.GetAttribute("Language"), language):
                    return token
        return None
