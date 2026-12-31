"""Ajustes de la app. Se guardan solos en %LOCALAPPDATA%\\TraductorEnVivo\\config.json."""
import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "TraductorEnVivo"
CONFIG_PATH = DATA_DIR / "config.json"


def other(language: str) -> str:
    return "en" if language == "es" else "es"


@dataclass
class Config:
    whisper_model: str = "base.en"
    nllb_model: str = "JustFrederik/nllb-200-distilled-600M-ct2-int8"
    whisper_threads: int = 2
    nllb_threads: int = 2
    font_size: int = 26
    language: str = "es"  # idioma en el que quieres oír y leer la traducción
    source: str = "mic"  # "mic" o "system"
    writing: bool = False  # traducir texto escrito
    conversation: bool = False  # dos sentidos por el micrófono: inglés ↔ español
    mic_device: str = ""  # vacío = predeterminado de Windows
    system_device: str = ""
    show_english: bool = True
    keep_transcript: bool = False  # apagado: guardar lo que dicen otros requiere su permiso
    speak: bool = True
    voice_speed: int = 2  # de -10 a 10
    voice_output: str = ""  # vacío = salida predeterminada de Windows
    other_output: str = ""  # en una conversación, por dónde oye la otra persona; vacío = la bocina
    spanish_voice: str = ""  # vacío = la primera que tenga Windows
    english_voice: str = ""
    mute_while_speaking: bool = True
    lower_video: bool = True  # baja el vídeo mientras habla la voz
    window_width: int = 900
    window_height: int = 560

    @property
    def heard(self) -> tuple[str, ...]:
        """Idiomas que se van a hablar: en una conversación, los dos; si no, el contrario del que quieres oír."""
        return ("en", "es") if self.conversation else (other(self.language),)


def load_config(path: Path = CONFIG_PATH) -> Config:
    """Un archivo dañado o con valores de otro tipo no debe impedir que la app abra."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        items = data.items()
    except (OSError, ValueError, AttributeError):
        return Config()
    types = {f.name: type(f.default) for f in fields(Config)}
    config = Config(**{k: v for k, v in items if type(v) is types.get(k)})
    if config.language not in ("es", "en"):
        config.language = "es"
    return config


def save_config(config: Config, path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(config), indent=2, ensure_ascii=False), encoding="utf-8")
