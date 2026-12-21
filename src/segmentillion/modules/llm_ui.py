"""Docimo chat UI widgets, icon system and theme-aware styles."""

import datetime
import logging

from PySide6.QtCore import QByteArray, QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QIcon,
    QKeyEvent,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from segmentillion.modules.llm_common import parseThinkingTags, trl

logger = logging.getLogger(__name__)

# Neutral, Siri-like icon set. SVG bodies are rendered at 2x for crisp HiDPI
# icons; every icon-only button also gets a tooltip + accessible name.
_ICON_SVGS = {
    "send": '<path d="M12 19V5m0 0-6 6m6-6 6 6"/>',
    "stop": '<rect x="7.5" y="7.5" width="9" height="9" rx="1.8" fill="{color}" stroke="none"/>',
    "clear": '<path d="M4 7h16M9 7V5h6v2M6.5 7l1 13h9l1-13"/>',
    "add": '<path d="M12 5v14M5 12h14"/>',
    "delete": '<path d="M4 12h16"/>',
    "load": '<path d="M12 4v11m0 0 4-4m-4 4-4-4M5 20h14"/>',
    "eject": '<path d="M12 4 5 12h14L12 4ZM5 19h14"/>',
    "key": '<circle cx="8" cy="12" r="3.5"/><path d="M11.5 12H20m-2.5 0v3m-2.5-3v2"/>',
    "refresh": '<path d="M20 12a8 8 0 1 1-2.6-5.9M20 4v5h-5"/>',
    "copy": '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 9V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h3"/>',
    "regenerate": '<path d="M20 12a8 8 0 1 1-2.6-5.9M20 4v5h-5"/>',
    "loading": '<path d="M12 3a9 9 0 1 0 9 9"/><path d="M12 3v4"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "minimize": '<path d="M5 12h14"/>',
}

_ICON_CACHE = {}

GHOST_BUTTON_STYLE = (
    "QPushButton{background:transparent;border:none;border-radius:8px;}"
    "QPushButton:hover{background:rgba(255,255,255,18);}"
    "QPushButton:pressed{background:rgba(255,255,255,28);}"
    "QPushButton:disabled{background:transparent;}"
)

PRIMARY_BUTTON_STYLE = (
    "QPushButton{background:#f2f2f4;border:none;border-radius:19px;}"
    "QPushButton:hover{background:#ffffff;}"
    "QPushButton:pressed{background:#dcdce0;}"
    "QPushButton:disabled{background:rgba(255,255,255,40);}"
)

SELECTOR_STYLE = (
    "QComboBox{background:rgba(255,255,255,10);color:#e8e8ec;"
    "border:1px solid rgba(255,255,255,18);border-radius:10px;"
    "padding:3px 10px;font-size:12px;}"
    "QComboBox:hover{background:rgba(255,255,255,16);}"
    "QComboBox::drop-down{border:none;width:18px;}"
    "QComboBox QAbstractItemView{background:#242427;color:#ececef;"
    "border:1px solid rgba(255,255,255,22);"
    "selection-background-color:rgba(255,255,255,28);"
    "selection-color:#ffffff;outline:none;}"
)


def ghost_button_style(theme):
    return (
        "QPushButton{background:transparent;border:none;border-radius:8px;}"
        f"QPushButton:hover{{background:{theme.panel_hover};}}"
        f"QPushButton:pressed{{background:{theme.panel_hover};}}"
        "QPushButton:disabled{background:transparent;}"
    )


def primary_button_style(theme):
    accent = QColor(theme.panel_accent)
    hover = accent.lighter(112).name()
    pressed = accent.darker(112).name()
    return (
        f"QPushButton{{background:{accent.name()};"
        "border:none;border-radius:19px;}"
        f"QPushButton:hover{{background:{hover};}}"
        f"QPushButton:pressed{{background:{pressed};}}"
        f"QPushButton:disabled{{background:{theme.panel_hover};}}"
    )


