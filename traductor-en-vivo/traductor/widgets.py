"""Colores y piezas visuales de la ventana."""
from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QComboBox, QLabel, QPushButton, QSizePolicy, QStyle, QStyleOptionComboBox, QTextBrowser, QToolButton, QVBoxLayout,
    QWidget,
)

ORANGE = "#D97757"
HEADER_ORANGE = "#BB5836"  # el texto blanco se lee bien encima
ORANGE_DARK = "#B4522F"  # naranja con contraste suficiente para texto
INK = "#141413"
GRAY = "#6B6962"
LINE = "#E8E0D8"
SOFT = "#FBEFE9"
ERROR = "#A61B1B"

STYLE = f"""
QWidget {{ color: {INK}; font-family: 'Segoe UI'; font-size: 13px; }}
QToolTip {{ background: white; color: {INK}; border: 1px solid {LINE}; }}
#title {{ color: white; font-size: 16px; font-weight: 600; }}
#header QPushButton {{ color: white; background: transparent; border: 1px solid transparent;
    border-radius: 8px; padding: 5px 11px; font-weight: 600; }}
#header QPushButton:hover {{ background: rgba(255,255,255,50); }}
#header QPushButton:focus {{ border-color: white; }}
#header QPushButton#close:hover {{ background: #C42B1C; }}
#header QPushButton::menu-indicator {{ image: none; }}
#card {{ background: white; border: 1px solid {LINE}; border-radius: 12px; }}
#mode {{ background: white; color: {ORANGE_DARK}; border: 1px solid {ORANGE}; border-radius: 10px;
    padding: 6px 4px; font-weight: 600; }}
#mode:hover {{ background: {SOFT}; }}
#mode:checked {{ background: {ORANGE_DARK}; color: white; border-color: {ORANGE_DARK}; }}
#mode:focus {{ border: 2px solid {INK}; padding: 5px 3px; }}
#plain {{ background: white; color: {ORANGE_DARK}; border: 1px solid {ORANGE};
    border-radius: 8px; padding: 6px 12px; font-weight: 600; }}
#plain:hover {{ background: {SOFT}; }}
#plain:focus {{ border: 2px solid {ORANGE_DARK}; padding: 5px 11px; }}
#plain:disabled {{ color: {GRAY}; border-color: {LINE}; }}
#hint, #caption {{ color: {GRAY}; }}
#caption {{ font-size: 12px; }}
#language {{ font-weight: 600; }}
QMessageBox {{ background: white; }}
QPlainTextEdit {{ background: transparent; border: none; }}
QComboBox {{ background: white; border: 1px solid {LINE}; border-radius: 8px; padding: 6px 26px 6px 10px; }}
QComboBox:hover, QComboBox:focus {{ border-color: {ORANGE}; }}
QComboBox::drop-down {{ border: none; width: 0; }}
QComboBox QAbstractItemView, QMenu {{ background: white; border: 1px solid {LINE};
    selection-background-color: {SOFT}; selection-color: {INK}; }}
QMenu {{ padding: 4px; }}
QMenu::item {{ padding: 6px 26px; }}
QMenu::item:selected {{ background: {SOFT}; }}
QTextBrowser {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {ORANGE}; border-radius: 4px; min-height: 30px; margin: 0 1px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
#latest {{ background: {ORANGE_DARK}; color: white; border: none; border-radius: 14px; padding: 6px 14px;
    font-weight: 600; }}
#start {{ background: {ORANGE_DARK}; color: white; border: 2px solid {ORANGE_DARK}; border-radius: 10px;
    padding: 9px 26px; font-size: 15px; font-weight: 600; }}
#start:hover {{ background: #9C4526; }}
#start:focus {{ border-color: {INK}; }}
#start[running="true"] {{ background: white; color: {ORANGE_DARK}; }}
#start[running="true"]:hover {{ background: {SOFT}; }}
#start:disabled {{ background: {LINE}; border-color: {LINE}; color: {GRAY}; }}
"""


