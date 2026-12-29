"""Ajustes de la app. Se guardan solos en %LOCALAPPDATA%\\TraductorEnVivo\\config.json."""
import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "TraductorEnVivo"
CONFIG_PATH = DATA_DIR / "config.json"


@dataclass
class Config:
    whisper_model: str = "base.en"
    nllb_model: str = "JustFrederik/nllb-200-distilled-600M-ct2-int8"
    whisper_threads: int = 2
    nllb_threads: int = 2
    font_size: int = 26
    source: str = "mic"  # "mic" o "system"
    conversation: bool = False  # dos sentidos por el micrófono: inglés ↔ español
    mic_device: str = ""  # vacío = predeterminado de Windows
    system_device: str = ""
    show_english: bool = True
    keep_transcript: bool = False  # apagado: guardar lo que dicen otros requiere su permiso
    speak: bool = False
    voice_speed: int = 2  # de -10 a 10
    voice_output: str = ""  # vacío = salida predeterminada de Windows
    speak_english: bool = True  # en una conversación, la otra persona oye el inglés
    english_output: str = ""
    mute_while_speaking: bool = True
    window_width: int = 900
    window_height: int = 460


def load_config(path: Path = CONFIG_PATH) -> Config:
    """Un archivo dañado o con valores de otro tipo no debe impedir que la app abra."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        items = data.items()
    except (OSError, ValueError, AttributeError):
        return Config()
    types = {f.name: type(f.default) for f in fields(Config)}
    return Config(**{k: v for k, v in items if type(v) is types.get(k)})


def save_config(config: Config, path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(config), indent=2, ensure_ascii=False), encoding="utf-8")