def selector_style(theme):
    return (
        f"QComboBox{{background:{theme.panel_selector};color:{theme.panel_text};"
        f"border:1px solid {theme.panel_selector_border};border-radius:10px;"
        "padding:3px 24px 3px 10px;font-size:12px;}"
        f"QComboBox:hover{{background:{theme.panel_hover};}}"
        "QComboBox::drop-down{border:none;width:22px;}"
        f"QComboBox QAbstractItemView{{background:{theme.panel_popup};"
        f"color:{theme.panel_text};"
        f"border:1px solid {theme.panel_selector_border};"
        f"selection-background-color:{theme.panel_hover};"
        f"selection-color:{theme.panel_text};outline:none;}}"
    )


def make_svg_icon(name, color="#d9d9de", size=18):
    """Builds a QIcon from the inline SVG set (cached per variant)."""
    cache_key = (name, color, size)
    cached = _ICON_CACHE.get(cache_key)
    if cached is not None:
        return cached
    body = _ICON_SVGS[name].replace("{color}", color)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round">'
        + body
        + "</svg>"
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    scale = 2
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    icon = QIcon(pixmap)
    _ICON_CACHE[cache_key] = icon
    return icon


def make_icon_button(icon_name, tooltip, size=30, icon_size=16, color="#d9d9de"):
    """Icon-only button: no text, hover tooltip, accessible name."""
    button = QPushButton()
    button.setIcon(make_svg_icon(icon_name, color, icon_size))
    button.setIconSize(QSize(icon_size, icon_size))
    button.setFixedSize(size, size)
    button.setCursor(Qt.PointingHandCursor)
    button.setToolTip(tooltip)
    button.setAccessibleName(tooltip)
    button.setAccessibleDescription(tooltip)
    button.setProperty("iconName", icon_name)
    button.setProperty("iconColor", color)
    button.setProperty("iconPx", icon_size)
    return button


def set_icon_button(button, icon_name, color=None, icon_size=None):
    """Swaps the icon of an icon-only button, keeping its color/size."""
    color = color or button.property("iconColor") or "#d9d9de"
    icon_size = icon_size or button.property("iconPx") or 16
    button.setIcon(make_svg_icon(icon_name, color, icon_size))
    button.setProperty("iconName", icon_name)


def set_button_a11y(button, tooltip):
    button.setToolTip(tooltip)
    button.setAccessibleName(tooltip)
    button.setAccessibleDescription(tooltip)


class ArrowComboBox(QComboBox):
    """Combo box with a visible chevron (native arrow is lost in QSS)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._arrow_color = QColor("#9a9aa2")

    def setArrowColor(self, color):
        self._arrow_color = QColor(color)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(self._arrow_color, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        x = self.width() - 15
        y = self.height() // 2 - 2
        painter.drawLine(x, y, x + 4, y + 4)
        painter.drawLine(x + 4, y + 4, x + 8, y)
        painter.end()


class HoverIconButton(QPushButton):
    """Icon-only button whose icon changes colour on hover (X -> red)."""

    def __init__(
        self,
        icon_name,
        tooltip,
        size=30,
        icon_size=16,
        color="#9a9aa2",
        hover_color="#e04040",
    ):
        super().__init__()
        self._icon_name = icon_name
        self._icon_size = icon_size
        self._normal_color = color
        self._hover_color = hover_color
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        set_button_a11y(self, tooltip)
        set_icon_button(self, icon_name, color, icon_size)

    def _paint_icon(self, color):
        self.setIcon(make_svg_icon(self._icon_name, color, self._icon_size))

    def enterEvent(self, event):
        self._paint_icon(self._hover_color)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._paint_icon(self._normal_color)
        super().leaveEvent(event)


class DotSpinner(QWidget):
    """Three pulsing dots used while a local model is loading."""

    def __init__(self, parent=None, color="#9a9aa2", diameter=4):
        super().__init__(parent)
        self._color = QColor(color)
        self._diameter = diameter
        self._phase = 0
        self.setFixedSize(30, 28)
        self._timer = QTimer(self)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._tick)
        self.hide()

    def setColor(self, color):
        self._color = QColor(color)
        self.update()

    def start(self):
        self._phase = 0
        self.show()
        self._timer.start()

    def stop(self):
        self._timer.stop()
        self.hide()

    def _tick(self):
        self._phase = (self._phase + 1) % 3
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        count = 3
        gap = 7
        total = (count - 1) * gap
        start_x = (self.width() - total) / 2
        y = self.height() / 2
        for index in range(count):
            color = QColor(self._color)
            color.setAlpha(255 if index == self._phase else 70)
            painter.setBrush(color)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(
                start_x + index * gap - self._diameter / 2,
                y - self._diameter / 2,
                self._diameter,
                self._diameter,
            )
        painter.end()




class InnerBrowser(QTextBrowser):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

    def wheelEvent(self, event):
        scroll_bar = self.verticalScrollBar()
        scroll_delta = event.angleDelta().y()
        at_boundary = (
            scroll_bar.value() == scroll_bar.minimum() and scroll_delta > 0
        ) or (scroll_bar.value() == scroll_bar.maximum() and scroll_delta < 0)
        if at_boundary:
            event.ignore()
        else:
            scroll_bar.setValue(scroll_bar.value() - scroll_delta // 3)
            event.accept()

    def keyPressEvent(self, event):
        if (
            event.modifiers() == Qt.KeyboardModifier.ControlModifier
            and event.key() == Qt.Key.Key_C
        ):
            super().keyPressEvent(event)
            return
        event.accept()


class ClickableLabel(QLabel):
    """QLabel that emits clicked() - used for the Docimo header collapse."""

    clicked = Signal()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class _BottomFade(QWidget):
    """Gradient veil that softly fades the last lines of the chat."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._fade_color = QColor(23, 23, 26)

    def setFadeColor(self, color):
        self._fade_color = QColor(color)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        gradient = QLinearGradient(0, 0, 0, self.height())
        top = QColor(self._fade_color)
        top.setAlpha(0)
        bottom = QColor(self._fade_color)
        bottom.setAlpha(248)
        gradient.setColorAt(0.0, top)
        gradient.setColorAt(1.0, bottom)
        painter.fillRect(self.rect(), gradient)
        painter.end()


