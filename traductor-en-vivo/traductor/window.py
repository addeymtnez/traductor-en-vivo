"""Ventana flotante de subtítulos."""
import re
import time
from html import escape

import numpy as np
from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QActionGroup, QColor, QDesktopServices, QKeySequence, QPainter, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QMenu, QMessageBox, QPushButton, QSizeGrip,
    QPlainTextEdit, QVBoxLayout, QWidget,
)

from .audio import MIC, SYSTEM, AudioError
from .config import DATA_DIR, Config, other
from .engine_base import Status, Subtitle
from .speech import Pace
from .voice import RATE as VOICE_RATE
from .writing import MAX_LETTERS, Writer
from .widgets import (
    ERROR, GRAY, HEADER_ORANGE, INK, ORANGE, ORANGE_DARK, STYLE, DeviceBox, EdgeGrip, LevelBar, ModeButton, Reader,
    WindowButton, icon, restyle,
)

MODELS = [
    ("tiny.en", "Rápido (se equivoca más)"),
    ("base.en", "Equilibrado"),
    ("small.en", "Preciso (más lento)"),
]
VOICE_SPEEDS = [(0, "Pausada"), (2, "Normal"), (4, "Rápida")]
LANGUAGES = {"es": "Español", "en": "Inglés"}
TALK = "talk"  # conversación; los otros modos son MIC y SYSTEM
WRITE = "write"  # texto escrito, sin escuchar
MODES = {MIC: ("Micrófono", "mic"), SYSTEM: ("Vídeos", "video"), TALK: ("Conversación", "talk"), WRITE: ("Escribir", "write")}
DIRECTIONS = [("Automático (español o inglés)", None), ("Español → Inglés", "es"), ("Inglés → Español", "en")]
WRITE_HELP = "Escribe o pega un texto y pulsa Traducir."

NO_VOICE_OUTPUT = None  # opción «Sin voz» del selector de salida
VOICE_NAMES = {"es": "spanish_voice", "en": "english_voice"}
TEST_PHRASES = {"es": "Hola. Por aquí vas a oír la traducción.", "en": "Hello. You will hear the translation here."}
WELCOME = ("1. Elige qué quieres traducir.\n2. Elige el idioma de la traducción.\n3. Pulsa Iniciar.\n\n"
           "Aquí la verás. Puede tener errores: confirma lo importante.")
FACE_WELCOME = {"es": "Habla en español, por turnos. Aquí leerás la traducción.",
                "en": "Speak in English, one person at a time. You will read the translation here."}
PRIVACY = "Se guardará lo que se diga. Pide permiso y no lo uses con datos de clientes."
SAME_DEVICE = ("El vídeo y la voz suenan por el mismo aparato: mientras habla la voz no se traduce. "
               "Elige tus audífonos en «La voz suena por».")
WAIT = "Espera, está hablando la voz."
HEADPHONES = re.compile(
    r"auricular|aud[ií]fono|cascos|headphone|headset|earphone|earbud|airpods|buds|manos libres|hands-?free", re.I
)
SPEAKERS = re.compile(r"altavo[cz]|bocina|parlante|speaker", re.I)


def same_device(a: str, b: str) -> bool:
    """Windows a veces recorta los nombres largos."""
    a, b = a.strip().lower(), b.strip().lower()
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