def restyle(widget: QWidget, name: str, value: bool) -> None:
    """Cambia una propiedad que usan los estilos y la aplica al momento."""
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class DeviceBox(QComboBox):
    """Selector que avisa antes de desplegarse, para mostrar los aparatos recién conectados."""

    opening = Signal()

    def __init__(self, tip: str):
        super().__init__()
        self.setToolTip(tip)
        self.setMinimumWidth(100)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)

    def showPopup(self) -> None:
        self.opening.emit()
        super().showPopup()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        option.currentText = self.fontMetrics().elidedText(
            option.currentText, Qt.TextElideMode.ElideRight, self.width() - 40)
        self.style().drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option, painter, self)
        self.style().drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option, painter, self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(ORANGE_DARK), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        x, y = self.width() - 16, self.height() / 2
        painter.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])


class LevelBar(QWidget):
    """Barra de volumen: muestra que de verdad entra o sale sonido."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(5)
        self._level = 0.0

    def set_level(self, level: float) -> None:
        level = max(min(level, 1.0), self._level * 0.8)  # baja con suavidad
        if level < 0.01:
            level = 0.0
        if level != self._level:
            self._level = level
            self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(LINE))
        painter.drawRoundedRect(self.rect(), 2.5, 2.5)
        if self._level:
            painter.setBrush(QColor(ORANGE))
            painter.drawRoundedRect(0, 0, max(5, int(self.width() * self._level)), self.height(), 2.5, 2.5)


ICONS = {
    "mic": "M12,14c1.66,0 3,-1.34 3,-3V5c0,-1.66 -1.34,-3 -3,-3S9,3.34 9,5v6C9,12.66 10.34,14 12,14zM17,11c0,2.76 -2.24,5"
           " -5,5s-5,-2.24 -5,-5H5c0,3.53 2.61,6.43 6,6.92V21h2v-3.08c3.39,-0.49 6,-3.39 6,-6.92H17z",
    "video": "M10,16.5l6,-4.5l-6,-4.5V16.5zM12,2C6.48,2 2,6.48 2,12s4.48,10 10,10s10,-4.48 10,-10S17.52,2 12,2z"
             "M12,20c-4.41,0 -8,-3.59 -8,-8s3.59,-8 8,-8s8,3.59 8,8S16.41,20 12,20z",
    "talk": "M21,6h-2v9H6v2c0,0.55 0.45,1 1,1h11l4,4V7C22,6.45 21.55,6 21,6zM17,12V3c0,-0.55 -0.45,-1 -1,-1H3"
            "C2.45,2 2,2.45 2,3v14l4,-4h10C16.55,13 17,12.55 17,12z",
    "write": "M3,17.25V21h3.75L17.81,9.94l-3.75,-3.75L3,17.25zM20.71,7.04c0.39,-0.39 0.39,-1.02 0,-1.41l-2.34,-2.34"
             "c-0.39,-0.39 -1.02,-0.39 -1.41,0l-1.83,1.83l3.75,3.75L20.71,7.04z",
    "options": "M3,17v2h6v-2H3zM3,5v2h10V5H3zM13,21v-2h8v-2h-8v-2h-2v6H13zM7,9v2H3v2h4v2h2V9H7zM21,13v-2H11v2H21z"
               "M15,9h2V7h4V5h-4V3h-2V9z",
    "less": "M12,8l-6,6l1.41,1.41L12,10.83l4.59,4.58L18,14z",
    "more": "M16.59,8.59L12,13.17L7.41,8.59L6,10l6,6l6,-6z",
}


def icon(name: str, color: str, checked: str | None = None) -> QIcon:
    """Dibujo de un solo color; `checked` es el color cuando el botón está elegido."""
    result = QIcon()
    for state, paint in ((QIcon.State.Off, color), (QIcon.State.On, checked or color)):
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="{paint}" d="{ICONS[name]}"/></svg>'
        picture = QPixmap(72, 72)  # grande, para que se vea nítido en pantallas de mucha resolución
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        QSvgRenderer(QByteArray(svg.encode())).render(painter)
        painter.end()
        result.addPixmap(picture, QIcon.Mode.Normal, state)
    return result


class ModeButton(QToolButton):
    """Botón grande con dibujo encima: qué se quiere traducir."""

    def __init__(self, text: str, drawing: str):
        super().__init__()
        self.setObjectName("mode")
        self.setText(text)
        self.setIcon(icon(drawing, ORANGE_DARK, "white"))
        self.setIconSize(QSize(22, 22))
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)


class Reader(QTextBrowser):
    """Texto para leer, con una explicación mientras está vacío (la de Qt solo enseña la primera línea)."""

    def __init__(self):
        super().__init__()
        self.setOpenLinks(False)
        self.welcome = QLabel(objectName="hint")
        self.welcome.setWordWrap(True)
        self.welcome.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        box = QVBoxLayout(self.viewport())
        box.setContentsMargins(4, 4, 4, 4)
        box.addWidget(self.welcome, 0, Qt.AlignmentFlag.AlignTop)
        self.textChanged.connect(lambda: self.welcome.setVisible(self.document().isEmpty()))


class WindowButton(QPushButton):
    """Botón de ventana con el icono dibujado, para que se vea igual en cualquier Windows."""

    def __init__(self, icon: str, tip: str):
        super().__init__()
        self.setFixedSize(40, 32)
        self.set_icon(icon, tip)

    def set_icon(self, icon: str, tip: str) -> None:
        self.icon_name = icon
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("white"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        x, y = self.width() / 2, self.height() / 2
        if self.icon_name == "minimize":
            painter.drawLine(QPointF(x - 5, y), QPointF(x + 5, y))
        elif self.icon_name == "maximize":
            painter.drawRoundedRect(QRectF(x - 5, y - 5, 10, 10), 1.5, 1.5)
        elif self.icon_name == "restore":
            painter.drawRoundedRect(QRectF(x - 5.5, y - 2.5, 8, 8), 1.5, 1.5)
            painter.drawPolyline([QPointF(x - 2.5, y - 5.5), QPointF(x + 5.5, y - 5.5), QPointF(x + 5.5, y + 2.5)])
        else:
            painter.drawLine(QPointF(x - 5, y - 5), QPointF(x + 5, y + 5))
            painter.drawLine(QPointF(x - 5, y + 5), QPointF(x + 5, y - 5))


class EdgeGrip(QWidget):
    """Zona invisible en un borde o esquina para cambiar el tamaño de la ventana."""

    SIZE = 6

    def __init__(self, window: QWidget, edges: Qt.Edge):
        super().__init__(window)
        self._edges = edges
        sides = {Qt.Edge.LeftEdge, Qt.Edge.RightEdge}
        horizontal = any(e in edges for e in sides)
        vertical = any(e in edges for e in (Qt.Edge.TopEdge, Qt.Edge.BottomEdge))
        if horizontal and vertical:
            falling = (Qt.Edge.LeftEdge in edges) == (Qt.Edge.TopEdge in edges)
            shape = Qt.CursorShape.SizeFDiagCursor if falling else Qt.CursorShape.SizeBDiagCursor
        else:
            shape = Qt.CursorShape.SizeHorCursor if horizontal else Qt.CursorShape.SizeVerCursor
        self.setCursor(shape)

    def place(self) -> None:
        width, height, size = self.window().width(), self.window().height(), self.SIZE
        left, right = Qt.Edge.LeftEdge in self._edges, Qt.Edge.RightEdge in self._edges
        top, bottom = Qt.Edge.TopEdge in self._edges, Qt.Edge.BottomEdge in self._edges
        x = 0 if left else width - size if right else size
        y = 0 if top else height - size if bottom else size
        self.setGeometry(x, y, size if left or right else width - 2 * size,
                         size if top or bottom else height - 2 * size)
        self.raise_()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.window().windowHandle().startSystemResize(self._edges)