class FadeScrollArea(QScrollArea):
    """Scroll area with a graceful Siri-like bottom fade."""

    FADE_HEIGHT = 36

    def __init__(self, parent=None):
        super().__init__(parent)
        self._fade = _BottomFade(self.viewport())
        self._fade.setFixedHeight(self.FADE_HEIGHT)
        self.viewport().installEventFilter(self)
        self._place_fade()

    def eventFilter(self, obj, event):
        if obj is self.viewport() and event.type() == QEvent.Resize:
            self._place_fade()
        return super().eventFilter(obj, event)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._place_fade)

    def _place_fade(self):
        viewport = self.viewport()
        self._fade.setGeometry(
            0,
            max(0, viewport.height() - self.FADE_HEIGHT),
            viewport.width(),
            self.FADE_HEIGHT,
        )
        self._fade.raise_()

    def setFadeColor(self, color):
        self._fade.setFadeColor(color)


class UserMessageWidget(QWidget):
    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.text = text
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        outer_frame = QFrame()
        outer_frame.setStyleSheet(
            "QFrame{background:transparent; border:none; border-radius:16px; padding:0px; margin:0px;}"
        )
        outer_layout = QVBoxLayout(outer_frame)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        self.inner_frame = QFrame()
        self.inner_frame.setMaximumWidth(330)
        self.inner_frame.setStyleSheet(
            "QFrame{background:rgba(58,58,62,235);border:none;border-radius:16px;}"
        )
        inner_layout = QVBoxLayout(self.inner_frame)
        inner_layout.setContentsMargins(12, 8, 12, 8)

        self.message_label = QLabel(text.replace("\n", "<br>"))
        self.message_label.setWordWrap(True)
        self.message_label.setTextFormat(Qt.RichText)
        self.message_label.setStyleSheet(
            "color:#f2f2f4;font-size:14px;background:transparent;"
        )

        self.datetime_label = QLabel(
            datetime.datetime.now().astimezone().strftime("%d-%m-%Y %H:%M")
        )
        self.datetime_label.setStyleSheet(
            "color:#8e8e93;font-size:10px;background:transparent;"
        )

        self.copy_button = make_icon_button(
            "copy", trl("copy"), size=22, icon_size=11, color="#9a9aa2"
        )
        self.copy_button.setStyleSheet(GHOST_BUTTON_STYLE)
        self.copy_button.clicked.connect(
            lambda: QGuiApplication.clipboard().setText(text)
        )

        button_layout = QHBoxLayout()
        button_layout.addStretch()
        button_layout.addWidget(self.copy_button)
        button_layout.addWidget(self.datetime_label)

        inner_layout.addWidget(self.message_label)
        inner_layout.addLayout(button_layout)
        outer_layout.addWidget(self.inner_frame)

        wrapper_layout = QHBoxLayout()
        wrapper_layout.addStretch()
        wrapper_layout.addWidget(outer_frame, 0, Qt.AlignRight)
        layout.addLayout(wrapper_layout)

    def applyTheme(self, theme):
        self.inner_frame.setStyleSheet(
            f"QFrame{{background:{theme.panel_bubble};"
            "border:none;border-radius:16px;}"
        )
        self.message_label.setStyleSheet(
            f"color:{theme.panel_text};font-size:14px;background:transparent;"
        )
        self.datetime_label.setStyleSheet(
            f"color:{theme.panel_text_dim};font-size:10px;background:transparent;"
        )
        self.copy_button.setStyleSheet(ghost_button_style(theme))
        set_icon_button(self.copy_button, "copy", theme.panel_text_dim, 11)


