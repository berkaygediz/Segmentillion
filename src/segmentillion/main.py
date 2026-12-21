import base64
import datetime
import gc
import html
import logging
import mimetypes
import os
import sys
import time
from functools import partial

import chardet
import mammoth
import psutil

# from memory_profiler import profile
from PySide6.QtCore import (
    QByteArray,
    QDir,
    QEvent,
    QEventLoop,
    QMargins,
    QRectF,
    QSize,
    QTimer,
    QUrl,
)
from PySide6.QtGui import (
    QAbstractTextDocumentLayout,
    QAction,
    QActionGroup,
    QBrush,
    QColor,
    QDesktopServices,
    QFont,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QPageLayout,
    QPainter,
    QPalette,
    Qt,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextListFormat,
    QTransform,
)
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFontDialog,
    QFrame,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStyle,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from segmentillion import __brandingversion__, __version__

logger = logging.getLogger(__name__)

from dynaodt import dynaODT
from dynartf import dynaRTF
from imgomni import ImgOmni
from paginated_document_view import PageOrientation as SegPageOrientation
from paginated_segment_view import SegmentedWindow, SegmentStore
from paginated_segment_view.store import _TAG_RE

from segmentillion.modules.appstate import settings
from segmentillion.modules.globals import fallbackValues, languages, translations
from segmentillion.modules.llm import LLMDocimoMixin
from segmentillion.modules.paginatedtextbrowser import (
    PageOrientation,
    PaginatedTextBrowser,
)
from segmentillion.themes import get_theme, normalize_theme_code, theme_codes

try:
    from ctypes import windll

    windll.shell32.SetCurrentProcessExplicitAppUserModelID(
        "Segmentillion.Desktop.1"
    )
except ImportError:
    pass


def readSetting(key, default, cast=None):
    """QSettings type shield: None -> default, cast error -> default."""
    value = settings.value(key)
    if value is None:
        return default
    if cast is None:
        return value
    try:
        return cast(value)
    except TypeError, ValueError:
        return default


def toBool(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() == "true"


def tr(lang, key):
    """Translation reader - English fallback for missing language (KeyError shield)."""
    return translations[lang].get(key) or translations["1033"][key]


def trk(key):
    """Reads translation in current language - parameterless shortcut (dialogs)."""
    return tr(settings.value("appLanguage", "1033"), key)



def application_display_name() -> str:
    instance = QApplication.instance()
    if instance is None:
        return "Segmentillion"
    return instance.applicationDisplayName() or "Segmentillion"


class ControlInfoWindow(QMainWindow):
    def __init__(self, parent=None, workspace_factory=None):
        super().__init__(parent)
        self._workspace_factory = workspace_factory
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowIcon(QIcon(fallbackValues["icon"]))
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)

        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.setGeometry(
            QStyle.alignedRect(
                Qt.LayoutDirection.LeftToRight,
                Qt.AlignmentFlag.AlignCenter,
                QSize(int(screen.width() * 0.25), int(screen.height() * 0.25)),
                screen,
            )
        )
        self.setStyleSheet("background-color: transparent;")
        self.setWindowOpacity(0.75)

        self.widget_central = QWidget(self)
        self.layout_central = QVBoxLayout(self.widget_central)

        self.title = QLabel("Segmentillion", self)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setFont(QFont("Roboto", 30))
        self.title.setStyleSheet(
            "background-color: #0D47A1; color: #FFFFFF; font-weight: bold; font-size: 30px; border-radius: 25px; border: 1px solid #021E56;"
        )

        self.layout_central.addWidget(self.title)
        self.setCentralWidget(self.widget_central)

        QTimer.singleShot(250, self.showWS)

    def showWS(self):
        self.hide()
        factory = self._workspace_factory
        if factory is None:
            factory = globals().get("WorkspaceWindow")
        if factory is None:
            raise RuntimeError("WorkspaceWindow is not available")
        self.ws_window = factory()
        self.ws_window.show()


class AboutWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog)
        self.setWindowIcon(QIcon(fallbackValues["icon"]))
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setGeometry(
            QStyle.alignedRect(
                Qt.LeftToRight,
                Qt.AlignCenter,
                self.size(),
                QApplication.primaryScreen().availableGeometry(),
            )
        )
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)

        self.about_label = QLabel()
        self.about_label.setWordWrap(True)
        self.about_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.about_label.setTextFormat(Qt.RichText)
        self.about_label.setText(
            "<center>"
            f"<b>{application_display_name()}</b><br>"
            f"Version {__version__} ({__brandingversion__})<br><br>"
            "A modern word processor with offline AI assistance and advanced formatting.<br><br>"
            "Copyright 2025-2026 Berkay Gediz<br>"
            "Apache License 2.0<br><br>"
            "<b>Libraries: </b>python-mammoth, PySide6, chardet, psutil, pycld2, pillow, <br>"
            "keyring, requests, extract-msg, compressed-rtf, rtfparse, zstandard, dynaodt, dynartf, <br>"
            "imgomni-pil, paginated-document-view, paginated-segment-view<br><br>"
            "</center>"
        )
        main_layout.addWidget(self.about_label)


class HelpWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog)
        self.setWindowIcon(QIcon(fallbackValues["icon"]))
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumSize(540, 460)

        self.setGeometry(
            QStyle.alignedRect(
                Qt.LeftToRight,
                Qt.AlignCenter,
                self.size(),
                QApplication.primaryScreen().availableGeometry(),
            )
        )

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        main_widget = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 20, 0, 0)

        self.help_label = QLabel()
        self.help_label.setWordWrap(True)
        self.help_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.help_label.setTextFormat(Qt.RichText)
        lang = settings.value("appLanguage", "1033")
        self.help_label.setText(
            "<html><head><style>"
            "table {border-collapse: collapse; width: 80%; margin: auto;}"
            "th, td {text-align: left; padding: 8px;}"
            "tr:nth-child(even) {background-color: #f2f2f2;}"
            "tr:hover {background-color: #ddd;}"
            "th {background-color: #0D47A1; color: white;}"
            "body {text-align: center;}"
            "</style></head><body>"
            f"<h1>{tr(lang, 'help')}</h1>"
            f"<table><tr><th>{tr(lang, 'help_shortcut')}</th><th>{tr(lang, 'help_description')}</th></tr>"
            f"<tr><td>Ctrl+N</td><td>{translations[lang]['new_message']}</td></tr>"
            f"<tr><td>Ctrl+O</td><td>{translations[lang]['open_message']}</td></tr>"
            f"<tr><td>Ctrl+S</td><td>{translations[lang]['save_message']}</td></tr>"
            f"<tr><td>Ctrl+Shift+S</td><td>{translations[lang]['save_as_message']}</td></tr>"
            f"<tr><td>Ctrl+P</td><td>{translations[lang]['print_message']}</td></tr>"
            f"<tr><td>Ctrl+Z</td><td>{translations[lang]['undo_message']}</td></tr>"
            f"<tr><td>Ctrl+Y</td><td>{translations[lang]['redo_message']}</td></tr>"
            f"<tr><td>Ctrl+X</td><td>{tr(lang, 'cut')}</td></tr>"
            f"<tr><td>Ctrl+C</td><td>{tr(lang, 'copy')}</td></tr>"
            f"<tr><td>Ctrl+V</td><td>{tr(lang, 'paste')}</td></tr>"
            f"<tr><td>Ctrl+Shift+=</td><td>{tr(lang, 'superscript')}</td></tr>"
            f"<tr><td>Ctrl+=</td><td>{tr(lang, 'subscript')}</td></tr>"
            f"<tr><td>Ctrl+T</td><td>{tr(lang, 'insert_table')}</td></tr>"
            f"<tr><td>Ctrl+Scroll</td><td>{tr(lang, 'zoom')}</td></tr>"
            f"<tr><td>Ctrl+F</td><td>{translations[lang]['find_message']}</td></tr>"
            f"<tr><td>Ctrl+H</td><td>{translations[lang]['replace_message']}</td></tr>"
            f"<tr><td>Ctrl+L</td><td>{translations[lang]['left_message']}</td></tr>"
            f"<tr><td>Ctrl+E</td><td>{translations[lang]['center_message']}</td></tr>"
            f"<tr><td>Ctrl+R</td><td>{translations[lang]['right_message']}</td></tr>"
            f"<tr><td>Ctrl+J</td><td>{translations[lang]['justify_message']}</td></tr>"
            f"<tr><td>Ctrl+Shift+U</td><td>{translations[lang]['bullet']}</td></tr>"
            f"<tr><td>Ctrl+Shift+O</td><td>{translations[lang]['numbered']}</td></tr>"
            f"<tr><td>Ctrl+B</td><td>{translations[lang]['bold_message']}</td></tr>"
            f"<tr><td>Ctrl+I</td><td>{translations[lang]['italic_message']}</td></tr>"
            f"<tr><td>Ctrl+U</td><td>{translations[lang]['underline_message']}</td></tr>"
            f"<tr><td>Ctrl+Shift+F</td><td>{translations[lang]['font_message']}</td></tr>"
            f"<tr><td>Ctrl+Shift+C</td><td>{translations[lang]['font_color_message']}</td></tr>"
            f"<tr><td>Ctrl+Shift+G</td><td>{translations[lang]['contentBackgroundColor_message']}</td></tr>"
            f"<tr><td>Ctrl++</td><td>{translations[lang]['inc_font_message']}</td></tr>"
            f"<tr><td>Ctrl+-</td><td>{translations[lang]['dec_font_message']}</td></tr>"
            f"<tr><td>Ctrl+Shift+I</td><td>{translations[lang]['image_message']}</td></tr>"
            f"<tr><td>F1</td><td>{translations[lang]['help_message']}</td></tr>"
            f"<tr><td>Ctrl+Shift+A</td><td>{translations[lang]['about']}</td></tr>"
            "</table></body></html>"
        )

        layout.addWidget(self.help_label)
        main_widget.setLayout(layout)
        scroll_area.setWidget(main_widget)

        self.setCentralWidget(scroll_area)


