import faulthandler
import os
import sys
import threading
import traceback

# El .exe no tiene consola: sin esto, cualquier mensaje interno cerraría la app.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtNetwork import QNetworkInformation
from PySide6.QtWidgets import QApplication, QMessageBox

from traductor.config import DATA_DIR, load_config, save_config


def start_error_log():
    """Anota cualquier fallo, incluso los que cierran la app de golpe."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / "errores.txt"
    if path.exists() and path.stat().st_size > 500_000:
        path.unlink()
    log = path.open("a", encoding="utf-8", buffering=1)

    def record(kind, value, trace, _thread=None):
        log.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}]\n")
        log.write("".join(traceback.format_exception(kind, value, trace)))

    sys.excepthook = record
    threading.excepthook = lambda args: record(*args)
    faulthandler.enable(log)
    return log


def make_window():
    from traductor.audio import AudioInputs
    from traductor.engine_local import LocalEngine
    from traductor.player import Player
    from traductor.quieter import Quieter, windows_playing
    from traductor.transcript import Transcript
    from traductor.voice import Voice
    from traductor.window import SubtitleWindow

    documents = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))
    return SubtitleWindow(
        LocalEngine, AudioInputs(), Voice, Player(), Transcript(documents / "Traductor en vivo"), load_config(), save_config,
        Quieter(DATA_DIR / "volumen.json"), metered_download, windows_playing,
    )


def metered_download(config) -> int:
    """MB por descargar, solo si Windows dice que la conexión tiene los datos limitados."""
    if not QNetworkInformation.loadBackendByFeatures(QNetworkInformation.Feature.Metered):
        return 0
    if not QNetworkInformation.instance().isMetered():
        return 0
    from traductor.models import missing_megabytes

    return missing_megabytes(config)


def self_test(report_path: str) -> int:
    """Comprueba sin interfaz que la ventana y los modelos funcionan. Uso: --autoprueba informe.txt"""
    import numpy as np

    from traductor.audio import Resampler
    from traductor.models import NllbTranslator, WhisperTranscriber, whisper_name
    from traductor.writing import translate_text

    lines = []
    try:
        config = load_config()
        window = make_window()
        window.show()
        lines.append(f"ventana: ok ({window.status.text()})")
        audio = Resampler(48000, 2, 16000).convert(np.zeros(96000 * 2, np.int16).tobytes())
        lines.append(f"conexión: ok ({metered_download(config)} MB pendientes con datos limitados)")
        if sys.platform == "win32":
            from traductor.quieter import windows_mixer, windows_playing

            lines.append(f"volumen: ok ({len(windows_mixer()())} programas con sonido, {windows_playing()})")
            lines.append(f"voces: {window._voice.voices('es')} {window._voice.voices('en')}")
        whisper = WhisperTranscriber(whisper_name(config), config.whisper_threads, config.heard)
        whisper.detect_speech(audio)
        whisper.transcribe(audio)
        lines.append("whisper: ok")
        nllb = NllbTranslator(config.nllb_model, config.nllb_threads)
        lines.append("nllb: " + nllb.translate("Good morning everyone. Thank you for joining the call."))
        lines.append("al inglés: " + nllb.translate("¿Dónde está la estación de tren?", "es"))
        lines.append("escrito: " + translate_text(nllb, "hola como estas", None, "es")[0])
        if getattr(sys, "frozen", False):
            # Sin este complemento el .exe abriría igual, pero no encontraría ninguna salida de audio.
            plugins = [p.name for p in Path(sys._MEIPASS).glob("PySide6/**/plugins/multimedia/*.dll")]
            if not plugins:
                raise RuntimeError("faltan los complementos de audio de Qt en el .exe")
            lines.append(f"sonido: ok {plugins}")
        window.close()
        code = 0
    except Exception:
        lines.append(traceback.format_exc())
        code = 1
    with open(report_path, "w", encoding="utf-8") as report:
        report.write("\n".join(lines))
    return code


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    if "--autoprueba" in sys.argv:
        return self_test(sys.argv[sys.argv.index("--autoprueba") + 1])
    log = start_error_log()  # debe seguir abierto mientras viva la app
    try:
        window = make_window()
    except Exception as exc:
        QMessageBox.critical(None, "Traductor en vivo", f"No se pudo abrir la app:\n\n{exc}")
        return 1
    window.show()
    from traductor.hotkey import GlobalHotkey

    hotkey = GlobalHotkey(window.hotkey_pressed.emit, window.hotkey_failed.emit)
    code = app.exec()
    hotkey.close()
    faulthandler.disable()
    log.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