class AIMessageWidget(QWidget):
    ACTION_BUTTON_STYLE = GHOST_BUTTON_STYLE

    def __init__(self, parent=None):
        super().__init__(parent)
        self.is_thinking_collapsed = True
        self.is_adjusting = False
        self.token_count = 0
        self.elapsed_seconds = 0.0
        self.regen_callback = None
        self.raw_full_text = ""
        self.is_system_message = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self.model_label = QLabel("")
        self.model_label.setStyleSheet(
            "color:#8e8e93;font-size:10px;background:transparent;"
        )
        self.model_label.hide()

        self.thinking_frame = QFrame()
        self.thinking_frame.setStyleSheet(
            "QFrame{background:rgba(255,255,255,8);border:none;border-radius:10px;}"
        )
        thinking_layout = QVBoxLayout(self.thinking_frame)
        thinking_layout.setContentsMargins(8, 6, 8, 6)
        thinking_layout.setSpacing(0)

        self.thinking_toggle_button = QToolButton()
        self.thinking_toggle_button.setArrowType(Qt.RightArrow)
        self.thinking_toggle_button.setText(" " + trl("thought"))
        self.thinking_toggle_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.thinking_toggle_button.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Fixed
        )
        self.thinking_toggle_button.setCursor(Qt.PointingHandCursor)
        self.thinking_toggle_button.setStyleSheet(
            "QToolButton{background:transparent;color:#b9b9c0;border:none;padding:2px 4px;font-size:12px;font-weight:600;text-align:left;}"
            "QToolButton:hover{color:#f2f2f4;}"
        )
        self.thinking_toggle_button.clicked.connect(self.toggleThinkingVisibility)

        self.thinking_text_browser = InnerBrowser()
        self.thinking_text_browser.setReadOnly(True)
        self.thinking_text_browser.setFrameStyle(QFrame.NoFrame)
        self.thinking_text_browser.setMaximumHeight(180)
        self.thinking_text_browser.hide()
        self.thinking_text_browser.setStyleSheet(
            "QTextBrowser{background:transparent;color:#b9b9c0;border:none;padding:2px 4px;font-size:12px;}"
        )
        self.thinking_text_browser.document().contentsChanged.connect(
            self.adjustThinkingHeight
        )

        thinking_layout.addWidget(self.thinking_toggle_button)
        thinking_layout.addWidget(self.thinking_text_browser)
        self.thinking_frame.hide()

        self.response_text_browser = QTextBrowser()
        self.response_text_browser.setReadOnly(True)
        self.response_text_browser.setFrameStyle(QFrame.NoFrame)
        self.response_text_browser.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.response_text_browser.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.response_text_browser.setOpenExternalLinks(True)
        self.response_text_browser.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Minimum
        )
        self.response_text_browser.setStyleSheet(
            "QTextBrowser{background:transparent;color:#ececef;border:none;padding:4px 0;font-size:14px;}"
        )
        # FIX: overrides Qts default huge margin rules
        self.response_text_browser.document().setDefaultStyleSheet(
            "p { margin: 3px 0; } "
            "blockquote { margin: 5px 0; padding: 4px 8px; border-left: 2px solid rgba(255, 255, 255, 40); background: rgba(255, 255, 255, 8); border-radius: 4px; } "
            "ul, ol { margin: 4px 0; padding-left: 20px; } "
            "li { margin: 1px 0; } "
            "h1, h2, h3, h4, h5, h6 { margin: 10px 0 5px 0; } "
            "pre { background: #202023; padding: 8px; border-radius: 6px; font-size: 12px; white-space: pre-wrap; } "
            "code { background: rgba(255, 255, 255, 14); padding: 1px 4px; border-radius: 4px; font-size: 12px; } "
            "a { color: #c8c8d0; }"
        )
        self.response_text_browser.document().contentsChanged.connect(
            self.adjustResponseHeight
        )

        self.footer_widget = QWidget()
        self.footer_widget.setStyleSheet("background:transparent;")
        footer_layout = QHBoxLayout(self.footer_widget)
        footer_layout.setContentsMargins(0, 2, 0, 0)
        footer_layout.setSpacing(6)

        self.metadata_label = QLabel("")
        self.metadata_label.setStyleSheet(
            "color:#7c7c83;font-size:10px;background:transparent;"
        )

        self.copy_button = make_icon_button(
            "copy", trl("copy"), size=24, icon_size=12, color="#9a9aa2"
        )
        self.copy_button.setStyleSheet(GHOST_BUTTON_STYLE)
        self.copy_button.clicked.connect(self.copyResponseText)

        self.regenerate_button = make_icon_button(
            "regenerate", trl("regenerate"), size=24, icon_size=12, color="#9a9aa2"
        )
        self.regenerate_button.setStyleSheet(GHOST_BUTTON_STYLE)
        self.regenerate_button.clicked.connect(self.triggerRegeneration)

        footer_layout.addWidget(self.metadata_label)
        footer_layout.addStretch()
        footer_layout.addWidget(self.copy_button)
        footer_layout.addWidget(self.regenerate_button)
        self.footer_widget.hide()

        layout.addWidget(self.model_label)
        layout.addWidget(self.thinking_frame)
        layout.addWidget(self.response_text_browser)
        layout.addWidget(self.footer_widget)

    def applyTheme(self, theme):
        self.model_label.setStyleSheet(
            f"color:{theme.panel_text_dim};font-size:10px;background:transparent;"
        )
        self.thinking_frame.setStyleSheet(
            f"QFrame{{background:{theme.panel_thinking};"
            "border:none;border-radius:10px;}"
        )
        self.thinking_toggle_button.setStyleSheet(
            f"QToolButton{{background:transparent;color:{theme.panel_text_muted};"
            "border:none;padding:2px 4px;font-size:12px;font-weight:600;"
            "text-align:left;}"
            f"QToolButton:hover{{color:{theme.panel_text};}}"
        )
        self.thinking_text_browser.setStyleSheet(
            f"QTextBrowser{{background:transparent;color:{theme.panel_text_muted};"
            "border:none;padding:2px 4px;font-size:12px;}"
        )
        self.response_text_browser.setStyleSheet(
            f"QTextBrowser{{background:transparent;color:{theme.panel_text};"
            "border:none;padding:4px 0;font-size:14px;}"
        )
        self.response_text_browser.document().setDefaultStyleSheet(
            "p { margin: 3px 0; } "
            "blockquote { margin: 5px 0; padding: 4px 8px; "
            f"border-left: 2px solid {theme.panel_selector_border}; "
            f"background: {theme.panel_thinking}; border-radius: 4px; }} "
            "ul, ol { margin: 4px 0; padding-left: 20px; } "
            "li { margin: 1px 0; } "
            "h1, h2, h3, h4, h5, h6 { margin: 10px 0 5px 0; } "
            f"pre {{ background: {theme.panel_selector}; padding: 8px; "
            "border-radius: 6px; font-size: 12px; white-space: pre-wrap; } "
            f"code {{ background: {theme.panel_hover}; padding: 1px 4px; "
            "border-radius: 4px; font-size: 12px; } "
            f"a {{ color: {theme.panel_text_muted}; }}"
        )
        self.metadata_label.setStyleSheet(
            f"color:{theme.panel_text_dim};font-size:10px;background:transparent;"
        )
        for button, icon_name in (
            (self.copy_button, "copy"),
            (self.regenerate_button, "regenerate"),
        ):
            button.setStyleSheet(ghost_button_style(theme))
            set_icon_button(button, icon_name, theme.panel_text_dim, 12)

    def setTokenMetadata(self, token_count, elapsed_seconds):
        self.token_count = token_count
        self.elapsed_seconds = elapsed_seconds
        metadata_parts = []
        if elapsed_seconds > 0 and token_count > 0:
            metadata_parts.append(
                f"{token_count / elapsed_seconds:.1f} tok/sec - {token_count} tokens"
            )
        elif token_count > 0:
            metadata_parts.append(f"{token_count} tokens")
        metadata_text = "     ".join(metadata_parts)
        self.metadata_label.setText(metadata_text)
        self.metadata_label.setVisible(bool(metadata_text))

    def setAsSystemMessage(self):
        self.is_system_message = True
        self.footer_widget.hide()
        self.thinking_frame.hide()
        self.model_label.hide()

    def showActions(self, visible=True):
        """Copy/regenerate stay hidden until the answer has real text."""
        if self.is_system_message:
            visible = False
        self.footer_widget.setVisible(visible)

    def setRegenerateCallback(self, callback):
        self.regen_callback = callback

    def setRawText(self, text):
        self.raw_full_text = text

    def toggleThinkingVisibility(self):
        self.is_thinking_collapsed = not self.is_thinking_collapsed
        self.thinking_toggle_button.setArrowType(
            Qt.RightArrow if self.is_thinking_collapsed else Qt.DownArrow
        )
        self.thinking_text_browser.setVisible(not self.is_thinking_collapsed)
        self.adjustThinkingHeight()

    def copyResponseText(self):
        plain_text = self.response_text_browser.toPlainText()
        if not plain_text and self.raw_full_text:
            _, response, _ = parseThinkingTags(self.raw_full_text)
            plain_text = response if response else self.raw_full_text
        QGuiApplication.clipboard().setText(plain_text)

    def triggerRegeneration(self):
        if self.regen_callback:
            self.regen_callback()

    def adjustThinkingHeight(self):
        if self.is_adjusting:
            return
        self.is_adjusting = True
        try:
            document = self.thinking_text_browser.document()
            viewport_width = self.thinking_text_browser.viewport().width() - 8
            if viewport_width < 50:
                if self.isVisible():
                    QTimer.singleShot(50, self.adjustThinkingHeight)
                return
            document.setTextWidth(viewport_width)
            self.thinking_text_browser.setFixedHeight(
                min(int(document.size().height()) + 4, 180)
            )
        finally:
            self.is_adjusting = False

    def adjustResponseHeight(self):
        if self.is_adjusting:
            return
        self.is_adjusting = True
        try:
            document = self.response_text_browser.document()
            viewport_width = self.response_text_browser.viewport().width() - 8
            if viewport_width < 50:
                if self.isVisible():
                    QTimer.singleShot(50, self.adjustResponseHeight)
                return
            document.setTextWidth(viewport_width)
            calculated_height = max(int(document.size().height()) + 8, 20)
            if abs(self.response_text_browser.height() - calculated_height) > 4:
                self.response_text_browser.setFixedHeight(calculated_height)
        finally:
            self.is_adjusting = False

        # FIX: after generation ends, do a targeted resize to clear leftover gaps
    def forceExactResize(self):
        self.is_adjusting = False
        self.adjustResponseHeight()
        self.adjustThinkingHeight()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(50, self.adjustResponseHeight)
        QTimer.singleShot(50, self.adjustThinkingHeight)


class ChatInput(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent

    def keyPressEvent(self, event: QKeyEvent):
        if (
            event.key() in (Qt.Key_Return, Qt.Key_Enter)
            and not (event.modifiers() & Qt.ShiftModifier)
            and self.parent_window
            and hasattr(self.parent_window, "LLMpredict")
        ):
            self.parent_window.LLMpredict()
            return
        super().keyPressEvent(event)





