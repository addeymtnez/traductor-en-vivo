"""Ventana flotante de subtítulos."""
import re
import time
from html import escape

import numpy as np
from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QActionGroup, QColor, QDesktopServices, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QHBoxLayout, QLabel, QMenu, QPushButton, QSizeGrip, QTextBrowser, QVBoxLayout, QWidget,
)

from .audio import MIC, SYSTEM, AudioError
from .config import DATA_DIR, Config
from .engine_base import Status, Subtitle
from .speech import Pace
from .voice import RATE as VOICE_RATE
from .widgets import (
    ERROR, GRAY, HEADER_ORANGE, INK, ORANGE, ORANGE_DARK, STYLE, Card, DeviceBox, EdgeGrip, WindowButton, restyle,
)

MODELS = [
    ("tiny.en", "Rápido (se equivoca más)"),
    ("base.en", "Equilibrado"),
    ("small.en", "Preciso (más lento)"),
]
VOICE_SPEEDS = [(0, "Pausada"), (2, "Normal"), (4, "Rápida")]


NO_VOICE_OUTPUT = None  # opción «Sin voz» del selector de salida
# Por idioma de la voz: ajustes (se habla, por dónde) y frase de prueba.
VOICE_OPTIONS = {"es": ("speak", "voice_output"), "en": ("speak_english", "english_output")}
TEST_PHRASES = {"es": "Hola. Por aquí vas a oír la traducción.", "en": "Hello. You will hear the translation here."}
PRIVACY = "Se guardará lo que se diga. Pide permiso y no lo uses con datos de clientes."
HEADPHONES = re.compile(
    r"auricular|aud[ií]fono|cascos|headphone|headset|earphone|earbud|airpods|buds|manos libres|hands-?free", re.I
)


def same_device(a: str, b: str) -> bool:
    """Windows a veces recorta los nombres largos."""
    a, b = a.strip().lower(), b.strip().lower()
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