class WorkspaceWindow(QMainWindow, LLMDocimoMixin):
    def __init__(self, parent=None):
        super().__init__(parent)
        QTimer.singleShot(0, self.initUI)

    # @profile
    def initUI(self):
        starttime = datetime.datetime.now().astimezone()
        self.setWindowIcon(QIcon(fallbackValues["icon"]))
        self.setMinimumSize(1010, 620)
        stored_language = settings.value("appLanguage")
        if stored_language == "1252":  # legacy codepage key -> LCID migration
            stored_language = "1033"
            settings.setValue("appLanguage", "1033")
        if stored_language not in languages:
            detected = None
            try:
                lcid = int(windll.kernel32.GetUserDefaultUILanguage())
                if str(lcid) in languages:
                    detected = str(lcid)
                else:
                    primary = lcid & 0x3FF  # drop SUBLANG - fall to primary language
                    for key in languages:
                        if int(key) & 0x3FF == primary:
                            detected = key
                            break
            except KeyError:
                pass
            settings.setValue("appLanguage", detected or "1033")
        if settings.value("adaptiveResponse") is None:
            settings.setValue("adaptiveResponse", 1)

        settings.sync()

        centralWidget = QWidget(self)
        layout = QVBoxLayout(centralWidget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(centralWidget)
        self.doc_layout = layout
        self.central_widget = centralWidget

        self.themePalette()
        self.selected_file = None
        self.file_name = None
        self.is_saved = None
        self.default_directory = QDir().homePath()
        self.directory = self.default_directory
        self.segmented_threshold = readSetting("segmentedRouteMB", 1, int) * 1024 * 1024
        self._segmented_active = False
        self._segmented = None

        self.status_bar = self.statusBar()
        self.status_bar.setSizeGripEnabled(False)
        self.status_bar.show()
        self.statistics_label = QLabel()
        self.statistics_label.setObjectName("segmentillionStatusStats")
        self.statistics_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_bar.addPermanentWidget(self.statistics_label)
        self.stats_html = ""
        self.page_html = ""
        self._analysis_rows = []
        self._stat_rows = []
        self._page_text = ""
        self._word_text = ""
        self._stats_visible = []
        self._style_status_bar()
        self.llm_init_state()
        self.LLMinitBar()
        self.ai_widget.hide()
        self.ai_widget.installEventFilter(self)

        self.top_margin = 40

        self.graphicsView = QGraphicsView(self)
        self.graphicsView.setFrameShape(QFrame.NoFrame)
        self.graphicsScene = QGraphicsScene(self.graphicsView)
        self.graphicsView.setScene(self.graphicsScene)
        self.graphicsView.setDragMode(QGraphicsView.ScrollHandDrag)
        self.graphicsView.setRenderHints(self.graphicsView.renderHints())
        self.graphicsView.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.graphicsView.setResizeAnchor(QGraphicsView.AnchorUnderMouse)

        self.graphicsView.setBackgroundBrush(QBrush(QColor("#0f172a")))
        self.graphicsView.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter
        )
        self.graphicsView.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.graphicsView.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.graphicsView.setViewportUpdateMode(
            QGraphicsView.ViewportUpdateMode.FullViewportUpdate
        )

        self.DocumentArea = PaginatedTextBrowser()
        default_font = QFont(
            fallbackValues["fontFamily"], max(1, fallbackValues["fontSize"])
        )
        self.DocumentArea.document().setDefaultFont(default_font)
        self.DocumentArea.setReadOnly(True)
        self.DocumentArea.setUndoRedoEnabled(True)
        self.DocumentArea.setContextMenuPolicy(Qt.CustomContextMenu)
        self.DocumentArea.anchorClicked.connect(self.handleHyperlink)
        self.DocumentArea.customContextMenuRequested.connect(self.showContextMenu)

        self.DocumentArea.heightChanged.connect(self.update_scene_rect)
        self.DocumentArea.pageCountChanged.connect(self.update_page_info)
        self.graphicsView.verticalScrollBar().valueChanged.connect(
            self.update_page_info
        )
        self.DocumentArea.layoutLimitReached.connect(self.onLayoutLimitReached)
        self.graphicsView.verticalScrollBar().valueChanged.connect(
            self.update_virtual_window
        )
        self.graphicsView.verticalScrollBar().rangeChanged.connect(
            self.update_virtual_window
        )

        self.imgomni = ImgOmni(self.DocumentArea)
        self.imgomni.image_processed.connect(
            lambda msg: self.showToast(f"ImgOmni: {msg}", 2500)
        )
        self.imgomni.image_warning.connect(
            lambda msg: self.showToast(f"ImgOmni Warning: {msg}", 2500)
        )
        self.imgomni.image_availability_changed.connect(self.updateImgOmniActionStates)

        self.doc_proxy = self.graphicsScene.addWidget(self.DocumentArea)
        self.doc_proxy.setPos(0, self.top_margin)
        self.DocumentArea._host_view = self.graphicsView
        self.DocumentArea._host_top_margin = self.top_margin

        self.graphicsView.viewport().installEventFilter(self)

        self.initArea()
        layout.addWidget(self.graphicsView)

        self.DocumentArea.setDisabled(True)
        self.initActions()
        self.initToolbar()
        self.initNotice()
        self.adaptiveResponse = max(1, readSetting("adaptiveResponse", 1, int))

        self.setPalette(self.buildThemePalette(get_theme("light")))

        # single-shot debounce - decorative thread chain removed
        self.text_changed_timer = QTimer()
        self.text_changed_timer.setSingleShot(True)
        self.text_changed_timer.setInterval(150 * self.adaptiveResponse)
        self.text_changed_timer.timeout.connect(self.updateStatistics)
        self.DocumentArea.textChanged.connect(self.textChanged)

        # page indicator - no rebuild per scroll tick
        self._page_update_timer = QTimer()
        self._page_update_timer.setSingleShot(True)
        self._page_update_timer.setInterval(100)
        self._page_update_timer.timeout.connect(self.update_status_bar)

        # Large documents: statistics counted in idle chunks (never blocks)
        self._stats_state = None
        self._stats_chunk_timer = QTimer()
        self._stats_chunk_timer.setSingleShot(True)
        self._stats_chunk_timer.setInterval(10)
        self._stats_chunk_timer.timeout.connect(self._stats_chunk_step)

        self.showMaximized()
        self.DocumentArea.setFocus()
        self.DocumentArea.setAcceptRichText(True)

        QTimer.singleShot(50 * self.adaptiveResponse, self.restoreTheme)
        QTimer.singleShot(150 * self.adaptiveResponse, self.restoreState)

        self.DocumentArea.setDisabled(False)
        self.updateTitle()
        endtime = datetime.datetime.now().astimezone()
        self.showToast(
            str((endtime - starttime).total_seconds()) + " ms", 2500
        )

    def eventFilter(self, obj, event):
        if (
            obj is self.graphicsView.viewport()
            and event.type() == QEvent.Type.Wheel
            and event.modifiers() == Qt.KeyboardModifier.ControlModifier
        ):
            self.zoomFromWheel(event.angleDelta().y())
            return True
        if obj is self.ai_widget and event.type() == QEvent.Type.Wheel:
            # Chat keeps its own wheel: if the cursor is over the chat scroll
            # area, never forward (otherwise chat scroll also drags the doc).
            widget = QApplication.widgetAt(event.globalPosition().toPoint())
            while widget is not None:
                if widget is self.scrollable_area:
                    return False
                widget = widget.parentWidget()
            # Chrome wheel over the floating panel scrolls the document:
            # the panel covers desk area, and without this the wheel dies.
            view = self._segmented if self._segmented_active else self.graphicsView
            bar = view.verticalScrollBar()
            bar.setValue(bar.value() - event.angleDelta().y())
            return True
        return super().eventFilter(obj, event)

    def zoomFromWheel(self, delta):
        current_transform = self.graphicsView.transform()
        current_scale = current_transform.m11()
        zoom_step = 1.0 + (abs(delta) / 1200.0)
        if delta > 0:
            new_scale = current_scale * zoom_step
        elif delta < 0:
            new_scale = current_scale / zoom_step
        else:
            return
        new_scale = max(0.25, min(new_scale, 5.0))
        self.graphicsView.setTransform(QTransform().scale(new_scale, new_scale))
        closest_zoom = min(
            [25, 50, 75, 100, 125, 150, 175, 200, 250, 300, 400, 500],
            key=lambda x: abs(x / 100.0 - new_scale),
        )
        self.zoom_level_combobox.blockSignals(True)
        self.zoom_level_combobox.setCurrentText(f"{closest_zoom}%")
        self.zoom_level_combobox.blockSignals(False)
        settings.setValue("zoomLevel", closest_zoom)

    def contextMenuOnlineServices(self, selected_text):
        lang = settings.value("appLanguage", "1033")
        query = QUrl.toPercentEncoding(selected_text).data().decode()

        search_engines = {
            "Google": f"https://www.google.com/search?q={query}",
            "DuckDuckGo": f"https://duckduckgo.com/?q={query}",
            "Searx": f"https://searx.be/search?q={query}",
            "Ecosia": f"https://www.ecosia.org/search?q={query}",
            "Bing": f"https://www.bing.com/search?q={query}",
            "Yandex": f"https://yandex.com/search/?text={query}",
            "ChatGPT": f"https://chat.openai.com/?q={query}",
            "Perplexity": f"https://www.perplexity.ai/search?q={query}",
        }

        search_menu = QMenu(tr(lang, "search"), self)

        search_menu.addAction(
            "All",
            lambda: [
                QDesktopServices.openUrl(QUrl(url)) for url in search_engines.values()
            ],
        )

        search_menu.addSeparator()

        for name, url in search_engines.items():
            search_menu.addAction(name, partial(QDesktopServices.openUrl, QUrl(url)))

        search_menu.addSeparator()

        translate_menu = QMenu(tr(lang, "translate"), self)
        encoded_text = QUrl.toPercentEncoding(selected_text).data().decode()

        translation_services = {
            "Google": f"https://translate.google.com/?sl=auto&tl=auto&text={encoded_text}&op=translate",
            "Yandex": f"https://translate.yandex.com/?lang=auto-auto&text={encoded_text}",
            "Microsoft": f"https://www.bing.com/translator?from=auto&to=en&text={encoded_text}",
            "Naver Papago": f"https://papago.naver.com/?sk=auto&tk=ko&st={encoded_text}",
        }

        translate_menu.addAction(
            tr(lang, "all"),
            lambda: [
                QDesktopServices.openUrl(QUrl(url))
                for url in translation_services.values()
            ],
        )

        translate_menu.addSeparator()

        for name, url in translation_services.items():
            translate_menu.addAction(name, partial(QDesktopServices.openUrl, QUrl(url)))

        return search_menu, translate_menu

    def buildImgOmniMenu(self, parent):
        """Builds the ImgOmni menu from a single source (+ i18n)."""
        lang = settings.value("appLanguage", "1033")

        img_menu = QMenu(tr(lang, "image_processing"), parent)

        format_menu = img_menu.addMenu(tr(lang, "output_format"))
        format_group = QActionGroup(self)
        format_group.setExclusive(True)
        format_options = {
            tr(lang, "original"): "ORIGINAL",
            "JPEG": "JPEG",
            "PNG": "PNG",
        }
        for text, fmt in format_options.items():
            action = format_menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(self.imgomni.save_format == fmt)
            action.triggered.connect(
                lambda checked, f=fmt: setattr(self.imgomni, "save_format", f)
            )
            format_group.addAction(action)

        img_menu.addSeparator()

        resize_menu = img_menu.addMenu(tr(lang, "resize"))
        resize_menu.addAction(tr(lang, "upscale_2x"), self.imgomni.upscale_image)
        resize_menu.addAction(
            tr(lang, "reset_auto_size"), self.imgomni.reset_image_width
        )

        transform_menu = img_menu.addMenu(tr(lang, "transform"))
        transform_menu.addAction(tr(lang, "rotate_90"), self.imgomni.rotate_90_degrees)
        transform_menu.addAction(
            tr(lang, "flip_horizontal"), self.imgomni.flip_image_horizontal
        )
        transform_menu.addAction(
            tr(lang, "flip_vertical"), self.imgomni.flip_image_vertical
        )

        color_menu = img_menu.addMenu(tr(lang, "color"))
        color_menu.addAction(tr(lang, "grayscale"), self.imgomni.convert_to_grayscale)
        color_menu.addAction(
            tr(lang, "auto_color_correction"), self.imgomni.auto_color_correction
        )
        color_menu.addSeparator()
        color_menu.addAction(
            tr(lang, "brightness_up"), self.imgomni.increase_brightness
        )
        color_menu.addAction(
            tr(lang, "brightness_down"), self.imgomni.decrease_brightness
        )
        color_menu.addAction(tr(lang, "contrast_up"), self.imgomni.increase_contrast)
        color_menu.addAction(tr(lang, "contrast_down"), self.imgomni.decrease_contrast)
        color_menu.addAction(
            tr(lang, "color_saturation_up"), self.imgomni.increase_color_saturation
        )
        color_menu.addAction(
            tr(lang, "color_saturation_down"), self.imgomni.decrease_color_saturation
        )

        filter_menu = img_menu.addMenu(tr(lang, "filters"))
        filter_menu.addAction(tr(lang, "blur"), self.imgomni.apply_blur_filter)
        filter_menu.addAction(tr(lang, "sharpen"), self.imgomni.apply_sharpen_filter)

        img_menu.addSeparator()
        img_menu.addAction(tr(lang, "save_image"), self.imgomni.save_image)
        img_menu.addAction(tr(lang, "copy_image"), self.imgomni.copy_image)

        return img_menu

    def showContextMenu(self, pos):
        lang = settings.value("appLanguage", "1033")
        cursor = self._editor.textCursor()
        selected_text = cursor.selectedText().strip()
        text_length = len(selected_text)
        is_readonly = self._editor.isReadOnly()
        show_ai = self.llm is not None and self.llm != ""

        self.context_menu = QMenu(self)

        if text_length == 0:
            if not is_readonly:
                self.context_menu.addAction(
                    translations[lang]["undo"], self._editor.undo
                )
                self.context_menu.addAction(
                    translations[lang]["redo"], self._editor.redo
                )
                self.context_menu.addSeparator()
                self.context_menu.addAction(translations[lang]["image"], self.addImage)
                self.context_menu.addAction(tr(lang, "paste"), self._editor.paste)

            self.context_menu.addAction(
                tr(lang, "select_all"), self._editor.selectAll
            )
        else:
            if not is_readonly:
                format_action = QAction(tr(lang, "format"), self)
                format_action.setEnabled(False)
                self.context_menu.addAction(format_action)
                self.context_menu.addSeparator()

                format_actions = {
                    translations[lang]["bold"]: self.contentBold,
                    translations[lang]["italic"]: self.contentItalic,
                    translations[lang]["underline"]: self.contentUnderline,
                    translations[lang]["font_color"]: self.contentColor,
                    translations[lang]["contentBackgroundColor"]: self.contentBGColor,
                    translations[lang]["font"]: self.contentFont,
                }
                for text, func in format_actions.items():
                    self.context_menu.addAction(text, func)

                self.context_menu.addSeparator()

            if not is_readonly:
                self.context_menu.addAction(tr(lang, "cut"), self._editor.cut)

            self.context_menu.addAction(tr(lang, "copy"), self._editor.copy)

            if not is_readonly:
                self.context_menu.addAction(tr(lang, "paste"), self._editor.paste)
                self.context_menu.addAction(
                    tr(lang, "delete"),
                    lambda: self._editor.textCursor().removeSelectedText(),
                )

            self.context_menu.addAction(
                tr(lang, "select_all"), self._editor.selectAll
            )
            self.context_menu.addSeparator()

            search_menu, translate_menu = self.contextMenuOnlineServices(selected_text)
            self.context_menu.addMenu(search_menu)
            self.context_menu.addMenu(translate_menu)

        if text_length > 0 and show_ai:
            self.context_menu.addSeparator()

            label_widget = QLabel("Docimo AI")
            label_widget.setStyleSheet("""
                font-weight: bold;
                background: qlineargradient(x1: 0, y1: 0, x2: 1, y2: 1, 
                                        stop: 0 #6A7F8C, stop: 0.7 #8A9DAD, stop: 1 #1C3D5C); 
                color: black; border: 1px solid white; border-radius: 10px; padding: 5px;
            """)
            widget_action = QWidgetAction(self)
            widget_action.setDefaultWidget(label_widget)
            self.context_menu.addAction(widget_action)
            self.context_menu.addSeparator()

            if text_length < 50:
                self.context_menu.addAction(
                    tr(lang, "ai_selected"), lambda: self.LLMcontextPredict("")
                )
                self.context_menu.addAction(
                    tr(lang, "ai_clarify"), lambda: self.LLMcontextPredict("clarify")
                )
            else:
                if is_readonly:
                    self.context_menu.addAction(
                        tr(lang, "ai_selected"), lambda: self.LLMcontextPredict("")
                    )
                else:
                    self.context_menu.addAction(
                        tr(lang, "ai_selected"),
                        lambda: self.LLMcontextPredict("selected"),
                    )

                self.context_menu.addAction(
                    tr(lang, "ai_summary"), lambda: self.LLMcontextPredict("summary")
                )
                self.context_menu.addAction(
                    tr(lang, "ai_suggestions"),
                    lambda: self.LLMcontextPredict("suggestions"),
                )

                if text_length >= 200:
                    self.context_menu.addAction(
                        tr(lang, "ai_clarify"),
                        lambda: self.LLMcontextPredict("clarify"),
                    )
        if self.imgomni.has_image_at_cursor() and not self._editor.isReadOnly():
            self.context_menu.addSeparator()
            self.context_menu.addMenu(self.buildImgOmniMenu(self.context_menu))

        if self.context_menu.actions():
            self.context_menu.exec(self._editor.mapToGlobal(pos))

    def unsavedDecision(self):
        """Returns Save/Discard/Cancel decision if unsaved changes exist."""
        lang = settings.value("appLanguage", "1033")
        message = (
            translations[lang].get("unsaved_message")
            or translations["1033"]["unsaved_message"]
        )

        reply = QMessageBox.warning(
            self,
            application_display_name(),
            message,
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )

        if reply == QMessageBox.Save:
            return "save"
        if reply == QMessageBox.Discard:
            return "discard"
        return "cancel"

    def _shutdownGeneration(self):
        """Stops AI threads cleanly on close (QThread destroy crash)."""
        thread = getattr(self, "llm_thread", None)
        if thread is not None and thread.isRunning():
            self.stopGeneration()
            if not thread.wait(3000):
                thread.terminate()
                thread.wait(1000)

        loader = getattr(self, "_model_loader", None)
        # llama.cpp load cannot be cancelled - wait bounded, then force
        if loader is not None and loader.isRunning() and not loader.wait(3000):
            loader.terminate()
            loader.wait(500)

    def closeEvent(self, event):
        if not self.is_saved:
            decision = self.unsavedDecision()

            if decision == "cancel":
                event.ignore()
                return

            if decision == "save" and not self.saveProcess():
                event.ignore()
                return

            self.saveState()
        else:
            self.saveState()

        self._shutdownGeneration()
        event.accept()

    def languageFallbackIndex(self):
        if self.language_combobox.currentIndex() == -1:
            selected_language = settings.value("appLanguage", 1252)
            if selected_language:
                index = self.language_combobox.findData(selected_language)
                if index != -1:
                    self.language_combobox.setCurrentIndex(index)
                else:
                    self.language_combobox.setCurrentIndex(0)
            else:
                self.language_combobox.setCurrentIndex(0)

    def applyLayoutDirection(self):
        """GLOB-05: RTL languages (Arabic/Hebrew) switch layout to right-to-left."""
        if settings.value("appLanguage", "1033") in ("1025", "1037"):
            self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        else:
            self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

    def changeLanguage(self):
        settings.setValue("appLanguage", self.language_combobox.currentData())
        settings.sync()
        self.applyLayoutDirection()
        lang = settings.value("appLanguage", "1033")
        self.notice_label.setText(tr(lang, "protected_mode"))
        self.notice_button.setText(tr(lang, "disable"))
        old_menu = self.imgomni_button.menu()
        if old_menu is not None:
            old_menu.deleteLater()
        self.imgomni_button.setMenu(self.buildImgOmniMenu(self.imgomni_button))
        self.translate_ai_panel()
        self.languageFallbackIndex()
        self.toolbarTranslate()
        self.updateStatistics()
        self.updateTitle()

    def updateTitle(self):
        lang = settings.value("appLanguage", "1033")

        if self._segmented_active:
            file = self.file_name if self.file_name else translations[lang]["new"]
            self.setWindowTitle(
                f"{file} · segmented - {application_display_name()}"
            )
            return

        file = self.file_name if self.file_name else translations[lang]["new"]
        textMode = ""
        if file.lower().endswith(".docx"):
            if self.DocumentArea.isReadOnly():
                textMode = translations[lang]["readonly"]
                self.showNotice()
        elif self.DocumentArea.isReadOnly():
            textMode = translations[lang]["readonly"]
            self.showNotice()

        if len(textMode) == 0:
            asterisk = "*" if not self.is_saved else ""
        else:
            asterisk = ""

        self.setWindowTitle(
            f"{file}{asterisk}{textMode} - {application_display_name()}"
        )

    def textChanged(self):
        # Statistics debounce. Documents up to 2M chars compute in ~100 ms
        chars = self.DocumentArea.document().characterCount()
        if chars > 4_000_000:
            self.text_changed_timer.setInterval(1000)
        elif chars > 2_000_000:
            self.text_changed_timer.setInterval(750)
        else:
            self.text_changed_timer.setInterval(150 * self.adaptiveResponse)
        self.text_changed_timer.start()  # single-shot: one computation after last key

    def _style_status_bar(self, theme=None):
        """Applies the active palette to the native status bar."""
        if not getattr(self, "status_bar", None):
            return
        theme = theme or get_theme(self.current_theme_code)
        self.status_bar.setStyleSheet(
            f"QStatusBar {{ background-color: {theme.toolbar_bg};"
            f" color: {theme.toolbar_label};"
            f" border-top: 1px solid {theme.scroll_track}; }}"
            "QStatusBar::item { border: none; }"
            f"QStatusBar QLabel#segmentillionStatusStats {{ color: {theme.toolbar_label};"
            " padding: 0 8px; }"
        )

    def update_status_bar(self):
        label = getattr(self, "statistics_label", None)
        if label is None:
            return
        if not self.stats_html and not self.page_html:
            label.clear()
            label.setToolTip("")
            label.hide()
            return
        parts = [part for part in [self._page_text] + list(getattr(self, "_stats_visible", [])) if part]
        full_text = "  ·  ".join(parts)
        available = max(200, self.status_bar.width() - 24) if self.status_bar.width() > 1 else 2000
        metrics = label.fontMetrics()
        if metrics.horizontalAdvance(full_text) <= available:
            label.setText(full_text)
        else:
            reading_part = parts[5] if len(parts) > 5 else ""
            five_parts = parts[:4] + ([reading_part] if reading_part else [])
            compact_candidates = [
                "  ·  ".join(five_parts),
                "  ·  ".join(parts[:5]),
                "  ·  ".join(parts[:4]),
                "  ·  ".join(parts[:3]),
                "  ·  ".join(parts[:2]),
                parts[0] if parts else "",
            ]
            chosen = compact_candidates[-1]
            for candidate in compact_candidates:
                if candidate and metrics.horizontalAdvance(candidate) <= available:
                    chosen = candidate
                    break
            label.setText(chosen)
        rows = self._analysis_rows + self._stat_rows
        label.setToolTip(
            "\n".join(
                f"{name}: {amount}" if amount else name for name, amount in rows
            )
        )
        label.show()

    def showToast(self, message, timeout=2500):
        """Transient status messages in the native status bar."""
        self.status_bar.showMessage(message, timeout)

    def _resetEmptyDocumentState(self, text):
        """Sets default format on empty document and resets status labels."""
        cursor = self.DocumentArea.textCursor()
        fmt = cursor.charFormat()

        fmt.setFontFamilies([fallbackValues["fontFamily"]])
        safe_font_size = max(1, fallbackValues["fontSize"])
        fmt.setFontPointSize(safe_font_size)
        fmt.setFontWeight(
            QFont.Weight.Bold if fallbackValues["bold"] else QFont.Weight.Normal
        )
        fmt.setFontItalic(fallbackValues["italic"])
        fmt.setFontUnderline(fallbackValues["underline"])
        fmt.setForeground(QColor(fallbackValues["contentColor"]))
        fmt.setBackground(QColor(fallbackValues["contentBackgroundColor"]))

        cursor.setCharFormat(fmt)
        self.DocumentArea.setTextCursor(cursor)
        self.DocumentArea.setAlignment(fallbackValues["contentAlign"])

        # Stale stats must not be resurrected by the next
        # update_status_bar call (scrolling rebuilds the label).
        self.stats_html = ""
        self.page_html = ""
        self._analysis_rows = []
        self._stat_rows = []
        self._page_text = ""
        self._word_text = ""
        self._stats_visible = []
        self.update_status_bar()
        self.new_text = text
        self.is_saved = self.new_text == fallbackValues["content"]
        self.updateTitle()

    def updateStatistics(self):
        """Refresh document statistics without blocking the UI."""
        self._stats_chunk_timer.stop()
        self._stats_state = None
        if self._segmented_active:
            store = self._segmented.store
            self._stats_segments = len(store.segments)
            self._stats_pages = store.total_pages()
            acc = self._new_stats_acc()
            for seg in store.segments:
                entry = store._cold.get(id(seg))
                if entry is not None:
                    acc["paragraphs"] += max(1, int(entry.get("blocks", 1)))
                else:
                    acc["paragraphs"] += self._document_paragraph_count(
                        seg.document()
                    )
            self._stats_state = {
                "kind": "segmented",
                "store": store,
                "segments": store.segments,
                "segment_index": 0,
                "segment_text": "",
                "text_offset": 0,
                "acc": acc,
            }
            self._stats_chunk_timer.start()
            return
        self._stats_segments = None
        self._stats_pages = None
        text = self.DocumentArea.toPlainText()
        paragraphs = self._document_paragraph_count(self.DocumentArea.document())
        if len(text) <= 150_000:
            self._apply_statistics(self._count_text_stats(text, paragraphs), text)
            return
        acc = self._new_stats_acc()
        acc["paragraphs"] = paragraphs
        self._stats_state = {
            "kind": "classic",
            "text": text,
            "offset": 0,
            "acc": acc,
        }
        self._stats_chunk_timer.start()

    @staticmethod
    def _document_paragraph_count(doc):
        count = doc.blockCount()
        if count > 1:
            last = doc.findBlock(doc.characterCount() - 1)
            if last.isValid() and not last.text().strip():
                count -= 1
        return max(0, count)

    @staticmethod
    def _new_stats_acc():
        return {
            "chars": 0,
            "words": 0,
            "word_chars": 0,
            "lines": 0,
            "upper": 0,
            "lower": 0,
            "paragraphs": 0,
            "carry": "",
            "has_content": False,
        }

    @staticmethod
    def _accumulate_text_piece(acc, piece):
        if not piece:
            return
        acc["chars"] += len(piece)
        acc["lines"] += piece.count("\n")
        acc["upper"] += sum(map(str.isupper, piece))
        acc["lower"] += sum(map(str.islower, piece))
        if piece.strip():
            acc["has_content"] = True
        data = acc["carry"] + piece
        tokens = data.split()
        if tokens and not piece[-1].isspace():
            acc["carry"] = tokens.pop()
        else:
            acc["carry"] = ""
        acc["words"] += len(tokens)
        acc["word_chars"] += sum(map(len, tokens))

    @staticmethod
    def _finish_stats_acc(acc):
        if acc["carry"]:
            acc["words"] += 1
            acc["word_chars"] += len(acc["carry"])
        return {
            "chars": acc["chars"],
            "words": acc["words"],
            "word_chars": acc["word_chars"],
            "lines": acc["lines"] + 1 if acc["chars"] else 0,
            "upper": acc["upper"],
            "lower": acc["lower"],
            "paragraphs": acc["paragraphs"],
            "has_content": acc["has_content"],
        }

    def _count_text_stats(self, text, paragraphs=0):
        acc = self._new_stats_acc()
        acc["paragraphs"] = paragraphs
        self._accumulate_text_piece(acc, text)
        return self._finish_stats_acc(acc)

    def _stats_chunk_step(self):
        try:
            self._stats_chunk_step_once()
        finally:
            if self._stats_state is not None and not self._stats_chunk_timer.isActive():
                self._stats_chunk_timer.start()

    def _stats_chunk_step_once(self):
        state = self._stats_state
        if state is None:
            self._stats_chunk_timer.stop()
            return
        deadline = time.perf_counter() + 0.004
        acc = state["acc"]
        if state["kind"] == "classic":
            text = state["text"]
            while state["offset"] < len(text):
                end = min(len(text), state["offset"] + 120_000)
                self._accumulate_text_piece(acc, text[state["offset"]:end])
                state["offset"] = end
                if time.perf_counter() >= deadline:
                    return
            self._stats_state = None
            self._stats_chunk_timer.stop()
            self._apply_statistics(self._finish_stats_acc(acc), text)
            return

        store = state["store"]
        while True:
            if state["text_offset"] >= len(state["segment_text"]):
                if state["segment_index"] >= len(state["segments"]):
                    self._stats_state = None
                    self._stats_chunk_timer.stop()
                    self._apply_statistics(self._finish_stats_acc(acc), "")
                    return
                seg = state["segments"][state["segment_index"]]
                state["segment_index"] += 1
                entry = store._cold.get(id(seg))
                if entry is None:
                    seg_text = seg.toPlainText()
                else:
                    html_src = entry.get("html")
                    if html_src is None and store._mmap is not None:
                        raw = store._mmap[entry["off"] : entry["off"] + entry["ln"]]
                        if store._zstd:
                            import zstandard

                            raw = zstandard.decompress(raw)
                        html_src = raw.decode("utf-8")
                    seg_text = (
                        html.unescape(_TAG_RE.sub("", html_src)) if html_src else ""
                    )
                state["segment_text"] = seg_text
                state["text_offset"] = 0
                if time.perf_counter() >= deadline:
                    return
            seg_text = state["segment_text"]
            while state["text_offset"] < len(seg_text):
                end = min(len(seg_text), state["text_offset"] + 120_000)
                self._accumulate_text_piece(
                    acc, seg_text[state["text_offset"]:end]
                )
                state["text_offset"] = end
                if time.perf_counter() >= deadline:
                    return
            if time.perf_counter() >= deadline:
                return

    def _apply_statistics(self, counts, text):
        """Formats completed counts for the status bar and tooltip."""
        character_count = counts["chars"]
        word_count = counts["words"]
        line_count = max(1, counts["lines"])
        uppercase_count = counts["upper"]
        lowercase_count = counts["lower"]
        paragraph_count = counts.get("paragraphs", 0)
        has_content = counts.get("has_content", bool(text.strip()))

        if character_count == 0 or not has_content:
            if not self._segmented_active:
                self._resetEmptyDocumentState(text)
            else:
                self.stats_html = ""
                self.page_html = ""
                self._analysis_rows = []
                self._stat_rows = []
                self._stats_visible = []
                self._word_text = ""
                self.update_status_bar()
            return

        lang = settings.value("appLanguage", "1033")
        avg_word_length = counts["word_chars"] / word_count if word_count else 0
        formatted_avg_word_length = f"{avg_word_length:.1f}"
        avg_line_length = (character_count / line_count) - 1 if line_count else 0
        formatted_avg_line_length = f"{avg_line_length:.1f}"

        analysis_rows = []
        for key, value in (
            ("analysis_message_1", formatted_avg_word_length),
            ("analysis_message_2", formatted_avg_line_length),
            ("analysis_message_3", f"{uppercase_count:,}"),
            ("analysis_message_4", f"{lowercase_count:,}"),
        ):
            row_text = translations[lang][key].format(value)
            label, separator, amount = row_text.partition(":")
            analysis_rows.append(
                (label.strip(), amount.strip() if separator else "")
            )

        paragraphs_label = translations[lang].get("paragraphs_label", "Paragraphs")
        reading_template = translations[lang].get("reading_time_read", "{0} min read")
        reading_minutes = max(1, round(word_count / 200)) if word_count else 0

        words_text = translations[lang]["statistic_message_2"].format(
            f"{word_count:,}"
        )
        chars_text = translations[lang]["statistic_message_3"].format(
            f"{character_count:,}"
        )
        lines_text = translations[lang]["statistic_message_1"].format(
            f"{line_count:,}"
        )

        stat_rows = []
        for key, value in (
            ("statistic_message_1", f"{line_count:,}"),
            ("statistic_message_3", f"{character_count:,}"),
        ):
            row_text = translations[lang][key].format(value)
            label, separator, amount = row_text.partition(":")
            stat_rows.append((label.strip(), amount.strip() if separator else ""))
        stat_rows.append((paragraphs_label, f"{paragraph_count:,}"))
        if getattr(self, "_stats_segments", None) is not None:
            segments_label = translations[lang].get("segments_label", "Segments")
            pages_label = translations[lang].get("pages_label", "Pages")
            stat_rows.append((segments_label, f"{self._stats_segments:,}"))
            stat_rows.append((pages_label, f"{self._stats_pages:,}"))
        else:
            pages_label = translations[lang].get("pages_label", "Pages")
            try:
                total_pages = self.DocumentArea.get_page_count()
            except Exception:  # noqa: BLE001
                total_pages = 0
            if total_pages > 0:
                stat_rows.append((pages_label, f"{total_pages:,}"))

        self._analysis_rows = analysis_rows
        self._stat_rows = stat_rows
        words_suffix = translations[lang].get("words_suffix", "words")
        self._word_text = f"{word_count:,} {words_suffix}"
        self._stats_visible = [
            words_text,
            chars_text,
            lines_text,
            f"{paragraphs_label}: {paragraph_count:,}",
            reading_template.format(reading_minutes),
        ]
        self.stats_html = "1"
        self.update_status_bar()
        self.new_text = text
        self.updateTitle()

    def update_page_info(self):
        if self._segmented_active and self._segmented is not None:
            self._seg_update_page_info()
            return
        total_pages = self.DocumentArea.get_page_count()
        if total_pages <= 0:
            return
        if not hasattr(self, "_page_update_timer"):
            return  # early signal during initUI - timer does not exist yet
        if self.DocumentArea.document().isEmpty():
            # Empty document: no analysis table, no page indicator.
            self.stats_html = ""
            self.page_html = ""
            self._analysis_rows = []
            self._stat_rows = []
            self._page_text = ""
            self._word_text = ""
            self._stats_visible = []
            self.update_status_bar()
            return
        viewport_center_y = self.graphicsView.viewport().height() / 2
        scene_y = self.graphicsView.mapToScene(0, int(viewport_center_y)).y()
        content_y = scene_y - self.top_margin
        page_height = self.DocumentArea.page_height

        if page_height <= 0:
            return

        if self.DocumentArea.is_paginated:
            step = page_height + self.DocumentArea.page_spacing
        else:
            step = page_height

        current_page = int(content_y / step) + 1
        current_page = max(1, min(current_page, total_pages))

        page_text = tr(settings.value("appLanguage", "1033"), "page_indicator").format(
            current_page, total_pages
        )
        self.page_html = page_text
        self._page_text = page_text

        if not self._page_update_timer.isActive():
            self._page_update_timer.start()

    def saveState(self):
        settings.setValue("windowScale", bytes(self.saveGeometry().toBase64()).decode())
        settings.setValue("defaultDirectory", self.directory)
        settings.setValue("fileName", self.file_name)
        settings.setValue("isSaved", bool(self.is_saved))
        settings.setValue(
            "scrollPosition", self.graphicsView.verticalScrollBar().value()
        )
        settings.setValue("appTheme", self.current_theme_code)
        settings.setValue("appLanguage", self.language_combobox.currentData())
        settings.setValue("adaptiveResponse", self.adaptiveResponse)
        settings.setValue("powerSaver", self.powersaveraction.isChecked())
        settings.setValue("zoomLevel", self.zoom_level_combobox.currentText())
        settings.sync()

    def restoreState(self):
        geometry = settings.value("windowScale")
        self.directory = settings.value("defaultDirectory", self.default_directory)

        self.is_saved = readSetting("isSaved", None, toBool)
        index = self.language_combobox.findData(settings.value("appLanguage", "1033"))
        self.language_combobox.setCurrentIndex(index if index != -1 else 0)
        self.applyLayoutDirection()

        if geometry:
            if isinstance(geometry, str):
                geometry = QByteArray.fromBase64(geometry.encode())
            self.restoreGeometry(geometry)

        arguments = [value for value in sys.argv[1:] if not value.startswith("-")]
        if arguments:
            file_to_open = os.path.abspath(arguments[0])
            if os.path.exists(file_to_open):
                self.file_name = file_to_open
            else:
                QMessageBox.warning(
                    self,
                    trk("file_not_found"),
                    trk("file_not_found_msg").format(file_to_open),
                )
                self.file_name = None
        else:
            self.file_name = settings.value("fileName")

        if self.file_name and os.path.exists(self.file_name):
            self.openFile(self.file_name)

        scroll_position = settings.value("scrollPosition")
        if scroll_position is not None:
            self.graphicsView.verticalScrollBar().setValue(
                readSetting("scrollPosition", 0, int)
            )
        else:
            self.graphicsView.verticalScrollBar().setValue(0)

        self.is_saved = bool(self.file_name)

        self.adaptiveResponse = settings.value("adaptiveResponse")
        zoom_value = readSetting(
            "zoomLevel", 100, lambda v: int(str(v).replace("%", ""))
        )
        self.zoom_level_combobox.setCurrentText(f"{zoom_value}%")
        self.restoreTheme()
        self.updateTitle()

    def buildThemePalette(self, theme):
        """QPalette from one semantic theme (single mapping point)."""
        palette = QPalette()
        mapping = {
            QPalette.Window: theme.window,
            QPalette.WindowText: theme.window_text,
            QPalette.Base: theme.base,
            QPalette.Text: theme.text,
            QPalette.Highlight: theme.highlight,
            QPalette.HighlightedText: theme.highlight_text,
            QPalette.Button: theme.button,
            QPalette.ButtonText: theme.button_text,
            QPalette.ToolTipBase: theme.toolbar_bg,
            QPalette.ToolTipText: theme.text,
            QPalette.PlaceholderText: theme.toolbar_label,
            QPalette.Link: theme.highlight,
        }
        for role, color in mapping.items():
            palette.setColor(role, QColor(color))
        return palette

    def apply_theme(self, theme_code):
        """Single source for theming: every surface reads semantic tokens."""
        theme = get_theme(theme_code)
        self.current_theme_code = theme.code
        self.setPalette(self.buildThemePalette(theme))
        self.DocumentArea.setPageColor(QColor(theme.page))
        desk = theme.desk
        handle = theme.scroll_handle
        self._scrollbar_css = (
            "QScrollBar:vertical { border: none; background: TRACKC; width: 10px; margin: 0px; }"
            "QScrollBar::handle:vertical { background: HANDLEC; min-height: 20px; border-radius: 5px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        ).replace("TRACKC", theme.scroll_track).replace("HANDLEC", handle)
        self.DocumentArea.setDeskColor(QColor(desk))
        self.graphicsView.setBackgroundBrush(QBrush(QColor(desk)))
        self.graphicsView.setStyleSheet(self._scrollbar_css)
        if self._segmented is not None:
            self._segmented.set_desk_color(QColor(desk))
            self._segmented.setStyleSheet(self._scrollbar_css)
        self.toolbarTheme(theme)
        if hasattr(self, "applyLLMTheme"):
            self.applyLLMTheme(theme)
        self._style_status_bar(theme)
        if getattr(self, "stats_html", "") or getattr(self, "page_html", ""):
            self.update_status_bar()

    def restoreTheme(self):
        self.apply_theme(settings.value("appTheme", "light"))

    def themePalette(self):
        self.current_theme_code = normalize_theme_code(
            settings.value("appTheme", "light")
        )

    def themeAction(self):
        """Keyboard shortcut: cycle through all registered themes."""
        codes = theme_codes()
        try:
            index = codes.index(self.current_theme_code)
        except ValueError:
            index = 0
        self.apply_theme(codes[(index + 1) % len(codes)])
        settings.setValue("appTheme", self.current_theme_code)

    def changeTheme(self, _index=None):
        theme_code = self.theme_combobox.currentData()
        if not theme_code:
            return
        self.apply_theme(theme_code)
        settings.setValue("appTheme", theme_code)
        settings.sync()

    def toolbarTheme(self, theme=None):
        theme = theme or get_theme(self.current_theme_code)
        text_color = QColor(theme.text)
        toolbar_bg = theme.toolbar_bg
        label_color = theme.toolbar_label
        button_bg = theme.toolbar_button_bg
        button_hover = theme.toolbar_button_hover
        button_checked = theme.toolbar_button_checked
        button_disabled_bg = theme.toolbar_button_disabled_bg
        button_disabled_text = theme.toolbar_button_disabled_text
        button_disabled_border = theme.toolbar_button_disabled_border
        ai_button_bg = theme.ai_button_bg
        ai_button_hover = theme.ai_button_hover
        button_border = theme.toolbar_button_disabled_border
        checked_text = theme.highlight_text

        style = f"""
        QToolBar {{
            background-color: {toolbar_bg};
            border: none;
            padding: 0 4px;
            spacing: 4px;
        }}

        QLabel {{
            color: {label_color};
            font-weight: 600;
            font-size: 10px;
            margin-right: 8px;
            text-transform: uppercase;
            letter-spacing: 1.0px;
            padding-bottom: 2px;
            border-bottom: 1.2px solid transparent;
        }}

        QLabel:hover {{
            border-bottom: 1.2px solid {button_checked};
            color: {button_checked};
        }}

        QToolButton {{
            background-color: {button_bg};
            color: {text_color.name()};
            border: 1px solid {button_border};
            border-radius: 8px;
            padding: 4px 12px;
            font-size: 11px;
            font-weight: 600;
            min-width: 24px;
            min-height: 18px;
            margin: 0 4px;
        }}

        QToolButton:hover {{
            background-color: {button_hover};
            border-color: {button_checked};
            color: {text_color.name()};
        }}

        QToolButton:checked {{
            background-color: {button_checked};
            border-color: {button_checked};
            color: {checked_text};
        }}

        QToolButton:disabled {{
            background-color: {button_disabled_bg};
            color: {button_disabled_text};
            border-color: {button_disabled_border};
        }}

        QToolButton#aiButton {{
            background-color: {ai_button_bg};
            color: {checked_text};
            font-weight: 700;
            border-radius: 8px;
            padding: 4px 12px;
            min-width: 46px;
            min-height: 18px;
            border: 1.5px solid {ai_button_bg};
        }}

        QToolButton#aiButton:hover {{
            background-color: {ai_button_hover};
            border-color: {ai_button_hover};
        }}

        QToolButton#aiButton:pressed {{
            background-color: {button_checked};
            border-color: {button_checked};
        }}
        """

        for toolbar in self.findChildren(QToolBar):
            toolbar.setStyleSheet(style)
            for action in toolbar.actions():
                widget = toolbar.widgetForAction(action)
                if isinstance(widget, QToolButton):
                    widget.setCursor(Qt.PointingHandCursor)

        combo_css = (
            f"QComboBox{{background:{theme.toolbar_button_bg};"
            f"color:{theme.text};border:1px solid {theme.toolbar_button_disabled_border};"
            "border-radius:6px;padding:2px 8px;min-width:120px;}"
            f"QComboBox QAbstractItemView{{background:{theme.toolbar_button_bg};"
            f"color:{theme.text};selection-background-color:{theme.toolbar_button_hover};"
            f"selection-color:{theme.text};}}"
        )
        for combo_name in ("language_combobox", "theme_combobox"):
            combo = getattr(self, combo_name, None)
            if combo is not None:
                combo.setStyleSheet(combo_css)

    def toolbarTranslate(self):
        self.languageFallbackIndex()
        lang = settings.value("appLanguage", "1033")

        actions = {
            self.newaction: ("new", "new_message"),
            self.openaction: ("open", "open_message"),
            self.saveaction: ("save", "save_message"),
            self.saveasaction: ("save_as", "save_as_message"),
            self.printaction: ("print", "print_message"),
            self.undoaction: ("undo", "undo_message"),
            self.redoaction: ("redo", "redo_message"),
            self.powersaveraction: ("powersaver", "powersaver_message"),
            self.findaction: ("find", "find_message"),
            self.replaceaction: ("replace", "replace_message"),
            self.helpAction: ("help", "help"),
            self.aboutAction: ("about", "about"),
            self.alignrightevent: ("right", "right_message"),
            self.aligncenterevent: ("center", "center_message"),
            self.alignleftevent: ("left", "left_message"),
            self.alignjustifiedevent: ("justify", "justify_message"),
            self.bold: ("bold", "bold_message"),
            self.italic: ("italic", "italic_message"),
            self.underline: ("underline", "underline_message"),
            self.bulletevent: ("bullet", "bullet"),
            self.numberedevent: (
                "numbered",
                "numbered",
            ),
            self.color: ("font_color", "font_color_message"),
            self.backgroundcolor: (
                "contentBackgroundColor",
                "contentBackgroundColor_message",
            ),
            self.fontfamily: ("font", "font_message"),
            self.addImageAction: ("image", "image_message"),
            self.cutaction: ("cut", "cut"),
            self.copyaction: ("copy", "copy"),
            self.pasteaction: ("paste", "paste"),
            self.addTableAction: ("table", "insert_table"),
            self.addHyperlinkAction: ("hyperlink", "hyperlink"),
            self.documentAreaSwap: ("document_mode", "document_mode"),
        }

        for action, (text_key, status_key) in actions.items():
            action.setText(tr(lang, text_key))
            action.setStatusTip(tr(lang, status_key))

        # Direction button: depends on current state (toggleOrientation-consistent)
        self.orientationaction.setText(
            tr(
                lang,
                "portrait_mode"
                if self.orientationaction.isChecked()
                else "landscape_mode",
            )
        )
        self.orientationaction.setStatusTip(tr(lang, "switch_orientation"))
        # x2/x2 symbols stay - only tooltips are translated
        self.superscript.setStatusTip(tr(lang, "superscript"))
        self.subscript.setStatusTip(tr(lang, "subscript"))

        self.translateToolbarLabel(self.file_toolbar, translations[lang]["file"])
        self.translateToolbarLabel(self.ui_toolbar, translations[lang]["ui"])
        self.translateToolbarLabel(self.edit_toolbar, translations[lang]["edit"])
        self.translateToolbarLabel(self.font_toolbar, translations[lang]["font"])
        self.translateToolbarLabel(self.list_toolbar, translations[lang]["list"])
        self.translateToolbarLabel(self.color_toolbar, translations[lang]["color"])
        self.translateToolbarLabel(
            self.multimedia_toolbar, translations[lang]["multimedia"]
        )

    def translateToolbarLabel(self, toolbar, label_key):
        lang = settings.value("appLanguage", "1033")
        self.updateToolbarLabel(
            toolbar, translations[lang].get(label_key, label_key) + ": "
        )

    def updateToolbarLabel(self, toolbar, new_label):
        for widget in toolbar.children():
            if isinstance(widget, QLabel):
                widget.setText(f"<b>{new_label}</b>")
                return

    def initArea(self):
        self.resetDocumentArea()
        self.DocumentArea.setPaginated(False)
        QTimer.singleShot(50, self.restore_pagination)

    def restore_pagination(self):
        self.DocumentArea.setPaginated(True)
        self.update_scene_rect(self.DocumentArea.height())

    def refresh_pagination(self):
        if not self.DocumentArea.is_paginated:
            self.DocumentArea.setPaginated(True)
        else:
            self.DocumentArea._scan_dirty = True
        self.DocumentArea.update_layout()
        self.update_scene_rect(self.DocumentArea.height())

    def update_scene_rect(self, height):
        """Scene keeps the FULL document height; the widget shows a window."""
        padding = 50
        new_rect = QRectF(
            -padding,
            0,
            self.DocumentArea.page_width + (padding * 2),
            self.DocumentArea.total_document_height() + self.top_margin + padding,
        )
        if self.graphicsScene.sceneRect() != new_rect:
            self.graphicsScene.setSceneRect(new_rect)

    def update_virtual_window(self, *args):
        """Virtual window: keep the document widget over the visible range."""
        browser = self.DocumentArea
        if not hasattr(self, "doc_proxy") or not hasattr(browser, "_virtual_y"):
            return
        if not browser.is_paginated:
            if browser._virtual_y:
                browser.set_virtual_y(0.0)
                self.doc_proxy.setPos(0, self.top_margin)
            return
        view = self.graphicsView
        scene_top = view.mapToScene(0, 0).y()
        scene_bottom = view.mapToScene(0, view.viewport().height()).y()
        page_top = scene_top - self.top_margin
        page_bottom = scene_bottom - self.top_margin
        step = browser.page_height + browser.page_spacing
        window_height = float(browser.height())
        total_height = browser.total_document_height()
        if window_height >= total_height:
            if browser._virtual_y:
                browser.set_virtual_y(0.0)
                self.doc_proxy.setPos(0, self.top_margin)
            return
        virtual_y = browser._virtual_y
        lead = step
        if (
            page_top - lead < virtual_y - 0.5
            or page_bottom + lead > virtual_y + window_height + 0.5
        ):
            new_vy = max(0.0, page_top - lead)
            new_vy = (new_vy // step) * step
            new_vy = min(new_vy, total_height - window_height)
            browser.set_virtual_y(new_vy)
            self.doc_proxy.setPos(0, self.top_margin + new_vy)

    def onLayoutLimitReached(self):
        """Engine wall reached: Qt cannot lay out beyond ~2^23 px height.

        The document keeps its last computed pagination; further pastes
        and typing are blocked to protect the process from a crash.
        """
        if getattr(self, "_layout_limit_warned", False):
            self.showToast(
                "Document is at the Qt layout height limit - delete "
                "content to re-enable editing, or split the file",
                5000,
            )
            return
        self._layout_limit_warned = True
        self.showToast(
            "Document is at the Qt layout height limit - delete "
            "content to re-enable editing, or split the file",
            10000,
        )
        QMessageBox.warning(
            self,
            application_display_name(),
            "This document reached the maximum height the Qt text engine "
            "can lay out (about 9,000 pages).\n\n"
            "Pasting and typing NEW text are disabled for safety.\n"
            "Deleting any amount of content re-enables editing "
            "immediately.\n\n"
            "To add more content, split the document into parts.",
        )

    def toolbarLabel(self, toolbar, text):
        label = QLabel(f"<b>{text}</b>")
        toolbar.addWidget(label)

    def createAction(self, text, status_tip, function, shortcut=None):
        action = QAction(text, self)
        action.setStatusTip(status_tip)
        action.triggered.connect(function)
        if shortcut:
            action.setShortcut(shortcut)
        return action

    def toggleReadOnly(self):
        if self._segmented_active and self._segmented is not None:
            new_state = not self._segmented._protected
            self._segmented.set_protected(new_state)
            if new_state:
                self.readonly_notice.show()
            else:
                self.readonly_notice.hide()
            self.updateFormattingButtons()
            self.updateTitle()
            return
        if self.file_name and self.file_name.lower().endswith(
            (".docx", ".rtf", ".msg", ".odt")
        ):
            self.DocumentArea.setReadOnly(True)
            self.readonly_notice.show()
        else:
            new_state = not self.DocumentArea.isReadOnly()
            self.DocumentArea.setReadOnly(new_state)
            if self.DocumentArea.isReadOnly():
                self.readonly_notice.show()
            else:
                self.readonly_notice.hide()
        self.updateFormattingButtons()
        self.updateTitle()

    def toggleOrientation(self, checked):
        lang = settings.value("appLanguage", "1033")
        if self._segmented_active and self._segmented is not None:
            # PDV segments carry THEIR OWN PageOrientation enum
            orientation = (
                SegPageOrientation.Landscape
                if checked
                else SegPageOrientation.Portrait
            )
            for seg in self._segmented.store.segments:
                seg.setOrientation(orientation)
            self._segmented._apply_scene_rect()
            self._segmented.canvas.update()
        else:
            orientation = (
                PageOrientation.Landscape if checked else PageOrientation.Portrait
            )
            self.DocumentArea.setOrientation(orientation)
            self.update_scene_rect(self.DocumentArea.height())
        self.orientationaction.setText(
            tr(lang, "portrait_mode")
            if checked
            else tr(lang, "landscape_mode")
        )

    def updateFormattingButtons(self):
        is_writable = not self._editor.isReadOnly()
        self.toggleFormattingActions(is_writable)

        is_image = self.imgomni.has_image_at_cursor()
        self.updateImgOmniActionStates(is_image and is_writable)

    def updateImgOmniActionStates(self, enabled):
        if hasattr(self, "imgomni_button"):
            self.imgomni_button.setEnabled(enabled)

    def toggleFormattingActions(self, enable):
        for toolbar in [
            self.font_toolbar,
            self.edit_toolbar,
            self.list_toolbar,
            self.color_toolbar,
            self.multimedia_toolbar,
        ]:
            for action in toolbar.actions():
                action.setEnabled(enable)

    def initActions(self):
        lang = settings.value("appLanguage", "1033")
        action_definitions = [
            {
                "name": "newaction",
                "text": translations[lang]["new"],
                "status_tip": translations[lang]["new_message"],
                "function": self.newFile,
                "shortcut": QKeySequence.New,
            },
            {
                "name": "openaction",
                "text": translations[lang]["open"],
                "status_tip": translations[lang]["open_message"],
                "function": self.openFile,
                "shortcut": QKeySequence.Open,
            },
            {
                "name": "saveaction",
                "text": translations[lang]["save"],
                "status_tip": translations[lang]["save_message"],
                "function": self.saveFile,
                "shortcut": QKeySequence.Save,
            },
            {
                "name": "saveasaction",
                "text": translations[lang]["save_as"],
                "status_tip": translations[lang]["save_as_message"],
                "function": self.saveAs,
                "shortcut": QKeySequence.SaveAs,
            },
            {
                "name": "printaction",
                "text": translations[lang]["print"],
                "status_tip": translations[lang]["print_message"],
                "function": self.printDocument,
                "shortcut": QKeySequence.Print,
            },
            {
                "name": "undoaction",
                "text": translations[lang]["undo"],
                "status_tip": translations[lang]["undo_message"],
                "function": self._edit_undo,
                "shortcut": QKeySequence.Undo,
            },
            {
                "name": "redoaction",
                "text": translations[lang]["redo"],
                "status_tip": translations[lang]["redo_message"],
                "function": self._edit_redo,
                "shortcut": QKeySequence.Redo,
            },
            {
                "name": "cutaction",
                "text": tr(lang, "cut"),
                "status_tip": tr(lang, "cut"),
                "function": self._edit_cut,
                "shortcut": QKeySequence.Cut,
            },
            {
                "name": "copyaction",
                "text": tr(lang, "copy"),
                "status_tip": tr(lang, "copy"),
                "function": self._edit_copy,
                "shortcut": QKeySequence.Copy,
            },
            {
                "name": "pasteaction",
                "text": tr(lang, "paste"),
                "status_tip": tr(lang, "paste"),
                "function": self._edit_paste,
                "shortcut": QKeySequence.Paste,
            },
            {
                "name": "findaction",
                "text": translations[lang]["find"],
                "status_tip": translations[lang]["find_message"],
                "function": self.find,
                "shortcut": QKeySequence.Find,
            },
            {
                "name": "replaceaction",
                "text": translations[lang]["replace"],
                "status_tip": translations[lang]["replace_message"],
                "function": self.replace,
                "shortcut": QKeySequence.Replace,
            },
            {
                "name": "alignleftevent",
                "text": translations[lang]["left"],
                "status_tip": translations[lang]["left_message"],
                "function": lambda: self.contentAlign(Qt.AlignLeft),
                "shortcut": QKeySequence("Ctrl+L"),
            },
            {
                "name": "aligncenterevent",
                "text": translations[lang]["center"],
                "status_tip": translations[lang]["center_message"],
                "function": lambda: self.contentAlign(Qt.AlignCenter),
                "shortcut": QKeySequence("Ctrl+E"),
            },
            {
                "name": "alignrightevent",
                "text": translations[lang]["right"],
                "status_tip": translations[lang]["right_message"],
                "function": lambda: self.contentAlign(Qt.AlignRight),
                "shortcut": QKeySequence("Ctrl+R"),
            },
            {
                "name": "alignjustifiedevent",
                "text": translations[lang]["justify"],
                "status_tip": translations[lang]["justify_message"],
                "function": lambda: self.contentAlign(Qt.AlignJustify),
                "shortcut": QKeySequence("Ctrl+J"),
            },
            {
                "name": "bulletevent",
                "text": translations[lang]["bullet"],
                "status_tip": "",
                "function": self.bulletList,
                "shortcut": QKeySequence("Ctrl+Shift+U"),
            },
            {
                "name": "numberedevent",
                "text": translations[lang]["numbered"],
                "status_tip": "",
                "function": self.numberedList,
                "shortcut": QKeySequence("Ctrl+Shift+O"),
            },
            {
                "name": "bold",
                "text": translations[lang]["bold"],
                "status_tip": translations[lang]["bold_message"],
                "function": self.contentBold,
                "shortcut": QKeySequence.Bold,
            },
            {
                "name": "italic",
                "text": translations[lang]["italic"],
                "status_tip": translations[lang]["italic_message"],
                "function": self.contentItalic,
                "shortcut": QKeySequence.Italic,
            },
            {
                "name": "underline",
                "text": translations[lang]["underline"],
                "status_tip": translations[lang]["underline_message"],
                "function": self.contentUnderline,
                "shortcut": QKeySequence.Underline,
            },
            {
                "name": "fontfamily",
                "text": translations[lang]["font"],
                "status_tip": translations[lang]["font_message"],
                "function": self.contentFont,
                "shortcut": QKeySequence("Ctrl+Shift+F"),
            },
            {
                "name": "color",
                "text": translations[lang]["font_color"],
                "status_tip": translations[lang]["font_color_message"],
                "function": self.contentColor,
                "shortcut": QKeySequence("Ctrl+Shift+C"),
            },
            {
                "name": "backgroundcolor",
                "text": translations[lang]["contentBackgroundColor"],
                "status_tip": translations[lang]["contentBackgroundColor_message"],
                "function": self.contentBGColor,
                "shortcut": QKeySequence("Ctrl+Shift+G"),
            },
            {
                "name": "inc_fontaction",
                "text": "A+",
                "status_tip": translations[lang]["inc_font_message"],
                "function": self.incFont,
                "shortcut": QKeySequence("Ctrl++"),
            },
            {
                "name": "dec_fontaction",
                "text": "A-",
                "status_tip": translations[lang]["dec_font_message"],
                "function": self.decFont,
                "shortcut": QKeySequence("Ctrl+-"),
            },
            {
                "name": "superscript",
                "text": "x²",
                "status_tip": tr(lang, "superscript"),
                "function": self.contentSuperscript,
                "shortcut": QKeySequence("Ctrl+Shift+="),
            },
            {
                "name": "subscript",
                "text": "x₂",
                "status_tip": tr(lang, "subscript"),
                "function": self.contentSubscript,
                "shortcut": QKeySequence("Ctrl+="),
            },
            {
                "name": "addImageAction",
                "text": translations[lang]["image"],
                "status_tip": translations[lang]["image_message"],
                "function": self.addImage,
                "shortcut": QKeySequence("Ctrl+Shift+I"),
            },
            {
                "name": "addTableAction",
                "text": tr(lang, "table"),
                "status_tip": tr(lang, "insert_table"),
                "function": self.addTable,
                "shortcut": QKeySequence("Ctrl+T"),
            },
            {
                "name": "addHyperlinkAction",
                "text": tr(lang, "hyperlink"),
                "status_tip": tr(lang, "hyperlink"),
                "function": self.addHyperlink,
                "shortcut": None,
            },
            {
                "name": "documentAreaSwap",
                "text": tr(lang, "document_mode"),
                "status_tip": "",
                "function": self.toggleReadOnly,
                "shortcut": None,
            },
            {
                "name": "orientationaction",
                "text": tr(lang, "landscape_mode"),
                "status_tip": tr(lang, "switch_orientation"),
                "function": self.toggleOrientation,
                "shortcut": None,
            },
            {
                "name": "helpAction",
                "text": translations[lang]["help"],
                "status_tip": translations[lang]["help_message"],
                "function": self.viewHelp,
                "shortcut": QKeySequence("F1"),
            },
            {
                "name": "aboutAction",
                "text": translations[lang]["about"],
                "status_tip": translations[lang]["about"],
                "function": self.viewAbout,
                "shortcut": QKeySequence("Ctrl+Shift+A"),
            },
        ]

        for action_def in action_definitions:
            setattr(
                self,
                action_def["name"],
                self.createAction(
                    action_def["text"],
                    action_def["status_tip"],
                    action_def["function"],
                    action_def["shortcut"],
                ),
            )

    def initToolbar(self):
        lang = settings.value("appLanguage", "1033")

        def add_toolbar(name_key, actions):
            toolbar = self.addToolBar(translations[lang][name_key])
            self.toolbarLabel(toolbar, translations[lang][name_key] + ": ")
            toolbar.addActions(actions)
            return toolbar

        file_actions = [
            self.newaction,
            self.openaction,
            self.saveaction,
            self.saveasaction,
            self.printaction,
            self.undoaction,
            self.redoaction,
        ]
        self.file_toolbar = add_toolbar("file", file_actions)

        self.ui_toolbar = self.addToolBar(translations[lang]["ui"])
        self.toolbarLabel(self.ui_toolbar, translations[lang]["ui"] + ": ")

        self.theme_combobox = QComboBox(self)
        self.theme_combobox.setStyleSheet(
            "QComboBox{background:#FFFFFF;color:#1d1d1f;border:1px solid #B0B0B0;"
            "border-radius:6px;padding:2px 8px;min-width:120px;}"
            "QComboBox QAbstractItemView{background:#FFFFFF;color:#1d1d1f;"
            "selection-background-color:#DCE6F7;selection-color:#000000;}"
        )
        for theme_code in theme_codes():
            self.theme_combobox.addItem(get_theme(theme_code).label, theme_code)
        theme_index = self.theme_combobox.findData(self.current_theme_code)
        self.theme_combobox.setCurrentIndex(max(theme_index, 0))
        self.theme_combobox.currentIndexChanged.connect(self.changeTheme)
        self.ui_toolbar.addWidget(self.theme_combobox)

        self.powersaveraction = QAction(
            translations[lang]["powersaver"], self, checkable=True
        )
        self.powersaveraction.setStatusTip(translations[lang]["powersaver_message"])
        self.powersaveraction.setChecked(readSetting("powerSaver", False, toBool))
        self.powersaveraction.toggled.connect(self.hybridSaver)
        self.ui_toolbar.addAction(self.powersaveraction)

        self.hide_ai_dock = self.createAction(
            "Docimo AI", "AI", self.toggleDock, QKeySequence("Ctrl+Shift+D")
        )
        self.ui_toolbar.addAction(self.hide_ai_dock)
        self.ui_toolbar.addAction(self.documentAreaSwap)

        self.orientationaction.setCheckable(True)
        self.ui_toolbar.addAction(self.orientationaction)

        self.ui_toolbar.addAction(self.helpAction)
        self.ui_toolbar.addAction(self.aboutAction)

        self.language_combobox = QComboBox(self)
        self.language_combobox.setStyleSheet("background-color:#000000; color:#FFFFFF;")
        for lcid, name in languages.items():
            self.language_combobox.addItem(name, lcid)

        self.languageFallbackIndex()

        self.language_combobox.currentIndexChanged.connect(self.changeLanguage)
        self.ui_toolbar.addWidget(self.language_combobox)
        self.addToolBarBreak()

        edit_actions = [
            self.alignleftevent,
            self.aligncenterevent,
            self.alignrightevent,
            self.alignjustifiedevent,
            self.findaction,
            self.replaceaction,
        ]
        self.edit_toolbar = add_toolbar("edit", edit_actions)

        font_actions = [
            self.bold,
            self.italic,
            self.underline,
            self.fontfamily,
            self.inc_fontaction,
            self.dec_fontaction,
            self.superscript,
            self.subscript,
        ]
        self.font_toolbar = add_toolbar("font", font_actions)

        list_actions = [self.bulletevent, self.numberedevent]
        self.list_toolbar = add_toolbar("list", list_actions)

        self.addToolBarBreak()

        color_actions = [
            self.color,
            self.backgroundcolor,
        ]
        self.color_toolbar = add_toolbar("color", color_actions)

        multimedia_actions = [
            self.addImageAction,
            self.addTableAction,
            self.addHyperlinkAction,
        ]
        self.multimedia_toolbar = add_toolbar("multimedia", multimedia_actions)

        self.imgomni_button = QToolButton(self)
        self.imgomni_button.setText("ImgOmni")
        self.imgomni_button.setPopupMode(QToolButton.InstantPopup)
        self.imgomni_button.setEnabled(False)
        self.imgomni_button.setStyleSheet(
            "QToolButton::menu-indicator { image: none; }"
        )

        self.imgomni_button.setMenu(self.buildImgOmniMenu(self.imgomni_button))
        self.multimedia_toolbar.addWidget(self.imgomni_button)

        zoom_levels = [25, 50, 75, 100, 125, 150, 175, 200, 250, 300, 350, 400, 500]
        self.zoom_level_combobox = QComboBox(self)
        self.zoom_level_combobox.setStyleSheet(
            "background-color:#000000; color:#FFFFFF;"
        )
        self.zoom_level_combobox.addItems([f"{level}%" for level in zoom_levels])
        initial_zoom = readSetting(
            "zoomLevel", 100, lambda v: int(str(v).replace("%", ""))
        )
        self.zoom_level_combobox.setCurrentText(f"{initial_zoom}%")
        self.zoom_level_combobox.currentTextChanged.connect(self.setZoomLevel)
        self.setZoomLevel(initial_zoom)
        self.ui_toolbar.addWidget(self.zoom_level_combobox)

        ai_button = self.ui_toolbar.widgetForAction(self.hide_ai_dock)
        if ai_button:
            ai_button.setObjectName("aiButton")
        self.updateFormattingButtons()

    def initNotice(self):
        lang = settings.value("appLanguage", "1033")
        self.readonly_notice = QWidget(self)
        self.readonly_notice.setStyleSheet("""
            background-color: rgba(255, 217, 102, 180);
            border-radius: 15px;
            padding: 5px;
            border: 1px solid rgba(255, 217, 102, 100);
            """)
        self.readonly_notice.setFixedHeight(56)

        layout = QHBoxLayout()
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(10)

        self.notice_label = QLabel(tr(lang, "protected_mode"))
        self.notice_label.setStyleSheet("color: black; font-weight: bold;")
        layout.addWidget(self.notice_label, 1)

        self.notice_button = QPushButton(tr(lang, "disable"))
        self.notice_button.setStyleSheet("""
            QPushButton {
                background-color: rgba(51, 51, 51, 200);
                color: #FFD966;
                font-weight: bold;
                border-radius: 5px;
                padding: 5px 12px;
            }
            QPushButton:hover {
                background-color: rgba(85, 85, 85, 220);
            }
            """)
        self.notice_button.clicked.connect(self.enableNoticeEdit)
        layout.addWidget(self.notice_button)

        self.readonly_notice.setLayout(layout)
        self.readonly_notice.hide()

        self.readonly_notice.setGeometry(0, 130, self.width(), 30)
        self.readonly_notice.raise_()

    def updateNoticePosition(self):
        if hasattr(self, "readonly_notice"):
            self.readonly_notice.setGeometry(
                0, 130, self.width(), self.readonly_notice.height()
            )

    def showNotice(self):
        if self.DocumentArea.isReadOnly():
            self.readonly_notice.show()

    def enableNoticeEdit(self):
        if self.file_name and self.file_name.lower().endswith(
            (".docx", ".rtf", ".msg", ".odt")
        ):
            self.toggleReadOnly()
            self.readonly_notice.show()
        else:
            self.toggleReadOnly()
            self.readonly_notice.hide()

    def setZoomLevel(self, value):
        if isinstance(value, str):
            value = int(value.replace("%", ""))

        zoom_level = value / 100.0
        if self._segmented_active and self._segmented is not None:
            self._segmented.set_zoom(zoom_level)
            return
        self.graphicsView.setTransform(QTransform().scale(zoom_level, zoom_level))

    def addTable(self):
        """MAIN-25: table parameters in a single dialog (instead of 4 sequential)."""
        lang = settings.value("appLanguage", "1033")
        dialog = QDialog(self)
        dialog.setWindowTitle(tr(lang, "table_style"))
        layout = QVBoxLayout(dialog)

        template_keys = [
            "simple_border",
            "dual_header_color",
            "minimalist_lines",
            "colored_rows",
        ]
        template_combo = QComboBox()
        template_combo.addItems(
            [
                tr(lang, "table_template_simple"),
                tr(lang, "table_template_dual"),
                tr(lang, "table_template_minimalist"),
                tr(lang, "table_template_colored"),
            ]
        )

        alignment_combo = QComboBox()
        alignment_values = ["left", "center", "right", "justify"]
        alignment_combo.addItems([tr(lang, key) for key in alignment_values])

        rows_spin = QSpinBox()
        rows_spin.setRange(1, 100)
        rows_spin.setValue(3)
        cols_spin = QSpinBox()
        cols_spin.setRange(1, 100)
        cols_spin.setValue(3)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel(tr(lang, "table_style_prompt")))
        row1.addWidget(template_combo)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel(tr(lang, "table_alignment_prompt")))
        row2.addWidget(alignment_combo)
        layout.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel(tr(lang, "rows")))
        row3.addWidget(rows_spin)
        row3.addWidget(QLabel(tr(lang, "columns")))
        row3.addWidget(cols_spin)
        layout.addLayout(row3)

        button_row = QHBoxLayout()
        button_row.addStretch()
        ok_button = QPushButton("OK")
        ok_button.setDefault(True)
        cancel_button = QPushButton(tr(lang, "cancel"))
        button_row.addWidget(ok_button)
        button_row.addWidget(cancel_button)
        layout.addLayout(button_row)

        ok_button.clicked.connect(dialog.accept)
        cancel_button.clicked.connect(dialog.reject)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            table_html = self.tableTemplates(
                template_keys[template_combo.currentIndex()],
                rows=rows_spin.value(),
                cols=cols_spin.value(),
                alignment=alignment_values[alignment_combo.currentIndex()],
            )
            cursor = self._editor.textCursor()
            cursor.insertHtml(table_html)
            self._editor.setTextCursor(cursor)

    def tableTemplates(self, template_id, rows, cols, alignment="center"):
        table_style = "border: 1px solid #ddd; border-collapse: collapse; width: 100%;"
        td_style = "padding: 8px; border: 1px solid #ddd; color: black;"
        th_style = "padding: 10px; border: 1px solid #ddd; color: black; width: 1%;"
        tr_styles = "background-color: #ffffff;"

        templates = {
            "simple_border": {
                "table_style": table_style,
                "td_style": td_style,
                "th_style": th_style,
                "tr_styles": "background-color: #ffffff;",
            },
            "dual_header_color": {
                "table_style": table_style,
                "td_style": "padding: 8px; border: 1px solid #ffcc00; color: black;",
                "th_style": "padding: 10px; border: 1px solid #ffcc00; color: black; background-color: #ffcc00;",
                "tr_styles": "background-color: #fff3e0;",
            },
            "minimalist_lines": {
                "table_style": table_style,
                "td_style": td_style,
                "th_style": "padding: 10px; border: 1px solid #ddd; background-color: #f2f2f2; color: black;",
                "tr_styles": "background-color: #f9f9f9;",
            },
            "colored_rows": {
                "table_style": table_style,
                "td_style": "padding: 8px; border: 1px solid #ffcc00; color: black;",
                "th_style": "padding: 10px; border: 1px solid #ffcc00; color: black; background-color: #ffcc00;",
                "tr_styles": "background-color: #fff3e0;",
            },
        }

        selected_template = templates.get(template_id, templates["simple_border"])
        table_style = selected_template["table_style"]
        td_style = selected_template["td_style"]
        th_style = selected_template["th_style"]
        tr_styles = selected_template["tr_styles"]

        table_html = f"""
            <div style="text-align: {alignment};">
                <table style="{table_style}">
                    <tr>
        """

        for i in range(cols):
            table_html += f'<th style="{th_style}"></th>'

        table_html += "</tr>"

        for i in range(rows):
            table_html += f'<tr style="{tr_styles}">'
            for j in range(cols):
                table_html += f'<td style="{td_style}"></td>'
            table_html += "</tr>"

        table_html += """
                </table>
            </div>
        """

        return table_html

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.updateNoticePosition()
        if hasattr(self, "status_bar"):
            self.update_status_bar()
        if (
            hasattr(self, "ai_widget")
            and self.ai_widget is not None
            and getattr(self, "_panel_anim", None) is None
        ):
            if getattr(self, "_panel_collapsed", False):
                widget_height = self.panelCollapsedHeight()
            else:
                widget_height = self.panelExpandedHeight()
            self.ai_widget.setMinimumHeight(widget_height)
            self.ai_widget.setMaximumHeight(widget_height)

            if not self.ai_widget.isHidden():
                self.updateAiWidgetPosition()

    def hybridSaver(self, checked):
        if checked:
            battery = psutil.sensors_battery()
            if battery:
                if battery.percent <= 35 and not battery.power_plugged:
                    # Ultra
                    self.adaptiveResponse = 6
                else:
                    # Standard
                    self.adaptiveResponse = 4
            else:
                # Global Standard
                self.adaptiveResponse = 2
        else:
            self.adaptiveResponse = fallbackValues["adaptiveResponse"]

        settings.setValue("adaptiveResponse", self.adaptiveResponse)
        settings.sync()

    @staticmethod
    def detectEncoding(file_path):
        try:
            with open(file_path, "rb") as file:
                raw_data = file.read(10240)
                result = chardet.detect(raw_data)
                return result.get("encoding", "utf-8")
        except Exception:  # noqa: BLE001
            return "utf-8"

    def resetDocumentArea(self):
        self.DocumentArea.clear()
        self.DocumentArea.setFontFamily(fallbackValues["fontFamily"])
        self.DocumentArea.setFontPointSize(max(1, fallbackValues["fontSize"]))
        self.DocumentArea.setFontWeight(
            QFont.Weight.Bold if fallbackValues["bold"] else QFont.Weight.Normal
        )
        self.DocumentArea.setFontItalic(fallbackValues["italic"])
        self.DocumentArea.setFontUnderline(fallbackValues["underline"])
        self.DocumentArea.setAlignment(fallbackValues["contentAlign"])
        self.DocumentArea.setTextColor(QColor(fallbackValues["contentColor"]))
        self.DocumentArea.setTextBackgroundColor(
            QColor(fallbackValues["contentBackgroundColor"])
        )

    def newFile(self):
        if self._segmented_active:
            self._exit_segmented()
        if not self.is_saved:
            decision = self.unsavedDecision()
            if decision == "cancel":
                return
            if decision == "save" and not self.saveProcess():
                return

        self.resetDocumentArea()
        self.directory = self.default_directory
        self.file_name = None
        self.is_saved = False
        self.updateTitle()

    def openFile(self, file_to_open=None):
        if self._segmented_active:
            self._exit_segmented()
        if file_to_open is None and not self.is_saved:
            decision = self.unsavedDecision()
            if decision == "cancel":
                return
            if decision == "save" and not self.saveProcess():
                return

        lang = settings.value("appLanguage", "1033")
        options = QFileDialog.Options()
        options |= QFileDialog.ReadOnly

        if file_to_open:
            selected_file = file_to_open
        else:
            selected_file, _ = QFileDialog.getOpenFileName(
                self,
                translations[lang]["open"] + f" - {application_display_name()} ",
                self.directory,
                fallbackValues["readFilter"],
                options=options,
            )

        if selected_file:
            self.file_name = selected_file
            lower_name = self.file_name.lower()
            try:
                automaticEncoding = WorkspaceWindow.detectEncoding(self.file_name)
            except Exception:  # noqa: BLE001
                automaticEncoding = "utf-8"

            if lower_name.endswith(".docx"):
                with open(self.file_name, "rb") as file:
                    try:
                        conversionLayer = mammoth.convert_to_html(file)
                        html_content = conversionLayer.value
                        if len(html_content) >= self.segmented_threshold:
                            self.openFileSegmented(html_content)
                            return
                        del conversionLayer
                        self.DocumentArea.setHtml(html_content)
                        del html_content
                        self.toggleReadOnly()
                        self.update_scene_rect(self.DocumentArea.height())
                    except Exception:  # noqa: BLE001
                        QMessageBox.warning(
                            self, trk("error"), trk("conversion_failed")
                        )
            else:
                if lower_name.endswith(".segdoc4"):
                    with open(self.file_name, "rb") as binfile:
                        head = binfile.read(8)
                    if head.startswith(b"SEGDOC4"):
                        self.openSegdoc4File(self.file_name)
                        return
                with open(self.file_name, "r", encoding=automaticEncoding) as file:
                    if lower_name.endswith(".segdoc4"):
                        content = file.read()
                        if len(content) >= self.segmented_threshold:
                            self.openFileSegmented(content)
                            return
                        self.DocumentArea.setHtml(content)
                    elif lower_name.endswith((".rtf", ".msg")):
                        try:
                            reader = dynaRTF(self.file_name)
                            html_content = reader.convert_to_html()
                            if len(html_content) >= self.segmented_threshold:
                                self.openFileSegmented(html_content)
                                return
                            self.DocumentArea.setHtml(html_content)
                            del html_content
                            self.toggleReadOnly()
                            self.update_scene_rect(self.DocumentArea.height())
                        except Exception as e:  # noqa: BLE001
                            QMessageBox.warning(
                                self, trk("error"), trk("open_failed").format(str(e))
                            )
                            self.DocumentArea.setPlainText("")
                    elif lower_name.endswith(".odt"):
                        try:
                            reader = dynaODT(self.file_name)
                            html_content = reader.convert_to_html()
                            if len(html_content) >= self.segmented_threshold:
                                self.openFileSegmented(html_content)
                                return
                            self.DocumentArea.setHtml(html_content)
                            del html_content
                            self.toggleReadOnly()
                            self.update_scene_rect(self.DocumentArea.height())
                        except Exception as odt_error:  # noqa: BLE001
                            QMessageBox.warning(
                                self,
                                trk("error"),
                                trk("open_failed").format(str(odt_error)),
                            )
                            self.DocumentArea.setPlainText("")
                    elif lower_name.endswith(".md"):
                        content = file.read()
                        if len(content) >= self.segmented_threshold:
                            document = QTextDocument()
                            document.setMarkdown(content)
                            html_content = document.toHtml()
                            del document
                            self.openFileSegmented(html_content)
                            return
                        self.DocumentArea.setMarkdown(content)
                    else:
                        content = file.read()
                        if len(content) >= self.segmented_threshold:
                            document = QTextDocument()
                            document.setPlainText(content)
                            html_content = document.toHtml()
                            del document
                            self.openFileSegmented(html_content)
                            return
                        self.DocumentArea.setPlainText(content)

            self.directory = os.path.dirname(self.file_name)
            self.is_saved = True
            self.refresh_pagination()
            self.updateTitle()

    @property
    def _editor(self):
        """The editor editing/format actions act on: the segmented
        window's ACTIVE segment, or the classic DocumentArea."""
        if self._segmented_active and self._segmented is not None:
            seg = self._segmented._active_seg
            if seg is not None:
                return seg
        return self.DocumentArea

    def _edit_undo(self):
        self._editor.undo()

    def _edit_redo(self):
        self._editor.redo()

    def _edit_cut(self):
        self._editor.cut()

    def _edit_copy(self):
        self._editor.copy()

    def _edit_paste(self):
        self._editor.paste()

    def _rebind_imgomni(self, editor):
        """Point ImgOmni at `editor` and rebuild its toolbar menu (the
        menu captures bound methods of the instance). The previous
        instance's cursor hook is disconnected so it can be collected."""
        old = self.imgomni
        if old is not None and old.editor is not editor:
            try:
                old.editor.cursorPositionChanged.disconnect(
                    old._check_image_availability
                )
            except (RuntimeError, TypeError):
                pass
        self.imgomni = ImgOmni(editor)
        self.imgomni.image_processed.connect(
            lambda msg: self.showToast(f"ImgOmni: {msg}", 2500)
        )
        self.imgomni.image_warning.connect(
            lambda msg: self.showToast(f"ImgOmni Warning: {msg}", 2500)
        )
        self.imgomni.image_availability_changed.connect(self.updateImgOmniActionStates)
        if hasattr(self, "imgomni_button"):
            old_menu = self.imgomni_button.menu()
            if old_menu is not None:
                old_menu.deleteLater()
            self.imgomni_button.setMenu(self.buildImgOmniMenu(self.imgomni_button))

    def _seg_stats_dirty(self):
        if getattr(self, "_seg_stats_timer", None) is not None:
            self._seg_stats_timer.start()

    def _on_segment_activated(self, view, index):
        seg = view._active_seg
        self.showToast(
            f"Segment {index} ACTIVE · pages {view.store.total_pages():,}", 5000
        )
        if seg is not None:
            self._rebind_imgomni(seg)
            # links open EXTERNALLY like the classic editor: setOpenLinks
            # (engine, content-safety) already blocks internal navigation
            if seg not in getattr(self, "_seg_links_bound", set()):
                seg.anchorClicked.connect(self.handleHyperlink)
                if not hasattr(self, "_seg_links_bound"):
                    self._seg_links_bound = set()
                self._seg_links_bound.add(seg)
            # the right-click menu (format/copy/paste, online services,
            # Docimo AI, ImgOmni) travels with the active segment
            if seg not in getattr(self, "_seg_ctx_bound", set()):
                seg.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                seg.customContextMenuRequested.connect(self._seg_context_requested)
                if not hasattr(self, "_seg_ctx_bound"):
                    self._seg_ctx_bound = set()
                self._seg_ctx_bound.add(seg)
            old = getattr(self, "_seg_stats_doc", None)
            if old is not None:
                try:
                    old.contentsChanged.disconnect(self._seg_stats_dirty)
                except (RuntimeError, TypeError):
                    pass
            self._seg_stats_doc = seg.document()
            self._seg_stats_doc.contentsChanged.connect(self._seg_stats_dirty)
        self.updateFormattingButtons()

    def _seg_context_requested(self, pos):
        self.showContextMenu(pos)

    def _seg_update_page_info(self):
        """Segmented page indicator: the current page from the S
        window's viewport center, the total from the store -- the same
        page_indicator cell the classic path builds (the scrollbar
        drives it, so it tracks scrolling and zoom live)."""
        win = self._segmented
        total_pages = win.store.total_pages()
        if total_pages <= 0:
            self.page_html = ""
            self._page_text = ""
            self.update_status_bar()
            return
        seg0 = win.store.segments[0]
        step = seg0.page_height + seg0.page_spacing
        if step <= 0:
            return
        viewport_center_y = win.viewport().height() / 2
        scene_y = win.mapToScene(0, int(viewport_center_y)).y()
        current_page = int(scene_y / step) + 1
        current_page = max(1, min(current_page, total_pages))
        page_text = tr(
            settings.value("appLanguage", "1033"), "page_indicator"
        ).format(current_page, total_pages)
        self.page_html = page_text
        self._page_text = page_text
        if not self._page_update_timer.isActive():
            self._page_update_timer.start()

    def _seg_scroll_changed(self, *_args):
        if self._segmented_active and self._segmented is not None:
            self._seg_update_page_info()

    def _segmented_text_sample(self):
        """Full text of the segmented document for the statistics: warm
        segments give their plain text; cold entries are tag-stripped
        from their cached html (the prefilter taster's reader -- no warm, no
        RAM spike)."""
        store = self._segmented.store
        parts = []
        for seg in store.segments:
            entry = store._cold.get(id(seg))
            if entry is None:
                parts.append(seg.toPlainText())
                continue
            html_src = entry.get("html")
            if html_src is None and store._mmap is not None:
                raw = store._mmap[entry["off"] : entry["off"] + entry["ln"]]
                if store._zstd:
                    import zstandard

                    raw = zstandard.decompress(raw)
                html_src = raw.decode("utf-8")
            if html_src:
                parts.append(html.unescape(_TAG_RE.sub("", html_src)))
        return "\n".join(parts)

    def _set_segmented_mode(self, active):
        # every toolbar item is routed: editing/formatting through
        self.updateFormattingButtons()

    def _connect_segmented(self, view):
        view.segmentActivated.connect(
            lambda index: self._on_segment_activated(view, index)
        )
        view.verticalScrollBar().valueChanged.connect(self._seg_scroll_changed)
        view.pageCountChanged.connect(self._seg_update_page_info)
        view.zoomChanged.connect(self._seg_scroll_changed)
        view.findProgress.connect(
            lambda done, total: self.showToast(
                f"find {done:,}/{total:,} ...", 2000
            )
        )
        view.findFinished.connect(
            lambda found: self.showToast(
                "Found" if found else "Not found", 4000
            )
        )
        view.replaceFinished.connect(
            lambda count: self.showToast(
                f"Replaced {count:,} occurrence(s)", 10000
            )
        )
        view.zoomChanged.connect(
            lambda zoom: self.showToast(
                f"Zoom {zoom * 100:.0f}%", 3000
            )
        )
        view.zoomChanged.connect(self._seg_zoom_synced)

    def _seg_zoom_synced(self, zoom):
        # Segmented wheel zoom mirrors into the toolbar combobox so the
        # classic zoomFromWheel state (percent + settings) stays honest.
        closest_zoom = min(
            [25, 50, 75, 100, 125, 150, 175, 200, 250, 300, 400, 500],
            key=lambda x: abs(x / 100.0 - zoom),
        )
        self.zoom_level_combobox.blockSignals(True)
        self.zoom_level_combobox.setCurrentText(f"{closest_zoom}%")
        self.zoom_level_combobox.blockSignals(False)
        settings.setValue("zoomLevel", closest_zoom)

    def _enter_segmented(self, view):
        if self._segmented is not None:
            self._exit_segmented()
        self.doc_layout.replaceWidget(self.graphicsView, view)
        if hasattr(view, "setFrameShape"):
            view.setFrameShape(QFrame.NoFrame)
        self.graphicsView.hide()
        self._segmented = view
        self._segmented_active = True
        if getattr(self, "ai_widget", None) is not None:
            self.ai_widget.raise_()
        if getattr(self, "_seg_stats_timer", None) is None:
            from PySide6.QtCore import QTimer as _QTimer

            self._seg_stats_timer = _QTimer(self)
            self._seg_stats_timer.setSingleShot(True)
            self._seg_stats_timer.setInterval(1500)
            self._seg_stats_timer.timeout.connect(self.updateStatistics)
        self._seg_stats_doc = None
        self._set_segmented_mode(True)
        self._connect_segmented(view)
        self._seg_update_page_info()
        view.set_desk_color(QColor(get_theme(self.current_theme_code).desk))
        view.setStyleSheet(getattr(self, "_scrollbar_css", ""))
        self.showToast(
            f"segments {len(view.store.segments)} · pages {view.store.total_pages():,}",
            10000,
        )

    def _exit_segmented(self):
        if self._segmented is None:
            return
        window = self._segmented
        self._segmented = None
        self._segmented_active = False
        self._set_segmented_mode(False)
        self._rebind_imgomni(self.DocumentArea)
        old = getattr(self, "_seg_stats_doc", None)
        if old is not None:
            try:
                old.contentsChanged.disconnect(self._seg_stats_dirty)
            except (RuntimeError, TypeError):
                pass
        self._seg_stats_doc = None
        if getattr(self, "_seg_stats_timer", None) is not None:
            self._seg_stats_timer.stop()
        # the bound-sets hold wrappers of segments that die with the
        # window - drop them so the next document starts clean
        self._seg_ctx_bound = set()
        self._seg_links_bound = set()
        self.doc_layout.replaceWidget(window, self.graphicsView)
        self.graphicsView.show()
        if not self.DocumentArea.isReadOnly():
            self.readonly_notice.hide()
        window.setParent(None)
        window.deleteLater()
        # exit-drain: the deferred delete and the window's zero-timer
        for _ in range(4):
            QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)
            gc.collect()
            QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.update_page_info()
        self.updateTitle()
        self.showToast("Back to paginated text view", 5000)

    def openFileSegmented(self, html_content):
        try:
            self.showToast(
                f"Slicing {len(html_content) / (1024 * 1024):.1f} MB into segments ..."
            )
            QApplication.processEvents()
            store, _stats = SegmentStore.from_html_streaming(html_content)
            self._enter_segmented(SegmentedWindow(store, cold_window=True))
            if self.file_name:
                self.directory = os.path.dirname(self.file_name)
            self.is_saved = True
            self.updateTitle()
            self.updateStatistics()
            return True
        except Exception as e:
            logger.exception("segmented route failed (openFileSegmented)")
            self.showToast(
                f"Segmented route failed: {e} -- staying on paginated view", 10000
            )
            QMessageBox.warning(self, trk("error"), trk("open_failed").format(str(e)))
            return False

    def openSegdoc4File(self, path):
        try:
            self.showToast(
                f"Opening {os.path.basename(path)} (cold) ..."
            )
            QApplication.processEvents()
            store = SegmentStore.load(path, early_cool=True)
            self._enter_segmented(SegmentedWindow(store, cold_window=True))
            self.directory = os.path.dirname(path)
            self.is_saved = True
            self.updateTitle()
            self.updateStatistics()
            return True
        except Exception as e:
            logger.exception("segmented route failed (openSegdoc4File)")
            self.showToast(
                f"Segmented route failed: {e} -- staying on paginated view", 10000
            )
            QMessageBox.warning(self, trk("error"), trk("open_failed").format(str(e)))
            return False

    def saveProcessSegmented(self):
        if not (self.file_name or "").lower().endswith(".segdoc4"):
            QMessageBox.warning(
                self,
                trk("error"),
                "Segmented view saves .segdoc4 only - use Save As with a .segdoc4 name.",
            )
            return False
        size = self._segmented.store.save(self.file_name)
        self.is_saved = True
        self.updateTitle()
        self.showToast(
            f"Saved {size / (1024 * 1024):.1f} MB", 6000
        )
        return True

    def saveFile(self):
        self.saveProcess()

    def saveAs(self):
        lang = settings.value("appLanguage", "1033")
        options = QFileDialog.Options()
        options |= QFileDialog.ReadOnly
        selected_file, _ = QFileDialog.getSaveFileName(
            self,
            translations[lang]["save_as"] + f" - {application_display_name()}",
            self.directory,
            fallbackValues["writeFilter"],
            options=options,
        )
        if not selected_file:
            return False
        self.file_name = selected_file
        self.directory = os.path.dirname(self.file_name)
        return self.saveProcess()

    def saveProcess(self):
        if self._segmented_active:
            return self.saveProcessSegmented()

        if not self.file_name:
            return self.saveAs()

        if self.file_name.lower().endswith((".docx", ".rtf", ".msg", ".odt")):
            return self.saveAs()

        try:
            with open(self.file_name, "w", encoding="utf-8") as file:
                if self.file_name.lower().endswith(".segdoc4"):
                    file.write(self.DocumentArea.toHtml())
                elif self.file_name.lower().endswith(".md"):
                    file.write(self.DocumentArea.toMarkdown())
                else:
                    file.write(self.DocumentArea.toPlainText())
        except OSError:
            QMessageBox.warning(
                self,
                trk("save"),
                trk("save_failed").format(self.file_name),
            )
            return False

        self.is_saved = True
        self.showToast(trk("saved"), 2000)
        self.updateTitle()
        return True

    def printDocument(self):
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPageOrientation(
            QPageLayout.Orientation.Landscape
            if self.orientationaction.isChecked()
            else QPageLayout.Orientation.Portrait
        )
        printer.setPageMargins(QMargins(10, 10, 10, 10), QPageLayout.Millimeter)

        if self.file_name:
            printer.setDocName(self.file_name)

        preview_dialog = QPrintPreviewDialog(printer, self)
        preview_dialog.paintRequested.connect(self.printPages)
        preview_dialog.exec()

    def printPages(self, printer):
        if self._segmented_active and self._segmented is not None:
            self._print_pages_segmented(printer)
            return
        self._print_pages_classic(printer)

    def _print_pages_segmented(self, printer):
        """Segmented print: paints every store page from its segment's
        own page breaks, global page order. Cold segments are warmed
        first -- printing needs their content (the find path's
        on-demand rule, applied whole)."""
        store = self._segmented.store
        if store.total_pages() < 1:
            return
        for k, seg in enumerate(store.segments):
            if store.is_cold(seg):
                self.showToast(
                    f"Preparing print ... segment {k + 1}/{len(store.segments)}",
                    4000,
                )
                QApplication.processEvents()
                store.warm(seg)
        first = store.segments[0]
        printer.setFullPage(True)
        painter = QPainter(printer)
        resolution = printer.resolution()
        margin_px = (10.0 / 25.4) * resolution
        printable = QRectF(
            margin_px,
            margin_px,
            printer.width() - 2.0 * margin_px,
            printer.height() - 2.0 * margin_px,
        )
        if printable.isEmpty() or printable.width() <= 0 or printable.height() <= 0:
            painter.end()
            return
        scale = min(
            printable.width() / first.page_width,
            printable.height() / first.page_height,
        )
        offset_x = (
            printable.left() + (printable.width() - first.page_width * scale) / 2.0
        )
        offset_y = (
            printable.top() + (printable.height() - first.page_height * scale) / 2.0
        )
        printed = 0
        for seg in store.segments:
            breaks = seg._page_breaks
            layout = seg.document().documentLayout()
            for j in range(len(breaks) - 1):
                if printed > 0:
                    printer.newPage()
                painter.save()
                painter.translate(offset_x, offset_y)
                painter.scale(scale, scale)
                y_start = breaks[j]
                y_end = breaks[j + 1]
                painter.setClipRect(
                    QRectF(seg.margin, seg.margin, seg.content_width, y_end - y_start)
                )
                painter.translate(seg.margin, seg.margin - y_start)
                ctx = QAbstractTextDocumentLayout.PaintContext()
                ctx.palette = seg.palette()
                ctx.clip = QRectF(0, y_start, seg.content_width, y_end - y_start)
                layout.draw(painter, ctx)
                painter.restore()
                printed += 1
        painter.end()

    def _print_pages_classic(self, printer):
        """Prints the paginated document page by page with real margins.

        QTextEdit::print_ ignores the 10 mm margins in full-page mode, so
        the content lands at the paper corner (0, 0). We draw each
        paginated page ourselves (same breaks as the screen) scaled into
        the printer's printable rectangle - what you see is what prints.
        """
        area = self.DocumentArea
        doc = area.document()
        layout = doc.documentLayout()
        breaks = area._page_breaks
        num_pages = area.get_page_count()
        if num_pages < 1 or len(breaks) < 2:
            return

        printer.setFullPage(True)
        painter = QPainter(printer)
        # Printable area in device pixels. QPageLayout.Unit.DevicePixel is
        resolution = printer.resolution()
        margin_px = (10.0 / 25.4) * resolution
        printable = QRectF(
            margin_px,
            margin_px,
            printer.width() - 2.0 * margin_px,
            printer.height() - 2.0 * margin_px,
        )
        if printable.isEmpty() or printable.width() <= 0 or printable.height() <= 0:
            painter.end()
            return

        scale = min(
            printable.width() / area.page_width,
            printable.height() / area.page_height,
        )
        offset_x = (
            printable.left() + (printable.width() - area.page_width * scale) / 2.0
        )
        offset_y = (
            printable.top() + (printable.height() - area.page_height * scale) / 2.0
        )

        for i in range(num_pages):
            if i > 0:
                printer.newPage()
            painter.save()
            painter.translate(offset_x, offset_y)
            painter.scale(scale, scale)

            y_start = breaks[i]
            y_end = breaks[i + 1]
            painter.setClipRect(
                QRectF(
                    area.margin,
                    area.margin,
                    area.content_width,
                    y_end - y_start,
                )
            )
            painter.translate(area.margin, area.margin - y_start)

            ctx = QAbstractTextDocumentLayout.PaintContext()
            ctx.palette = area.palette()
            ctx.clip = QRectF(
                0,
                y_start,
                area.content_width,
                y_end - y_start,
            )
            layout.draw(painter, ctx)
            painter.restore()

        painter.end()

    def addImage(self):
        lang = settings.value("appLanguage", "1033")
        options = QFileDialog.Options()
        options |= QFileDialog.ReadOnly
        selected_file, _ = QFileDialog.getOpenFileName(
            self,
            translations[lang]["open"],
            self.directory,
            fallbackValues["mediaFilter"],
            options=options,
        )
        if selected_file:
            mime_type, _ = mimetypes.guess_type(selected_file)
            if mime_type is None:
                mime_type = "image/png"

            with open(selected_file, "rb") as file:
                data = file.read()
                data = base64.b64encode(data).decode("utf-8")
                img_tag = (
                    f'<img src="data:{html.escape(mime_type, quote=True)};base64,{data}"'
                    f' style="max-width: 100%; height: auto;"/>'
                )
                self._editor.insertHtml(img_tag)

    def viewAbout(self):
        self.about_window = AboutWindow()
        self.about_window.show()

    def viewHelp(self):
        help_window = HelpWindow(self)
        help_window.show()

    def _applyListStyle(self, style):
        cursor = self._editor.textCursor()
        cursor.beginEditBlock()

        selected_text = cursor.selectedText()
        lines = selected_text.split("\n")
        char_format = cursor.charFormat()

        for line in lines:
            if line.strip():
                cursor.insertList(style)
                cursor.insertText(line)
                cursor.insertBlock()
            else:
                cursor.insertBlock()

        cursor.mergeCharFormat(char_format)

        cursor.endEditBlock()

    def bulletList(self):
        self._applyListStyle(QTextListFormat.ListDisc)

    def numberedList(self):
        self._applyListStyle(QTextListFormat.ListDecimal)

    def handleHyperlink(self, url):
        link = url.toString()

        if link.lower().startswith(("http", "https", "mailto", "ftp", "file")):
            QDesktopServices.openUrl(url)
        else:
            pass

    def addHyperlink(self):
        """MAIN-25: hyperlink parameters in a single dialog (instead of 3 sequential)."""
        lang = settings.value("appLanguage", "1033")
        dialog = QDialog(self)
        dialog.setWindowTitle(tr(lang, "hyperlink"))
        layout = QVBoxLayout(dialog)

        protocol_combo = QComboBox()
        protocols = ["http", "https", "ftp", "mailto", "file"]
        protocol_combo.addItems(protocols)

        name_input = QLineEdit()
        url_input = QLineEdit()

        row1 = QHBoxLayout()
        row1.addWidget(QLabel(tr(lang, "protocol_select")))
        row1.addWidget(protocol_combo)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel(tr(lang, "name_prompt")))
        row2.addWidget(name_input)
        layout.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel(tr(lang, "url_prompt")))
        row3.addWidget(url_input)
        layout.addLayout(row3)

        button_row = QHBoxLayout()
        button_row.addStretch()
        ok_button = QPushButton("OK")
        ok_button.setDefault(True)
        cancel_button = QPushButton(tr(lang, "cancel"))
        button_row.addWidget(ok_button)
        button_row.addWidget(cancel_button)
        layout.addLayout(button_row)

        ok_button.clicked.connect(dialog.accept)
        cancel_button.clicked.connect(dialog.reject)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        name = name_input.text().strip()
        url = url_input.text().strip()
        if not name or not url:
            return

        if not url.lower().startswith(("http", "https", "mailto", "ftp", "file")):
            url = protocol_combo.currentText() + "://" + url

        html_content = (
            f'<a href="{html.escape(url, quote=True)}">'
            f"{html.escape(name, quote=True)}</a>"
        )
        cursor = self._editor.textCursor()
        cursor.insertHtml(html_content)
        self._editor.setTextCursor(cursor)

    def contentAlign(self, alignment):
        self._editor.setAlignment(alignment)

    def contentBold(self):
        font = self._editor.currentFont()
        font.setBold(not font.bold())
        self._editor.setCurrentFont(font)

    def contentItalic(self):
        font = self._editor.currentFont()
        font.setItalic(not font.italic())
        self._editor.setCurrentFont(font)

    def contentUnderline(self):
        font = self._editor.currentFont()
        font.setUnderline(not font.underline())
        self._editor.setCurrentFont(font)

    def contentColor(self):
        color = QColorDialog.getColor()
        if color.isValid():
            self._editor.setTextColor(color)

    def contentBGColor(self):
        color = QColorDialog.getColor()
        if color.isValid():
            self._editor.setTextBackgroundColor(color)

    def contentFont(self):
        ok, font = QFontDialog.getFont(self._editor.currentFont(), None)
        if ok and isinstance(font, QFont):
            self._editor.setCurrentFont(font)

    def _toggleScript(self, target):
        cursor = self._editor.textCursor()
        if not cursor.hasSelection():
            return

        fmt = QTextCharFormat()
        current_format = cursor.charFormat()

        if current_format.verticalAlignment() == target:
            fmt.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignBaseline)
        else:
            fmt.setVerticalAlignment(target)

        cursor.mergeCharFormat(fmt)
        self._editor.mergeCurrentCharFormat(fmt)

    def contentSuperscript(self):
        self._toggleScript(QTextCharFormat.VerticalAlignment.AlignSuperScript)

    def contentSubscript(self):
        self._toggleScript(QTextCharFormat.VerticalAlignment.AlignSubScript)

    def _stepFontSize(self, delta):
        font = self._editor.currentFont()
        threshold = 0 if delta > 0 else 1
        if font.pointSize() > threshold:
            font.setPointSize(font.pointSize() + delta)
        elif font.pixelSize() > threshold:
            font.setPixelSize(font.pixelSize() + delta)
        elif delta > 0:
            font.setPointSize(12)
        self._editor.setCurrentFont(font)

    def incFont(self):
        self._stepFontSize(1)

    def decFont(self):
        self._stepFontSize(-1)

    def find(self):
        lang = settings.value("appLanguage", "1033")
        text, ok = QInputDialog.getText(
            self,
            translations[lang]["find"],
            translations[lang]["find"],
        )

        if ok and text:
            self.findText(text)

    def findText(self, text):
        lang = settings.value("appLanguage", "1033")
        if self._segmented_active and self._segmented is not None:
            found = self._segmented.find_next(text)
        else:
            found = self.DocumentArea.find(text)
        if not found:
            QMessageBox.information(self, translations[lang]["find"], "0")

    def replace(self):
        lang = settings.value("appLanguage", "1033")
        self.replace_dialog = QDialog(self)
        self.replace_dialog.setWindowTitle(translations[lang]["replace"])
        self.replace_dialog.setModal(True)

        layout = QVBoxLayout()

        self.find_label = QLabel(translations[lang]["find"])
        layout.addWidget(self.find_label)

        self.find_input = QLineEdit()
        layout.addWidget(self.find_input)

        self.replace_label = QLabel(translations[lang]["replace"])
        layout.addWidget(self.replace_label)

        self.replace_input = QLineEdit()
        layout.addWidget(self.replace_input)

        self.replace_next_button = QPushButton(translations[lang]["replace"] + " next")
        self.replace_next_button.clicked.connect(self.replace_next)
        layout.addWidget(self.replace_next_button)

        self.replace_all_button = QPushButton(translations[lang]["replace"] + " all")
        self.replace_all_button.clicked.connect(self.replace_all)
        layout.addWidget(self.replace_all_button)

        self.cancel_button = QPushButton(translations[lang]["cancel"])
        self.cancel_button.clicked.connect(self.replace_dialog.reject)
        layout.addWidget(self.cancel_button)

        self.replace_dialog.setLayout(layout)
        self.find_input.setFocus()

        self.replace_dialog.exec()

    def replace_next(self):
        lang = settings.value("appLanguage", "1033")
        find_text = self.find_input.text()
        replace_text = self.replace_input.text()

        if self._segmented_active and self._segmented is not None:
            found = self._segmented.find_next(find_text)
        else:
            found = self.DocumentArea.find(find_text)
        if found:
            editor = self._editor
            cursor = editor.textCursor()
            cursor.insertText(replace_text)
            editor.setTextCursor(cursor)
        else:
            QMessageBox.information(
                self,
                translations[lang]["replace"],
                "0",
            )

    def replace_all(self):
        lang = settings.value("appLanguage", "1033")
        find_text = self.find_input.text()
        replace_text = self.replace_input.text()

        if not find_text:
            return

        if self._segmented_active and self._segmented is not None:
            self._segmented.replace_all_async(find_text, replace_text)
            return

        self.DocumentArea.moveCursor(QTextCursor.Start)
        cursor = self.DocumentArea.textCursor()
        cursor.beginEditBlock()
        count = 0
        try:
            while self.DocumentArea.find(find_text):
                cursor = self.DocumentArea.textCursor()
                cursor.insertText(replace_text)
                self.DocumentArea.setTextCursor(cursor)
                count += 1
        finally:
            cursor.endEditBlock()

        QMessageBox.information(
            self,
            translations[lang]["replace"],
            f"{count}",
        )


def main():
    if "--version" in sys.argv:
        print(f"Segmentillion {__version__}")
        return
    if "--help" in sys.argv or "-h" in sys.argv:
        print("Usage: segmentillion [document]")
        return
    logging.basicConfig(level=logging.WARNING)
    global app
    if getattr(sys, "frozen", False):
        applicationPath = sys._MEIPASS
    elif __file__:
        applicationPath = os.path.dirname(__file__)
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(os.path.join(applicationPath, fallbackValues["icon"])))
    app.setOrganizationName("Segmentillion")
    app.setApplicationName("Segmentillion")
    app.setApplicationDisplayName(f"Segmentillion {__brandingversion__}")
    app.setApplicationVersion(__version__)
    ws = ControlInfoWindow(workspace_factory=WorkspaceWindow)
    ws.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
