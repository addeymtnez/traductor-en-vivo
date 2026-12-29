"""Baja los vídeos y la música mientras habla la voz, y luego los deja como estaban (como hace Android)."""
import json
import threading
from pathlib import Path

LOWERED = 0.35  # parte del volumen que queda; más bajo, se entendería peor el vídeo


class Quieter:
    """Windows recuerda el volumen de cada programa aunque esta app se cierre de golpe.

    Por eso el volumen original se anota en un archivo: si algo falla, se recupera al volver a abrir.
    """

    def __init__(self, memory: Path, open_mixer=None):
        """`open_mixer()` devuelve una función que da los sonidos de otros programas: (nombre, leer, cambiar).

        El nombre es el programa, un salto de línea y algo propio de cada sonido.
        """
        self._memory = memory
        self._open_mixer = open_mixer or windows_mixer
        self._cond = threading.Condition()
        self._wanted = False
        self._closed = False
        self._thread: threading.Thread | None = None
        try:
            saved = json.loads(memory.read_text(encoding="utf-8"))
            self._saved = {str(k): (float(v[0]), float(v[1])) for k, v in saved.items()}  # nombre: (antes, bajado)
        except (OSError, ValueError, AttributeError, TypeError, LookupError):
            self._saved = {}
        if self._saved:
            self._wake()

    def set(self, low: bool) -> None:
        """No bloquea: Windows puede tardar en responder."""
        with self._cond:
            if low == self._wanted or self._closed:
                return
            self._wanted = low
        self._wake()

    def close(self) -> None:
        with self._cond:
            self._wanted, self._closed = False, True
            self._cond.notify_all()
            thread = self._thread
        if thread:
            thread.join(2)  # antes de salir, los demás programas recuperan su volumen

    def _wake(self) -> None:
        with self._cond:
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True)
                self._thread.start()
            self._cond.notify_all()

    def _run(self) -> None:
        try:
            sounds = self._open_mixer()
            done = None
            while True:
                with self._cond:
                    self._cond.wait_for(lambda: self._closed or self._wanted != done)
                    low, closed = self._wanted, self._closed
                self._apply(sounds, low)
                done = low
                if closed:
                    return
        except Exception:
            # Bajar el vídeo es un extra: si este Windows no deja, la traducción sigue igual.
            with self._cond:
                self._closed = True

    def _apply(self, sounds, low: bool) -> None:
        seen = set()
        for name, read, write in sounds():
            program = name.split("\n")[0]
            try:
                now = read()
                entry = self._saved.get(name) or next(
                    (v for k, v in self._saved.items() if k.split("\n")[0] == program and abs(now - v[1]) < 0.01), None)
                lowered = entry is not None and abs(now - entry[1]) < 0.01  # si alguien lo cambió a mano, se respeta
                if low and now > 0:
                    self._saved[name] = entry = entry if lowered else (now, now * LOWERED)
                    self._remember()  # primero se anota y después se baja
                    write(entry[1])
                elif not low and lowered:
                    write(entry[0])
                seen.add(program)
            except Exception:  # ese programa se acaba de cerrar
                continue
        if not low:
            # Los que están cerrados siguen anotados: Windows los abrirá con el volumen bajado.
            self._saved = {k: v for k, v in self._saved.items() if k.split("\n")[0] not in seen}
        self._remember()

    def _remember(self) -> None:
        try:
            if self._saved:
                self._memory.parent.mkdir(parents=True, exist_ok=True)
                self._memory.write_text(json.dumps(self._saved), encoding="utf-8")
            else:
                self._memory.unlink(missing_ok=True)
        except OSError:
            pass


def windows_mixer():
    """El mezclador de volumen de Windows, en todas las salidas de audio y sin contar esta app."""
    import comtypes
    from pycaw.pycaw import ISimpleAudioVolume

    comtypes.CoInitialize()  # se llama en el hilo que lo va a usar

    def sounds():
        found = []
        for _device, session in other_programs():
            volume = session.QueryInterface(ISimpleAudioVolume)
            name = f"{session.GetSessionIdentifier()}\n{session.GetSessionInstanceIdentifier()}"
            found.append((name, volume.GetMasterVolume, lambda value, v=volume: v.SetMasterVolume(value, None)))
        return found

    return sounds


def windows_playing() -> list[str]:
    """Salidas de audio por las que está sonando ahora mismo otro programa."""
    try:
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation

        found = []
        for device, session in other_programs():
            if session.QueryInterface(IAudioMeterInformation).GetPeakValue() > 0.001:
                found.append(AudioUtilities.CreateDevice(device).FriendlyName)
        return list(dict.fromkeys(name for name in found if name))
    except Exception:
        return []  # es una ayuda: sin ella se sigue escuchando el aparato elegido


def other_programs():
    """Cada programa con sonido, y la salida que usa."""
    import os

    import comtypes
    from pycaw.api.audiopolicy import IAudioSessionControl2, IAudioSessionManager2
    from pycaw.pycaw import AudioUtilities

    RENDER, ACTIVE = 0, 1
    devices = AudioUtilities.GetDeviceEnumerator().EnumAudioEndpoints(RENDER, ACTIVE)
    for i in range(devices.GetCount()):
        try:
            device = devices.Item(i)
            manager = device.Activate(IAudioSessionManager2._iid_, comtypes.CLSCTX_ALL, None)
            sessions = manager.QueryInterface(IAudioSessionManager2).GetSessionEnumerator()
            for j in range(sessions.GetCount()):
                session = sessions.GetSession(j).QueryInterface(IAudioSessionControl2)
                if session.GetProcessId() not in (0, os.getpid()):  # 0: los avisos de Windows
                    yield device, session
        except comtypes.COMError:
            continue  # ese aparato se acaba de desconectar
