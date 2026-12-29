"""Colores y piezas visuales de la ventana."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QPushButton, QStyle, QStyleOptionComboBox, QVBoxLayout, QWidget,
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
#header QPushButton:checked {{ background: white; color: {ORANGE_DARK}; }}
#header QPushButton#close:hover {{ background: #C42B1C; }}
#header QPushButton::menu-indicator {{ image: none; }}
#card {{ background: white; border: 1px solid {LINE}; border-radius: 12px; }}
#card[active="true"] {{ background: {SOFT}; border: 1px solid {ORANGE}; }}
#card QPushButton {{ background: white; color: {ORANGE_DARK}; border: 1px solid {ORANGE};
    border-radius: 8px; padding: 6px 10px; font-weight: 600; }}
#card QPushButton:hover {{ background: {SOFT}; }}
#card QPushButton:checked {{ background: {ORANGE_DARK}; color: white; border-color: {ORANGE_DARK}; }}
#card QPushButton:focus {{ border: 2px solid {ORANGE_DARK}; padding: 5px 9px; }}
#card QPushButton:disabled {{ background: white; color: {GRAY}; border-color: {LINE}; }}
#cardTitle {{ font-weight: 600; }}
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


class Card(QFrame):
    """Tarjeta con cabecera, selector y barra de volumen. Todas miden lo mismo."""

    def __init__(self, header: list[tuple[QWidget, int]], box: DeviceBox):
        super().__init__()
        self.setObjectName("card")
        self.level = LevelBar()
        top = QHBoxLayout()
        for widget, stretch in header:
            top.addWidget(widget, stretch)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        layout.addLayout(top)
        layout.addWidget(box)
        layout.addWidget(self.level)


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
