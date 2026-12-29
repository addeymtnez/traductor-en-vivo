"""Guarda la conversación en un .txt. Escribe frase a frase para no perder nada si la app se cierra."""
from datetime import datetime
from pathlib import Path


class Transcript:
    def __init__(self, folder: Path):
        self.folder = folder
        self.path: Path | None = None

    def add(self, english: str, spanish: str, source: str = "en") -> None:
        now = datetime.now()
        if self.path is None:
            self.folder.mkdir(parents=True, exist_ok=True)
            self.path = self.folder / f"Traducción {now:%Y-%m-%d %H-%M-%S}.txt"
        # utf-8-sig: así el Bloc de notas muestra bien las tildes en cualquier Windows.
        encoding = "utf-8" if self.path.exists() else "utf-8-sig"
        with self.path.open("a", encoding=encoding) as file:
            lines = [f"EN: {english}", f"ES: {spanish}"]
            if source == "es":
                lines.reverse()  # primero lo que se dijo de verdad
            file.write(f"[{now:%H:%M:%S}]\n" + "\n".join(lines) + "\n\n")