class SubtitleWindow(QWidget):
    # Estas señales llevan los avisos de otros hilos al hilo de la interfaz.
    event_received = Signal(object)
    _written_event = Signal(object)  # llega desde el hilo que traduce lo escrito
    voice_failed = Signal(str, str)
    hotkey_pressed = Signal()
    hotkey_failed = Signal(str)
    voice_ready = Signal(int, bytes, str)
    HISTORY = 200
    NOTICE_SECONDS = 10
    SILENT = 2.0  # segundos sin sonido hasta buscar el vídeo en otro aparato
    TELL_SILENCE = 10.0
    HEADER = 46

    def __init__(self, make_engine, inputs, voice, player, transcript, config: Config,
                 save=lambda _config: None, quieter=None, download=lambda _config: 0, playing=list,
                 make_writer=Writer):
        """`make_engine(on_event, config)` y `voice(on_audio, on_error)` crean el motor y la voz.

        `quieter.set(True)` baja los vídeos. `download(config)`: MB por descargar si internet es de pago por uso.
        `playing()`: salidas por las que suena ahora otro programa.
        `make_writer(on_event, config)` crea el traductor de texto escrito.
        """
        super().__init__()
        self._make_engine = make_engine
        self._inputs = inputs
        self._transcript = transcript
        self._config = config
        self._save = save
        self._voice = voice(self.voice_ready.emit, self.voice_failed.emit)
        self._player = player
        self._quieter = quieter
        self._download = download
        self._playing = playing
        self._make_writer = make_writer
        self._writer = None  # se crea al traducir el primer texto
        self._written = ("", "en")  # texto ya traducido y su idioma
        self._write_turn = 0
        self._sound_at = 0.0  # última vez que llegó sonido
        self._silence_told = False
        self._searched: list[str] = []  # salidas que Windows nombra y no se pueden escuchar
        self._outputs: list[str] = []
        self._facing = False  # vista para dos personas
        self._hidden = False  # ajustes ocultos
        self._waiting = False  # no escucha porque habla la voz
        self._message = ("", False)
        self._pace = Pace()
        self._peak = 0.0  # volumen reciente de la entrada
        self._notice_until = 0.0
        self._engine = None
        self._running = False
        self._current = None  # dispositivo en uso
        self._reconnecting = False
        self._drag = None
        self._finals: list[Subtitle] = []
        self._partial: Subtitle | None = None
        self._generation = 0
        self.event_received.connect(self._on_event)
        self._written_event.connect(self._on_written)
        self.voice_failed.connect(self._on_voice_failed)
        self.hotkey_pressed.connect(self.toggle)
        self.hotkey_failed.connect(self._show_notice)
        self.voice_ready.connect(self._on_voice_ready)
        player.notice.connect(self._show_notice)
        player.outputs_changed.connect(self._on_outputs_changed)

        self.setWindowTitle("Traductor en vivo")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowSystemMenuHint | Qt.WindowType.WindowMinMaxButtonsHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)
        self._build()
        left, right = Qt.Edge.LeftEdge, Qt.Edge.RightEdge
        top, bottom = Qt.Edge.TopEdge, Qt.Edge.BottomEdge
        self._grips = [EdgeGrip(self, edges) for edges in (
            left, right, top, bottom, left | top, right | top, left | bottom, right | bottom)]
        screen = self.screen().availableSize()
        self._fit()
        self.resize(min(config.window_width, screen.width()), min(config.window_height, screen.height()))
        self._watchdog = QTimer(self, interval=1000)
        self._watchdog.timeout.connect(self._check_device)
        self._meters = QTimer(self, interval=60)
        self._meters.timeout.connect(self._update_meters)
        self._meters.start()
        self._arrange()
        self._new_engine()
        self._load_devices()
        self._load_outputs()
        self._warn_same_device()
        self.toggle_button.setFocus()

    # --- construcción ---

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_header())
        body = QVBoxLayout()
        body.setContentsMargins(14, 12, 14, 10)
        body.setSpacing(10)
        body.addWidget(self._build_controls())
        self.text = Reader()
        self.text.welcome.setText(WELCOME)
        self.text.anchorClicked.connect(lambda link: self._repeat(int(link.toString())))
        self.text.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.text.customContextMenuRequested.connect(self._phrase_menu)
        self.latest_button = QPushButton("↓ Ir a lo último", self.text)
        self.latest_button.setObjectName("latest")
        self.latest_button.clicked.connect(self._go_to_latest)
        self.latest_button.hide()
        self._following = True  # se ve lo último, salvo que subas a releer
        bar = self.text.verticalScrollBar()
        bar.valueChanged.connect(self._scrolled)
        bar.rangeChanged.connect(lambda _low, high: bar.setValue(high) if self._following else None)
        body.addWidget(self.text, 1)
        body.addWidget(self._build_faces(), 1)
        body.addWidget(self._build_writing(), 1)
        body.addLayout(self._build_footer())
        layout.addLayout(body, 1)

    def _build_header(self) -> QWidget:
        header = QWidget()
        header.setObjectName("header")
        header.setFixedHeight(self.HEADER)
        title = QLabel("Traductor en vivo")
        title.setObjectName("title")
        bar = QHBoxLayout(header)
        bar.setContentsMargins(16, 0, 8, 0)
        bar.setSpacing(2)
        bar.addWidget(title, 1)
        self.controls_button = QPushButton()
        self.controls_button.setIconSize(QSize(18, 18))
        self.controls_button.clicked.connect(self._toggle_controls)
        smaller, bigger, options = (QPushButton(t) for t in ("A−", "A+", " Opciones"))
        smaller.setToolTip("Letra más pequeña")
        bigger.setToolTip("Letra más grande")
        options.setIcon(icon("options", "white"))
        options.setIconSize(QSize(18, 18))
        minimize = WindowButton("minimize", "Minimizar")
        self.maximize_button = WindowButton("maximize", "Maximizar")
        close = WindowButton("close", "Cerrar")
        close.setObjectName("close")
        minimize.clicked.connect(self.showMinimized)
        self.maximize_button.clicked.connect(self._toggle_maximized)
        smaller.clicked.connect(lambda: self._resize_font(-2))
        bigger.clicked.connect(lambda: self._resize_font(2))
        close.clicked.connect(self.close)
        options.setMenu(self._build_menu())
        for button in (self.controls_button, smaller, bigger, options):
            bar.addWidget(button)
        bar.addSpacing(10)
        for button in (minimize, self.maximize_button, close):
            bar.addWidget(button)
        return header

    def _build_controls(self) -> QWidget:
        """A la izquierda, qué se traduce; a la derecha, cómo se oye."""
        self.mode_buttons: dict[str, ModeButton] = {}
        group = QButtonGroup(self)
        modes = QHBoxLayout()
        modes.setSpacing(8)
        for mode, (label, drawing) in MODES.items():
            button = ModeButton(label, drawing)
            button.clicked.connect(lambda _on, m=mode: self._choose_mode(m))
            group.addButton(button)
            modes.addWidget(button, 1)
            self.mode_buttons[mode] = button
        self.hint = self._caption("", "hint")
        self.hint.setWordWrap(True)

        self.input_caption = self._caption("")
        self.input_box = DeviceBox("Aparato que se escucha")
        self.input_box.opening.connect(self._input_opening)
        self.input_box.activated.connect(lambda _i: self._device_chosen())
        self.face_button = self._plain("Vista para dos", "Cada persona lee en su idioma, en su mitad de la ventana",
                                       lambda: self._face(True))
        self.language_box = DeviceBox("Idioma en el que oyes y lees la traducción")
        self.language_box.setObjectName("language")
        for code, name in LANGUAGES.items():
            self.language_box.addItem(f"Oír en {name.lower()}", code)
        self.language_box.activated.connect(lambda _i: self._choose_language(self.language_box.currentData()))
        self.direction_box = DeviceBox("De qué idioma a cuál se traduce lo que escribes")
        self.direction_box.setObjectName("language")
        for name, code in DIRECTIONS:
            self.direction_box.addItem(name, code)
        self.direction_box.activated.connect(lambda _i: self._translate_written() if self.input_text.toPlainText().strip() else None)
        self.output_box = DeviceBox("Por dónde se oye la traducción")
        self.output_box.opening.connect(self._load_outputs)
        self.output_box.activated.connect(lambda _i: self._output_chosen())
        self.test_button = self._plain("Probar", "Dice una frase por la salida elegida", self._test_voice)
        self.spoken = LevelBar()

        what = QVBoxLayout()
        what.setSpacing(4)
        what.addLayout(modes)
        what.addWidget(self.hint)
        what.addStretch(1)
        what.addWidget(self.input_caption)
        source = QHBoxLayout()
        source.addWidget(self.input_box, 1)
        source.addWidget(self.face_button)
        what.addLayout(source)

        card = QFrame()
        card.setObjectName("card")
        how = QVBoxLayout(card)
        how.setContentsMargins(12, 8, 12, 12)
        how.setSpacing(4)
        how.addWidget(self._caption("Idioma de la traducción"))
        how.addWidget(self.language_box)
        how.addWidget(self.direction_box)
        how.addSpacing(4)
        how.addWidget(self._caption("La voz suena por"))
        output = QHBoxLayout()
        output.addWidget(self.output_box, 1)
        output.addWidget(self.test_button)
        how.addLayout(output)
        how.addSpacing(4)
        how.addWidget(self.spoken)

        self.controls = QWidget()
        row = QHBoxLayout(self.controls)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        row.addLayout(what, 4)
        row.addWidget(card, 3)
        return self.controls

    def _caption(self, text: str, name: str = "caption") -> QLabel:
        label = QLabel(text)
        label.setObjectName(name)
        return label

    def _plain(self, text: str, tip: str, action) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("plain")
        button.setToolTip(tip)
        button.clicked.connect(lambda _on=False: action())
        return button

    def _build_faces(self) -> QWidget:
        """Dos personas ante la misma pantalla: a la izquierda lee la otra, a la derecha tú."""
        self.faces = QWidget()
        row = QHBoxLayout(self.faces)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.face_texts = []
        for _side in range(2):
            card = QFrame()
            card.setObjectName("card")
            text = Reader()
            box = QVBoxLayout(card)
            box.setContentsMargins(12, 10, 6, 10)
            box.addWidget(text)
            row.addWidget(card, 1)
            self.face_texts.append(text)
        self.faces.hide()
        return self.faces

    def _build_writing(self) -> QWidget:
        """A la izquierda se escribe y a la derecha sale la traducción."""
        self.writing = QWidget()
        row = QHBoxLayout(self.writing)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.input_text = QPlainTextEdit()
        self.input_text.setPlaceholderText("Escribe o pega aquí")
        self.input_text.setAccessibleName("Texto que quieres traducir")
        self.input_text.setTabChangesFocus(True)
        self.output_text = Reader()
        self.output_text.setAccessibleName("Traducción")
        self.output_text.welcome.setText("Aquí saldrá la traducción. Puede tener errores: confirma lo importante.")
        for keys in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(keys), self.input_text, self._translate_written, context=Qt.ShortcutContext.WidgetShortcut)
        self.paste_button = self._plain("Pegar", "Pega lo que tengas copiado", self.input_text.paste)
        self.erase_button = self._plain("Borrar", "Borra el texto y su traducción", self._erase_written)
        self.say_button = self._plain("Oír", "Dice la traducción por la salida elegida", self._say_written)
        self.copy_button = self._plain("Copiar", "Copia la traducción", lambda: self._copy(self._written[0]))
        for text, buttons in ((self.input_text, (self.paste_button, self.erase_button)),
                              (self.output_text, (self.say_button, self.copy_button))):
            card = QFrame()
            card.setObjectName("card")
            box = QVBoxLayout(card)
            box.setContentsMargins(10, 8, 10, 10)
            box.setSpacing(6)
            box.addWidget(text, 1)
            bar = QHBoxLayout()
            bar.setSpacing(8)
            for button in buttons:
                bar.addWidget(button)
            bar.addStretch(1)
            box.addLayout(bar)
            row.addWidget(card, 1)
        self.output_text.welcome.setStyleSheet("font-size: 13px")
        self._size_writing()
        self._show_written("", "en")
        self.writing.hide()
        return self.writing

    def _build_footer(self) -> QHBoxLayout:
        self.toggle_button = QPushButton("Iniciar")
        self.toggle_button.setObjectName("start")
        self.toggle_button.setMinimumWidth(130)
        self.toggle_button.setToolTip("Iniciar o pausar (Ctrl+Alt+P)")
        self.toggle_button.clicked.connect(self.toggle)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.heard = LevelBar()
        self.leave_button = self._plain("Salir de la vista para dos", "Vuelve a la pantalla normal", lambda: self._face(False))
        self.leave_button.hide()
        right = QVBoxLayout()
        right.setSpacing(6)
        right.addStretch(1)
        right.addWidget(self.status)
        right.addWidget(self.heard)
        right.addStretch(1)
        footer = QHBoxLayout()
        footer.setSpacing(14)
        footer.addWidget(self.toggle_button)
        footer.addLayout(right, 1)
        footer.addWidget(self.leave_button)
        footer.addWidget(QSizeGrip(self), 0, Qt.AlignmentFlag.AlignBottom)
        return footer

    def _toggle_controls(self) -> None:
        self._hidden = not self._hidden
        self._arrange()

    def _arrange(self) -> None:
        """Enseña solo lo que toca en cada momento."""
        self.controls.setHidden(self._hidden or self._facing)
        self.controls_button.setHidden(self._facing)
        self.controls_button.setText(" Mostrar ajustes" if self._hidden else " Ocultar ajustes")
        self.controls_button.setIcon(icon("more" if self._hidden else "less", "white"))
        self.controls_button.setToolTip("Vuelve a mostrar los botones" if self._hidden else "Deja más sitio para leer")
        writing = self._config.writing
        self.text.setHidden(self._facing or writing)
        self.writing.setHidden(not writing)
        self.heard.setHidden(writing)
        self.language_box.setHidden(writing)
        self.direction_box.setHidden(not writing)
        for widget in (self.input_caption, self.input_box):
            widget.setHidden(writing)
        if not self._running:
            self.toggle_button.setText("Traducir" if writing else "Iniciar")
        self.toggle_button.setToolTip("Traducir (Ctrl+Intro)" if writing else "Iniciar o pausar (Ctrl+Alt+P)")
        self.faces.setHidden(not self._facing)
        self.leave_button.setHidden(not self._facing)
        self._fit()

    def _fit(self) -> None:
        """Sin los ajustes, la ventana puede ser pequeña y quedar flotando sobre un vídeo."""
        small = self._hidden or self._facing
        self.setMinimumSize(700 if small else 780, (240 if small else 420) + (60 if self._config.writing else 0))

    def _face(self, on: bool) -> None:
        self._facing = on
        self._arrange()
        self._render()

    @property
    def mode(self) -> str:
        if self._config.writing:
            return WRITE
        return TALK if self._config.conversation else self._config.source

    @property
    def source(self) -> str:
        """Lo que se escucha. Una conversación siempre va por el micrófono."""
        return MIC if self._config.conversation else self._config.source

    def _show_mode(self) -> None:
        mode, theirs = self.mode, LANGUAGES[other(self._config.language)].lower()
        self.mode_buttons[mode].setChecked(True)
        self._arrange()
        self.language_box.setCurrentIndex(self.language_box.findData(self._config.language))
        if mode == TALK:
            output = self._output_for(other(self._config.language))
            where = f" La otra persona oye el {theirs} por «{output or 'la salida de Windows'}»." if output is not None else ""
            self.hint.setText(f"Hablen por turnos.{where}")
        elif mode == WRITE:
            self.hint.setText("Traduce un mensaje, un correo o cualquier texto. Reconoce solo si está en español o en inglés.")
        else:
            self.hint.setText(f"Traduce a quien habla {theirs} cerca de ti." if mode == MIC
                              else f"Traduce el {theirs} que suena en YouTube, Zoom y otros programas.")
        self.input_caption.setText("El vídeo suena por" if mode == SYSTEM else "Micrófono que se escucha")
        self.face_button.setHidden(mode != TALK)

    def _change(self, **values) -> None:
        """Cambia lo que se traduce sin dejar de escuchar."""
        was_running, heard = self._running, self._config.heard
        if was_running:
            self._stop()
        for name, value in values.items():
            setattr(self._config, name, value)
        self._save_config()
        if not self._config.conversation and self._facing:
            self._face(False)
        if self._config.heard != heard:
            self._replace_engine()
        self._load_devices()
        self._show_mode()
        self._render()
        if was_running and not self._config.writing:
            self._start()
        self._warn_same_device()

    def _choose_mode(self, mode: str) -> None:
        if mode == self.mode:
            return
        if mode == WRITE:
            self._change(writing=True)
            self.input_text.setFocus()
        elif mode == TALK:
            self._change(writing=False, conversation=True)
        else:
            self._change(writing=False, conversation=False, source=mode)

    def _choose_language(self, language: str) -> None:
        if language != self._config.language:
            self._change(language=language)

    def _update_meters(self) -> None:
        peak, self._peak = self._peak, 0.0
        # Raíz cuadrada: la voz normal ocupa media barra en vez de un hilo.
        self.heard.set_level(peak ** 0.5 if self._running else 0.0)
        speaking = self._player.speaking
        self.spoken.set_level(0.7 if speaking else 0.0)
        if self._quieter:
            self._quieter.set(speaking and self._running and self.source == SYSTEM and self._config.lower_video)
        self.say_button.setText("Parar" if speaking and self._config.writing else "Oír")
        waiting = speaking and self._running and self._current is not None and self._hears_voice()
        if waiting != self._waiting:
            self._waiting = waiting
            self._paint_status()

    def _build_menu(self) -> QMenu:
        self.menu = menu = QMenu(self)
        self.actions_by_option = {}
        for option, label in (
            ("show_english", "Mostrar el texto original"),
            ("keep_transcript", "Guardar la conversación en .txt"),
            ("mute_while_speaking", "No escuchar mientras habla la voz"),
            ("lower_video", "Bajar el vídeo mientras habla la voz"),
        ):
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(getattr(self._config, option))
            action.toggled.connect(lambda on, name=option: self._set_option(name, on))
            self.actions_by_option[option] = action
        self._add_choices(menu.addMenu("Precisión"), MODELS, self._config.whisper_model, self._change_model)
        self._add_choices(menu.addMenu("Velocidad de la voz"), VOICE_SPEEDS, self._config.voice_speed,
                          lambda speed: self._set_option("voice_speed", speed))
        self.voice_menus = {}
        for language, name in LANGUAGES.items():
            self.voice_menus[language] = voices = menu.addMenu(f"Voz en {name.lower()}")
            voices.aboutToShow.connect(lambda code=language: self._fill_voices(code))
        self.other_menu = menu.addMenu("Bocina para la otra persona")
        self.other_menu.aboutToShow.connect(self._fill_other)
        menu.addAction("Instalar más voces", lambda: QDesktopServices.openUrl(QUrl("ms-settings:speech")))
        menu.addSeparator()
        self.phrase_actions = [
            menu.addAction("Copiar la conversación", self._copy_all),
            menu.addAction("Guardar una copia…", self._save_copy),
            menu.addAction("Borrar la conversación", self._clear),
        ]
        menu.aboutToShow.connect(lambda: [a.setEnabled(bool(self._finals)) for a in self.phrase_actions])
        menu.addSeparator()
        menu.addAction("Abrir la carpeta de conversaciones", self._open_folder)
        menu.addAction("Buscar dispositivos de nuevo", self._refresh_devices)
        menu.addAction("Abrir la carpeta del registro de errores", self._open_log_folder)
        return menu

    def _add_choices(self, menu: QMenu, choices, current, choose) -> None:
        group = QActionGroup(self)
        for value, label in choices:
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(value == current)
            action.triggered.connect(lambda _on, v=value: choose(v))
            group.addAction(action)

    def _fill_voices(self, language: str) -> None:
        """Al elegir una voz se oye una muestra."""
        menu, chosen = self.voice_menus[language], getattr(self._config, VOICE_NAMES[language])
        menu.clear()
        names = self._voice.voices(language)
        if chosen and chosen not in names:
            names.append(chosen)
        self._add_choices(menu, [("", "Predeterminada"), *((n, n) for n in names)], chosen,
                          lambda name: self._choose_voice(language, name))

    def _choose_voice(self, language: str, name: str) -> None:
        self._set_option(VOICE_NAMES[language], name)
        if self._config.speak:
            self._quiet()
            self._say(TEST_PHRASES[language], language, self._config.voice_speed)

    def _fill_other(self) -> None:
        self.other_menu.clear()
        chosen = self._config.other_output
        names = [*self._player.outputs()]
        if chosen and chosen not in names:
            names.append(chosen)
        self._add_choices(self.other_menu, [("", "Automático"), *((n, n) for n in names)], chosen, self._choose_other)

    def _choose_other(self, name: str) -> None:
        self._quiet()
        self._set_option("other_output", name)
        self._show_mode()

    # --- texto escrito ---

    def _translate_written(self) -> None:
        text = self.input_text.toPlainText().strip()
        if not text:
            self.input_text.setFocus()
            return self._show_status(WRITE_HELP)
        if len(text) > MAX_LETTERS:
            return self._show_status(f"El texto es muy largo. Traduce hasta {MAX_LETTERS} letras cada vez.", error=True)
        if not self._agree_to_download():
            return
        if self._writer is None:
            self._writer = self._make_writer(lambda event: self._written_event.emit(event), self._config)
        self._quiet()
        self._show_written("", "en")
        self._show_status("Traduciendo… La primera vez prepara el traductor y tarda un poco más.")
        self._write_turn = self._writer.translate(text, self.direction_box.currentData(), self._config.language)

    def _on_written(self, event) -> None:
        if isinstance(event, Status):
            return self._show_status(event.message, event.error)
        if event.turn != self._write_turn:
            return
        self._show_written(event.text, event.source)
        if event.done:
            names = (LANGUAGES[c].lower() for c in (event.source, other(event.source)))
            self._show_status("Traducido del {} al {}.".format(*names))

    def _show_written(self, text: str, source: str) -> None:
        self._written = text, source
        self.output_text.setPlainText(text)
        for button in (self.say_button, self.copy_button):
            button.setEnabled(bool(text))

    def _erase_written(self) -> None:
        self._write_turn = -1
        if self._writer:
            self._writer.cancel()
        self._quiet()
        self.input_text.clear()
        self._show_written("", "en")
        self._show_status(WRITE_HELP)
        self.input_text.setFocus()

    def _say_written(self) -> None:
        if self._player.speaking:
            return self._quiet()
        self._quiet()
        text, source = self._written
        self._say(text, other(source), self._config.voice_speed)

    # --- las frases ---

    def _repeat(self, index: int) -> None:
        """Al tocar una frase se vuelve a oír."""
        if index >= len(self._finals):
            return
        if not self._config.speak:
            return self._show_notice("Elige una salida para oír la voz.")
        self._quiet()
        subtitle = self._finals[index]
        target = other(subtitle.source)
        self._say(subtitle.spanish if target == "es" else subtitle.english, target, self._config.voice_speed)

    def _phrase_menu(self, position) -> None:
        menu, link, selected = QMenu(self), self.text.anchorAt(position), self.text.textCursor().selectedText()
        if selected:
            menu.addAction("Copiar lo seleccionado", self.text.copy)
        if link:
            index = int(link)
            menu.addAction("Copiar esta frase", lambda: self._copy(self._as_text(self._finals[index:index + 1])))
            menu.addAction("Volver a oírla", lambda: self._repeat(index))
        if self._finals:
            menu.addAction("Copiar la conversación", self._copy_all)
            menu.exec(self.text.viewport().mapToGlobal(position))

    @staticmethod
    def _as_text(rows: list[Subtitle]) -> str:
        """Primero lo que se dijo y debajo la traducción."""
        return "\n\n".join(
            f"{s.english}\n{s.spanish}" if s.source == "en" else f"{s.spanish}\n{s.english}" for s in rows)

    def _copy(self, text: str) -> None:
        QApplication.clipboard().setText(text)
        self._show_notice("Copiado.", error=False)

    def _copy_all(self) -> None:
        self._copy(self._as_text(self._finals))

    def _save_copy(self) -> None:
        path, _kind = QFileDialog.getSaveFileName(self, "Guardar una copia", "Conversación.txt", "Texto (*.txt)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig") as file:
                file.write(self._as_text(self._finals))
            self._show_notice("Copia guardada.", error=False)
        except OSError as exc:
            self._show_notice(f"No se pudo guardar: {exc}")

    def _clear(self) -> None:
        if self._ask("¿Borrar la conversación?", "Se borra lo que se ve en pantalla. Los archivos .txt guardados no se borran.",
                     "Borrar", "Cancelar"):
            self._quiet()
            self._finals, self._partial = [], None
            self._following = True
            self._render()

    def _ask(self, title: str, text: str, yes: str, no: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Question, "Traductor en vivo", title, parent=self)
        box.setInformativeText(text)
        accept = box.addButton(yes, QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton(no, QMessageBox.ButtonRole.RejectRole))
        box.exec()
        return box.clickedButton() is accept

    # --- opciones ---

    def _set_option(self, name: str, value) -> None:
        setattr(self._config, name, value)
        self._save_config()
        if name == "show_english":
            self._render()
        elif name == "keep_transcript" and value:
            self._show_notice(PRIVACY)

    def _save_config(self) -> None:
        try:
            self._save(self._config)
        except OSError as exc:
            self._show_status(f"No se pudieron guardar los ajustes: {exc}", error=True)

    def _change_model(self, model: str) -> None:
        if model == self._config.whisper_model:
            return
        was_running = self._running
        if was_running:
            self._stop()
        self._set_option("whisper_model", model)
        self._replace_engine()
        if was_running:
            self._start()

    def _replace_engine(self) -> None:
        self._engine.close()
        self._keep_partial()
        self._new_engine()

    def _new_engine(self) -> None:
        # Los avisos de un motor ya reemplazado se ignoran.
        self._generation += 1
        generation = self._generation
        self._engine = self._make_engine(lambda e: self.event_received.emit((generation, e)), self._config)

    def _resize_font(self, delta: int) -> None:
        self._set_option("font_size", min(60, max(14, self._config.font_size + delta)))
        self._size_writing()
        self._render()

    def _size_writing(self) -> None:
        for text in (self.input_text, self.output_text):
            text.setStyleSheet(f"font-size: {max(14, self._config.font_size * 3 // 4)}px")

    def _open_folder(self) -> None:
        self._transcript.folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._transcript.folder)))

    def _open_log_folder(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_DIR)))

    # --- salida de la voz ---

    def _load_outputs(self) -> None:
        self._outputs = names = list(self._player.outputs())
        chosen = self._config.voice_output if self._config.speak else NO_VOICE_OUTPUT
        box = self.output_box
        box.clear()
        box.addItem("Sin voz (solo subtítulos)", NO_VOICE_OUTPUT)
        box.addItem("Automático", "")
        # Si la elegida está desconectada ahora mismo, se conserva la elección.
        for name in [*names, chosen] if chosen and chosen not in names else names:
            box.addItem(name, name)
        values = [box.itemData(i) for i in range(box.count())]
        box.setCurrentIndex(values.index(chosen))
        self.test_button.setEnabled(self._config.speak)
        self._show_mode()

    def _on_outputs_changed(self) -> None:
        before = self._outputs[0] if self._outputs else ""  # la que usa «Automático»
        self._load_outputs()
        automatic = self._config.speak and not self._config.voice_output
        if self._running and automatic and HEADPHONES.search(before) and before not in self._outputs:
            self._stop("Se desconectaron los audífonos. Pausé para que nadie más oiga la voz. "
                       "Pulsa Iniciar para seguir.", error=True)

    def _output_for(self, language: str) -> str | None:
        """Por dónde se dice cada idioma: None es «sin voz» y vacío, la salida de Windows.

        En una conversación, la otra persona oye el suyo por la bocina.
        """
        if self._config.writing:  # aquí la voz solo suena si pulsas «Oír»
            return self._config.voice_output
        if not self._config.speak:
            return None
        if not self._config.conversation or language == self._config.language:
            return self._config.voice_output
        if self._config.other_output in self._outputs:
            return self._config.other_output
        loud = [name for name in self._outputs if not HEADPHONES.search(name)]
        return next((name for name in loud if SPEAKERS.search(name)), loud[0] if loud else "")

    def _output_chosen(self) -> None:
        """Cambiar la salida no toca la entrada: se sigue escuchando sin cortes."""
        output = self.output_box.currentData()
        self._quiet()
        self._config.speak = output is not NO_VOICE_OUTPUT
        self._config.voice_output = output or ""
        self._save_config()
        self.test_button.setEnabled(self._config.speak)
        self._show_mode()
        self._warn_same_device()

    def _quiet(self) -> None:
        self._voice.silence()
        self._player.stop()

    def _say(self, text: str, language: str, speed: int) -> None:
        self._voice.say(text, language, speed, getattr(self._config, VOICE_NAMES[language]))

    def _test_voice(self) -> None:
        self._quiet()
        name = self._config.voice_output or "la salida de Windows"
        self._show_notice(f"Probando la voz por «{name}». Si no la oyes, elige otra salida.", error=False)
        self._say(TEST_PHRASES[self._config.language], self._config.language, self._config.voice_speed)

    def _on_voice_ready(self, turn: int, pcm: bytes, language: str) -> None:
        output = self._output_for(language)
        if turn == self._voice.turn and output is not None:
            self._player.play(pcm, VOICE_RATE, output, language)

    def _warn_same_device(self) -> None:
        device = self._selected()
        output = self._config.voice_output or (self._outputs[0] if self._outputs else "")
        if (self._config.speak and not self._config.writing and self._config.mute_while_speaking and device and device.kind == SYSTEM
                and same_device(output, device.name)):
            self._show_notice(SAME_DEVICE)
        elif self._message[0] == SAME_DEVICE:  # ya está resuelto: el aviso sobra
            self._notice_until = 0.0
            if self._running:
                self._show_status("Escuchando…")
            else:
                self._update_start_button()

    # --- dispositivos ---

    def _input_opening(self) -> None:
        # Buscar aparatos nuevos corta la captura, así que solo se hace en pausa.
        if not self._running:
            self._inputs.refresh()
            self._load_devices()

    def _selected(self):
        """Aparato elegido para lo que se escucha ahora, o None."""
        return self.input_box.currentData()

    def _load_devices(self) -> None:
        try:
            devices = self._inputs.devices(self.source)
        except AudioError:
            devices = []
        self.input_box.clear()
        for device in devices:
            self.input_box.addItem(device.name, device)
        # Si el aparato guardado no está conectado se usa el predeterminado, sin olvidar la elección.
        saved = self._config.mic_device if self.source == MIC else self._config.system_device
        if devices:
            self.input_box.setCurrentIndex(max(0, self.input_box.findText(saved)))
        self._update_start_button()

    def _update_start_button(self) -> None:
        if self._config.writing:
            self.toggle_button.setEnabled(True)
            return self._show_status(WRITE_HELP)
        available = self._selected() is not None
        self.toggle_button.setEnabled(available or self._running)
        if self._running:
            return
        if not available:
            what = "un micrófono" if self.source == MIC else "una salida de audio"
            self._show_status(
                f"No encontré {what}. Conéctalo y elige Opciones → Buscar dispositivos de nuevo.", error=True)
        elif self.mode == TALK:
            self._show_status("Pulsa Iniciar y hablen por turnos.")
        elif self.mode == SYSTEM:
            self._show_status("Pulsa Iniciar y pon a sonar el vídeo. Puede estar en cualquier ventana.")
        else:
            mine, theirs = (LANGUAGES[c].lower() for c in (self._config.language, other(self._config.language)))
            self._show_status(f"Pulsa Iniciar para traducir del {theirs} al {mine}.")

    def _refresh_devices(self) -> None:
        if self._running:
            self._stop()
        self._inputs.refresh()
        self._load_devices()
        self._load_outputs()

    def _device_chosen(self) -> None:
        self._set_option("mic_device" if self.source == MIC else "system_device", self.input_box.currentText())
        if self._running and self._selected() != self._current:
            self._stop()
            self._start()
        self._warn_same_device()

    # --- escuchar y pausar ---

    def toggle(self) -> None:
        if self._config.writing:
            self._translate_written()
        elif self._running:
            self._stop()
        elif self.toggle_button.isEnabled():
            self._start()

    def _start(self) -> None:
        device = self._selected()
        if device is None:
            return
        if not self._agree_to_download():
            return
        if not self._open(device):
            return
        self._running = True
        self.toggle_button.setText("Pausar")
        restyle(self.toggle_button, "running", True)
        self._watchdog.start()
        self._engine.start()

    def _agree_to_download(self) -> bool:
        megabytes = self._download(self._config)
        return not megabytes or self._ask(
            f"Descargar {megabytes} MB", "Solo hace falta la primera vez. Ahora mismo usas una conexión con datos "
            "limitados: es mejor con wifi.", "Descargar ahora", "Esperar al wifi")

    def _open(self, device) -> bool:
        try:
            self._inputs.open(device, self._engine.sample_rate, self._on_audio)
        except AudioError as exc:
            self._show_status(str(exc), error=True)
            return False
        self._current = device
        self._sound_at, self._silence_told = time.monotonic(), False
        return True

    def _stop(self, message: str = "En pausa.", error: bool = False) -> None:
        self._running = False
        self._reconnecting = False
        self._watchdog.stop()
        self._inputs.stop()
        self._engine.pause()
        self._quiet()
        self.toggle_button.setText("Iniciar")
        restyle(self.toggle_button, "running", False)
        self._show_status(message, error)

    def _on_audio(self, samples: np.ndarray) -> None:
        """Llega desde el hilo de audio."""
        if len(samples):
            loud = float(np.abs(samples).max())
            self._peak = max(self._peak, loud)
            if loud > 0.0005:
                self._sound_at, self._silence_told = time.monotonic(), False
        if self._player.speaking and self._hears_voice():
            samples = np.zeros_like(samples)
        self._engine.push_audio(samples)

    def _hears_voice(self) -> bool:
        """¿La captura actual oiría la voz de la propia app?"""
        if not self._config.mute_while_speaking:
            return False
        output, device = self._player.current_output, self._current
        if device.kind == SYSTEM:
            return same_device(output, device.name)
        return not HEADPHONES.search(output)  # con audífonos el micrófono no oye la voz

    def _check_device(self) -> None:
        if not self._reconnecting:
            if not self._inputs.lost():
                if self._current.kind == SYSTEM and time.monotonic() - self._sound_at > self.SILENT:
                    self._find_video()
                return
            self._reconnecting = True
        self._show_status(f"Se perdió «{self._current.name}». Reconectando…", error=True)
        self._inputs.refresh()
        try:
            devices = self._inputs.devices(self._current.kind)
        except AudioError:
            return
        match = next((d for d in devices if d.name == self._current.name), None)
        if match and self._open(match):
            self._reconnecting = False
            self._load_devices()
            self.input_box.setCurrentIndex(self.input_box.findText(match.name))
            self._show_status("Escuchando…")

    def _find_video(self) -> None:
        """No llega nada: quizá el vídeo suena por otro aparato."""
        names, since = self._playing(), self._sound_at
        if names and names != self._searched and not any(same_device(n, self._current.name) for n in names):
            for refreshed in (False, True):  # un aparato recién conectado solo aparece al actualizar la lista
                if refreshed:
                    self._inputs.refresh()
                try:
                    devices = self._inputs.devices(SYSTEM)
                except AudioError:
                    devices = []
                match = next((d for d in devices if any(same_device(n, d.name) for n in names)), None)
                if match:
                    break
            again = match or next((d for d in devices if d.name == self._current.name), None)
            if again is None or not self._open(again):
                self._reconnecting = True  # se reintenta cada segundo
                return
            if match:
                self._config.system_device = match.name
                self._save_config()
                self._load_devices()
                self._show_notice(f"El vídeo suena por «{match.name}». Ya lo escucho.", error=False)
                self._warn_same_device()
                return
            self._searched, self._sound_at = names, since
        if not self._silence_told and time.monotonic() - self._sound_at > self.TELL_SILENCE:
            self._silence_told = True
            self._show_notice("No llega sonido. Pon el vídeo a sonar y revisa que no esté en silencio.")

    # --- avisos del motor y de la voz ---

    def _on_event(self, message) -> None:
        generation, event = message
        if generation != self._generation:
            return
        if isinstance(event, Status):
            if event.error and self._running:
                self._stop(event.message, error=True)
            elif self._running or event.error:
                self._show_status(event.message, event.error)
            return
        if event.final:
            self._add_final(event)
            target = other(event.source)
            if self._running and self._config.speak:
                text = event.spanish if target == "es" else event.english
                self._say(text, target, self._pace.next(self._config.voice_speed, self._player.behind))
        else:
            self._partial = event
        if self._running and not self._reconnecting and time.monotonic() > self._notice_until:
            self._show_status(f"Escuchando · retraso {event.latency:.1f} s")
        self._render()

    def _add_final(self, subtitle: Subtitle) -> None:
        self._finals = [*self._finals, subtitle][-self.HISTORY:]
        self._partial = None
        if self._config.keep_transcript:
            try:
                self._transcript.add(subtitle.english, subtitle.spanish, subtitle.source)
            except OSError as exc:
                self.actions_by_option["keep_transcript"].setChecked(False)
                self._stop(f"No se pudo guardar la conversación: {exc}", error=True)

    def _keep_partial(self) -> None:
        """Conserva la última frase si el motor se cierra antes de terminarla."""
        if self._partial:
            self._add_final(self._partial)
            self._render()

    def _on_voice_failed(self, message: str, language: str) -> None:
        if language == self._config.language:  # si falta la voz de la otra persona, la tuya sigue
            self._set_option("speak", False)
            self._load_outputs()
        self._show_notice(message)

    def _show_notice(self, message: str, error: bool = True) -> None:
        """Aviso que se mantiene unos segundos aunque siga la traducción."""
        self._notice_until = time.monotonic() + self.NOTICE_SECONDS
        self._show_status(message, error)

    def _render(self) -> None:
        rows = [*self._finals, self._partial] if self._partial else self._finals
        if self._facing:
            for text, language in zip(self.face_texts, (other(self._config.language), self._config.language), strict=True):
                text.welcome.setText(FACE_WELCOME[language])
                text.setHtml("".join(self._face_row(s, language) for s in rows[-30:]))
                text.verticalScrollBar().setValue(text.verticalScrollBar().maximum())
        size = self._config.font_size
        small = max(11, size // 2)
        html = []
        for i, subtitle in enumerate(rows):
            original, translated = subtitle.english, subtitle.spanish
            if subtitle.source == "es":
                original, translated = translated, original
            align = "right" if subtitle.source == self._config.language else "left"  # lo tuyo, como en un chat
            color = INK if subtitle.final else ORANGE_DARK
            line = f'<span style="font-size:{size}px;color:{color}">{escape(translated)}</span>'
            if subtitle.final:
                line = f'<a href="{i}" style="text-decoration:none;color:{color}">{line}</a>'
            if self._config.show_english:
                line += f'<br><span style="font-size:{small}px;color:{GRAY}">{escape(original)}</span>'
            html.append(f'<p align="{align}" style="margin:0 0 8px 0">{line}</p>')
        bar = self.text.verticalScrollBar()
        position, following = bar.value(), self._following
        self.text.setHtml("".join(html))
        bar.setValue(bar.maximum() if following else position)  # si estás releyendo, no se mueve
        self._scrolled(bar.value())

    def _face_row(self, subtitle: Subtitle, language: str) -> str:
        own = subtitle.source == language  # lo que dijo quien lee va pequeño, a la derecha
        size = max(14, round(self._config.font_size * 0.65)) if own else self._config.font_size
        color = GRAY if own else INK if subtitle.final else ORANGE_DARK
        words = escape(subtitle.english if language == "en" else subtitle.spanish)
        return (f'<p align="{"right" if own else "left"}" style="margin:0 0 10px 0">'
                f'<span style="font-size:{size}px;color:{color}">{words}</span></p>')

    def _scrolled(self, value: int) -> None:
        self._following = value >= self.text.verticalScrollBar().maximum() - 8
        self._place_latest_button()

    def _go_to_latest(self) -> None:
        bar = self.text.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _place_latest_button(self) -> None:
        button = self.latest_button
        button.setVisible(not self._following)
        button.adjustSize()
        button.move((self.text.width() - button.width()) // 2, self.text.height() - button.height() - 4)

    def _show_status(self, message: str, error: bool = False) -> None:
        self._message = message, error
        self._paint_status()

    def _paint_status(self) -> None:
        message, error = self._message
        if self._waiting and not error:
            message = f"{WAIT} · Please wait…" if self._facing else WAIT
        self.status.setText(message)
        self.status.setStyleSheet(f"color: {ERROR if error else GRAY}")

    # --- ventana sin bordes: fondo, arrastre y cierre ---

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        shape = QPainterPath()
        radius = 0 if self.isMaximized() else 14
        shape.addRoundedRect(QRectF(self.rect()), radius, radius)
        painter.setClipPath(shape)
        painter.fillRect(self.rect(), QColor(255, 255, 255, 238))
        painter.fillRect(0, 0, self.width(), self.HEADER, QColor(HEADER_ORANGE))
        painter.setPen(QPen(QColor(ORANGE), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(shape)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        for grip in self._grips:
            grip.setVisible(not self.isMaximized())
            grip.place()
        QTimer.singleShot(0, self._place_latest_button)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            if self.isMaximized():
                self.maximize_button.set_icon("restore", "Restaurar tamaño")
            else:
                self.maximize_button.set_icon("maximize", "Maximizar")

    def _toggle_maximized(self) -> None:
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event) -> None:
        if self._drag is None:
            return
        moved = event.globalPosition().toPoint() - self._drag
        if moved.manhattanLength() >= QApplication.startDragDistance():
            self._drag = None
            self.windowHandle().startSystemMove()  # Windows se encarga: también acopla a los bordes

    def mouseReleaseEvent(self, _event) -> None:
        self._drag = None

    def mouseDoubleClickEvent(self, event) -> None:
        self._drag = None
        if event.position().y() < self.HEADER:
            self._toggle_maximized()

    def closeEvent(self, event) -> None:
        self._generation += 1  # desde aquí se ignoran los avisos del motor
        size = self.normalGeometry().size() if self.isMaximized() else self.size()
        self._config.window_width, self._config.window_height = size.width(), size.height()
        self._save_config()
        self._watchdog.stop()
        self._meters.stop()
        self._player.stop()
        self._keep_partial()
        self._inputs.close()
        self._engine.close()
        if self._writer:
            self._writer.close()
        self._voice.close()
        if self._quieter:
            self._quieter.close()
        super().closeEvent(event)