class SubtitleWindow(QWidget):
    # Estas señales llevan los avisos de otros hilos al hilo de la interfaz.
    event_received = Signal(object)
    voice_failed = Signal(str, str)
    hotkey_pressed = Signal()
    hotkey_failed = Signal(str)
    voice_ready = Signal(int, bytes, str)
    HISTORY = 200
    NOTICE_SECONDS = 10
    HEADER = 46

    def __init__(self, make_engine, inputs, voice, player, transcript, config: Config,
                 save=lambda _config: None):
        """`make_engine(on_event, config)` y `voice(on_audio, on_error)` crean el motor y la voz."""
        super().__init__()
        self._make_engine = make_engine
        self._inputs = inputs
        self._transcript = transcript
        self._config = config
        self._save = save
        self._voice = voice(self.voice_ready.emit, self.voice_failed.emit)
        self._player = player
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
        self.voice_failed.connect(self._on_voice_failed)
        self.hotkey_pressed.connect(self.toggle)
        self.hotkey_failed.connect(self._show_notice)
        self.voice_ready.connect(self._on_voice_ready)
        player.notice.connect(self._show_notice)
        player.outputs_changed.connect(self._load_outputs)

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
        self.setMinimumSize(780, 330)
        screen = self.screen().availableSize()
        self.resize(min(config.window_width, screen.width()), min(config.window_height, screen.height()))
        self._watchdog = QTimer(self, interval=1000)
        self._watchdog.timeout.connect(self._check_device)
        self._meters = QTimer(self, interval=60)
        self._meters.timeout.connect(self._update_meters)
        self._meters.start()
        self._new_engine()
        self._load_devices()
        self._load_outputs()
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
        self.text = QTextBrowser()
        self.text.setPlaceholderText("Aquí aparecerá la traducción. Puede tener errores: confirma lo importante.")
        self.latest_button = QPushButton("↓ Ir a lo último", self.text)
        self.latest_button.setObjectName("latest")
        self.latest_button.clicked.connect(self._go_to_latest)
        self.latest_button.hide()
        self._following = True  # se ve lo último, salvo que subas a releer
        bar = self.text.verticalScrollBar()
        bar.valueChanged.connect(self._scrolled)
        bar.rangeChanged.connect(lambda _low, high: bar.setValue(high) if self._following else None)
        body.addWidget(self.text, 1)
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
        self.conversation_button = QPushButton("Conversación")
        self.conversation_button.setToolTip("Dos sentidos por el micrófono: inglés ↔ español, hablando por turnos")
        self.conversation_button.setCheckable(True)
        self.conversation_button.setChecked(self._config.conversation)
        self.conversation_button.clicked.connect(self._set_conversation)
        self.controls_button = QPushButton("Ocultar controles")
        self.controls_button.setToolTip("Deja solo los subtítulos")
        self.controls_button.clicked.connect(self._toggle_controls)
        smaller, bigger, options = (QPushButton(t) for t in ("A−", "A+", "Opciones"))
        smaller.setToolTip("Letra más pequeña")
        bigger.setToolTip("Letra más grande")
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
        for button in (self.conversation_button, self.controls_button, smaller, bigger, options, minimize, self.maximize_button, close):
            bar.addWidget(button)
        return header

    def _build_controls(self) -> QWidget:
        """Tarjetas iguales. Cada una recuerda su aparato y no toca a las otras."""
        self.controls = QWidget()
        row = QHBoxLayout(self.controls)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.source_buttons: dict[str, QPushButton] = {}
        self.device_boxes: dict[str, DeviceBox] = {}
        self.cards: dict[str, Card] = {}
        group = QButtonGroup(self)
        for kind, label, tip in (
            (MIC, "Micrófono", "Traducir lo que oye el micrófono"),
            (SYSTEM, "Audio del sistema", "Traducir lo que suena en la PC (YouTube, Zoom…)"),
        ):
            button = QPushButton(label)
            button.setToolTip(tip)
            button.setCheckable(True)
            button.setChecked(kind == self.source)
            button.clicked.connect(lambda _on, k=kind: self._choose_source(k))
            group.addButton(button)
            box = DeviceBox("Aparato que se escucha")
            box.opening.connect(self._input_opening)
            box.activated.connect(lambda _i, k=kind: self._device_chosen(k))
            self.source_buttons[kind], self.device_boxes[kind] = button, box
            self.cards[kind] = Card([(button, 1)], box)
            row.addWidget(self.cards[kind], 1)

        self.output_boxes: dict[str, DeviceBox] = {}
        self.test_buttons: dict[str, QPushButton] = {}
        self.output_cards: dict[str, Card] = {}
        self.output_titles: dict[str, QLabel] = {}
        for language in VOICE_OPTIONS:
            box = DeviceBox("Por dónde se oye la traducción")
            box.opening.connect(self._load_outputs)
            box.activated.connect(lambda _i, code=language: self._output_chosen(code))
            title = QLabel()
            title.setObjectName("cardTitle")
            test = QPushButton("Probar")
            test.setToolTip("Dice una frase por la salida elegida")
            test.clicked.connect(lambda _on, code=language: self._test_voice(code))
            self.output_boxes[language], self.test_buttons[language] = box, test
            self.output_titles[language] = title
            self.output_cards[language] = Card([(title, 1), (test, 0)], box)
            row.addWidget(self.output_cards[language], 1)
        self._show_mode()
        self._mark_active_card()
        return self.controls

    def _build_footer(self) -> QHBoxLayout:
        self.toggle_button = QPushButton("Iniciar")
        self.toggle_button.setObjectName("start")
        self.toggle_button.setMinimumWidth(130)
        self.toggle_button.setToolTip("Iniciar o pausar (Ctrl+Alt+P)")
        self.toggle_button.clicked.connect(self.toggle)
        self.status = QLabel()
        self.status.setWordWrap(True)
        footer = QHBoxLayout()
        footer.setSpacing(14)
        footer.addWidget(self.toggle_button)
        footer.addWidget(self.status, 1)
        footer.addWidget(QSizeGrip(self), 0, Qt.AlignmentFlag.AlignBottom)
        return footer

    def _toggle_controls(self) -> None:
        hide = not self.controls.isHidden()
        self.controls.setHidden(hide)
        self.controls_button.setText("Mostrar controles" if hide else "Ocultar controles")

    @property
    def source(self) -> str:
        """Lo que se escucha. Una conversación siempre va por el micrófono."""
        return MIC if self._config.conversation else self._config.source

    def _show_mode(self) -> None:
        talking = self._config.conversation
        self.cards[SYSTEM].setHidden(talking)
        self.output_cards["en"].setHidden(not talking)
        self.output_titles["es"].setText("Oír el español por" if talking else "Oír la traducción por")
        self.output_titles["en"].setText("Oír el inglés por")

    def _set_conversation(self, on: bool) -> None:
        was_running = self._running
        if was_running:
            self._stop()
        self._set_option("conversation", on)
        self.source_buttons[self.source].setChecked(True)
        self._show_mode()
        self._mark_active_card()
        self._replace_engine()
        self._update_start_button()
        if was_running:
            self._start()

    def _mark_active_card(self) -> None:
        for kind, card in self.cards.items():
            restyle(card, "active", kind == self.source)

    def _update_meters(self) -> None:
        peak, self._peak = self._peak, 0.0
        for kind, card in self.cards.items():
            # Raíz cuadrada: la voz normal ocupa media barra en vez de un hilo.
            card.level.set_level(peak ** 0.5 if self._running and kind == self.source else 0.0)
        for language, card in self.output_cards.items():
            heard = self._player.speaking and self._player.current_language == language
            card.level.set_level(0.7 if heard else 0.0)

    def _build_menu(self) -> QMenu:
        menu = QMenu(self)
        self.actions_by_option = {}
        for option, label in (
            ("show_english", "Mostrar el texto original"),
            ("keep_transcript", "Guardar la conversación en .txt"),
            ("mute_while_speaking", "No escuchar mientras habla la voz"),
        ):
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(getattr(self._config, option))
            action.toggled.connect(lambda on, name=option: self._set_option(name, on))
            self.actions_by_option[option] = action
        self._add_choices(menu.addMenu("Precisión"), MODELS, self._config.whisper_model, self._change_model)
        self._add_choices(menu.addMenu("Velocidad de la voz"), VOICE_SPEEDS, self._config.voice_speed,
                          lambda speed: self._set_option("voice_speed", speed))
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
        self._render()

    def _open_folder(self) -> None:
        self._transcript.folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._transcript.folder)))

    def _open_log_folder(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_DIR)))

    # --- salida de la voz ---

    def _load_outputs(self) -> None:
        names = self._player.outputs()
        for language, box in self.output_boxes.items():
            speak, output = (getattr(self._config, option) for option in VOICE_OPTIONS[language])
            chosen = output if speak else NO_VOICE_OUTPUT
            box.clear()
            box.addItem("Sin voz (solo subtítulos)", NO_VOICE_OUTPUT)
            box.addItem("Predeterminada de Windows", "")
            # Si la elegida está desconectada ahora mismo, se conserva la elección.
            for name in [*names, chosen] if chosen and chosen not in names else names:
                box.addItem(name, name)
            values = [box.itemData(i) for i in range(box.count())]
            box.setCurrentIndex(values.index(chosen))
            self.test_buttons[language].setEnabled(speak)

    def _output_chosen(self, language: str) -> None:
        """Cambiar la salida no toca la entrada: se sigue escuchando sin cortes."""
        output = self.output_boxes[language].currentData()
        self._quiet()
        speak_option, output_option = VOICE_OPTIONS[language]
        setattr(self._config, speak_option, output is not NO_VOICE_OUTPUT)
        setattr(self._config, output_option, output or "")
        self._save_config()
        self.test_buttons[language].setEnabled(output is not NO_VOICE_OUTPUT)
        self._warn_same_device()

    def _quiet(self) -> None:
        self._voice.silence()
        self._player.stop()

    def _test_voice(self, language: str) -> None:
        self._quiet()
        name = getattr(self._config, VOICE_OPTIONS[language][1]) or "la salida predeterminada"
        self._show_status(f"Probando la voz por «{name}». Si no la oyes, elige otra salida.")
        self._voice.say(TEST_PHRASES[language], language, self._config.voice_speed)

    def _on_voice_ready(self, turn: int, pcm: bytes, language: str) -> None:
        speak, output = (getattr(self._config, option) for option in VOICE_OPTIONS[language])
        if turn == self._voice.turn and speak:
            self._player.play(pcm, VOICE_RATE, output, language)

    def _warn_same_device(self) -> None:
        device = self._selected()
        if (self._config.speak and self._config.mute_while_speaking and device and device.kind == SYSTEM
                and same_device(self._config.voice_output, device.name)):
            self._show_notice("Entrada y salida son el mismo aparato: mientras habla la voz no se traduce. "
                              "Para evitarlo, elige aparatos distintos.")

    # --- dispositivos ---

    def _input_opening(self) -> None:
        # Buscar aparatos nuevos corta la captura, así que solo se hace en pausa.
        if not self._running:
            self._inputs.refresh()
            self._load_devices()

    def _selected(self):
        """Aparato elegido en la fuente activa, o None."""
        return self.device_boxes[self.source].currentData()

    def _load_devices(self) -> None:
        for kind, box in self.device_boxes.items():
            try:
                devices = self._inputs.devices(kind)
            except AudioError:
                devices = []
            box.clear()
            for device in devices:
                box.addItem(device.name, device)
            # Si el aparato guardado no está conectado se usa el predeterminado, sin olvidar la elección.
            saved = self._config.mic_device if kind == MIC else self._config.system_device
            if devices:
                box.setCurrentIndex(max(0, box.findText(saved)))
        self._update_start_button()

    def _update_start_button(self) -> None:
        available = self._selected() is not None
        self.toggle_button.setEnabled(available or self._running)
        if self._running:
            return
        if available:
            self._show_status("Pulsa Iniciar.")
        else:
            what = "un micrófono" if self.source == MIC else "una salida de audio"
            self._show_status(
                f"No encontré {what}. Conéctalo y elige Opciones → Buscar dispositivos de nuevo.", error=True)

    def _refresh_devices(self) -> None:
        if self._running:
            self._stop()
        self._inputs.refresh()
        self._load_devices()
        self._load_outputs()

    def _choose_source(self, kind: str) -> None:
        if kind == self.source:
            return
        was_running = self._running
        if was_running:
            self._stop()
        self._set_option("source", kind)
        self._mark_active_card()
        self._update_start_button()
        if was_running:
            self._start()
        self._warn_same_device()

    def _device_chosen(self, kind: str) -> None:
        name = self.device_boxes[kind].currentText()
        self._set_option("mic_device" if kind == MIC else "system_device", name)
        if kind != self.source:
            return  # la otra fuente sigue escuchando sin cortes
        if self._running and self._selected() != self._current:
            self._stop()
            self._start()
        self._warn_same_device()

    # --- escuchar y pausar ---

    def toggle(self) -> None:
        if self._running:
            self._stop()
        elif self.toggle_button.isEnabled():
            self._start()

    def _start(self) -> None:
        device = self._selected()
        if device is None or not self._open(device):
            return
        self._running = True
        self.toggle_button.setText("Pausar")
        restyle(self.toggle_button, "running", True)
        self._watchdog.start()
        self._engine.start()

    def _open(self, device) -> bool:
        try:
            self._inputs.open(device, self._engine.sample_rate, self._on_audio)
        except AudioError as exc:
            self._show_status(str(exc), error=True)
            return False
        self._current = device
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
            self._peak = max(self._peak, float(np.abs(samples).max()))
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
            box = self.device_boxes[match.kind]
            box.setCurrentIndex(box.findText(match.name))
            self._show_status("Escuchando…")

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
            target = "es" if event.source == "en" else "en"
            if self._running and getattr(self._config, VOICE_OPTIONS[target][0]):
                text = event.spanish if target == "es" else event.english
                self._voice.say(text, target, self._pace.next(self._config.voice_speed, self._player.behind))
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
        self._set_option(VOICE_OPTIONS[language][0], False)
        self._load_outputs()
        self._show_notice(message)

    def _show_notice(self, message: str) -> None:
        """Aviso que se mantiene unos segundos aunque siga la traducción."""
        self._notice_until = time.monotonic() + self.NOTICE_SECONDS
        self._show_status(message, error=True)

    def _render(self) -> None:
        size = self._config.font_size
        small = max(11, size // 2)
        rows = [(s, INK) for s in self._finals]
        if self._partial:
            rows.append((self._partial, ORANGE_DARK))
        html = []
        for subtitle, color in rows:
            original, translated, align = subtitle.english, subtitle.spanish, "left"
            if subtitle.source == "es":  # lo que dices tú va a la derecha, como en un chat
                original, translated, align = translated, original, "right"
            line = f'<span style="font-size:{size}px;color:{color}">{escape(translated)}</span>'
            if self._config.show_english:
                line += f'<br><span style="font-size:{small}px;color:{GRAY}">{escape(original)}</span>'
            html.append(f'<p align="{align}" style="margin:0 0 8px 0">{line}</p>')
        bar = self.text.verticalScrollBar()
        position, following = bar.value(), self._following
        self.text.setHtml("".join(html))
        bar.setValue(bar.maximum() if following else position)  # si estás releyendo, no se mueve
        self._scrolled(bar.value())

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
        self._voice.close()
        super().closeEvent(event)
