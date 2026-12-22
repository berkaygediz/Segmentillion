"""Capture the Segmentillion project banner from the running application.

Run from a real desktop session with a display (not offscreen):

    python scripts/capture_banner.py

The capture opens a full-screen dark-theme window at 50% zoom, loads a plain
two-page document in portrait orientation, and saves a 1920 x 1080 image to
images/banner/segmentillion_banner.png. The window is shown through the native
Qt platform plugin so text renders with system fonts.
"""

from __future__ import annotations

import argparse
import base64
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont, QTextCursor, QTextFormat
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

DEFAULT_OUTPUT = ROOT / "images" / "banner" / "segmentillion_banner.png"
ZOOM = 50


def build_html(icon_path: Path) -> str:
    icon_b64 = base64.b64encode(icon_path.read_bytes()).decode("ascii")
    return f"""
<html>
<body style="font-family:'Segoe UI'; font-size:14pt;">
<p align="center" style="margin-top:0px; margin-bottom:10px;"><img src="data:image/png;base64,{icon_b64}" width="96" height="96"></p>
<p align="center" style="font-size:24pt; font-weight:600; margin-top:0px; margin-bottom:6px;">Segmentillion</p>
<p style="margin-top:0px; margin-bottom:14px;">Segmentillion is a desktop word processor built for long-form writing. It combines a rich-text editor with paginated pages, so the screen reflects the printed layout of the document.</p>
<p style="margin-top:0px; margin-bottom:14px;">Documents are stored in the SEGDOC4 format. Everyday files contain readable HTML. Large files are split into segments, and only the pages near the current position are loaded while the rest remain compressed.</p>
<p style="margin-top:0px; margin-bottom:14px;">The editor supports fonts, alignment, lists, tables, images, and hyperlinks. Files can be opened from DOCX, ODT, RTF, MSG, Markdown, plain text, and SEGDOC4.</p>
<p style="margin-top:0px; margin-bottom:14px;">The status bar reports the current page, word count, character count, line count, paragraph count, and reading time. Pages use A4 dimensions with margins and line-aware page breaks.</p>
<p style="margin-top:0px; margin-bottom:14px;">The interface is available in six themes and fourteen languages. Local models and compatible remote providers can be configured for Docimo AI when assistance is needed.</p>
<p style="margin-top:0px; margin-bottom:14px;">Printing uses the same page layout as the editor. Margins, page breaks, and wrapped lines are preserved, so the printed document matches the pages shown on screen.</p>
<p style="page-break-before:always; margin-top:0px; margin-bottom:14px;">Large documents benefit from segmented storage. When a file grows beyond the configured threshold, Segmentillion divides the content into segments and keeps the active segment in memory. This keeps opening, editing, and saving responsive without changing the document itself.</p>
<p style="margin-top:0px; margin-bottom:14px;">Saving a document writes the current content back to SEGDOC4. A small file stays as readable HTML, while a segmented file keeps its index and compressed frames. The format is documented in the repository and is covered by the test suite.</p>
<p style="margin-top:0px; margin-bottom:14px;">Segmentillion is developed by Berkay Gediz and distributed under the Apache License 2.0.</p>
</body>
</html>
"""


def capture(output: Path) -> None:
    from segmentillion import __brandingversion__

    app = QApplication.instance() or QApplication(sys.argv[:1])
    if app.platformName() == "offscreen":
        raise RuntimeError(
            "capture_banner.py needs a real display; do not set QT_QPA_PLATFORM=offscreen"
        )
    app.setOrganizationName("Segmentillion")
    app.setApplicationName("Segmentillion")
    app.setApplicationDisplayName(f"Segmentillion {__brandingversion__}")

    from segmentillion.modules.appstate import settings

    session_path = Path(settings._path)
    session_backup = session_path.read_bytes() if session_path.exists() else None

    settings.remove("fileName")
    settings.remove("windowScale")
    settings.remove("isSaved")
    settings.remove("scrollPosition")
    settings.setValue("appLanguage", "1033")
    settings.setValue("appTheme", "dark")
    settings.setValue("zoomLevel", ZOOM)
    settings.setValue("adaptiveResponse", 1)
    settings.sync()

    import segmentillion.main as app_module

    app_module.app = app
    state: dict[str, object] = {}

    def finish() -> None:
        if session_backup is None:
            try:
                session_path.unlink()
            except OSError:
                pass
        else:
            session_path.write_bytes(session_backup)

    def configure() -> None:
        window = state["window"]
        window.DocumentArea.setReadOnly(False)
        window.DocumentArea.setHtml(build_html(ROOT / "segmentillion_icon.png"))
        window.DocumentArea.document().setDefaultFont(QFont("Segoe UI", 12))

        block = window.DocumentArea.document().begin()
        while block.isValid():
            if block.text().startswith(
                "Large documents benefit from segmented storage."
            ):
                cursor = QTextCursor(block)
                block_format = block.blockFormat()
                block_format.setPageBreakPolicy(
                    QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore
                )
                cursor.setBlockFormat(block_format)
                break
            block = block.next()

        window.DocumentArea.setReadOnly(False)
        window.readonly_notice.hide()
        window.apply_theme("dark")
        window.zoom_level_combobox.blockSignals(True)
        window.zoom_level_combobox.setCurrentText(f"{ZOOM}%")
        window.zoom_level_combobox.blockSignals(False)
        window.setZoomLevel(ZOOM)
        window.refresh_pagination()
        window.update_scene_rect(window.DocumentArea.height())
        window.is_saved = True
        window.updateTitle()
        window.update_page_info()
        window.updateStatistics()
        window.graphicsView.verticalScrollBar().setValue(0)
        window.update_virtual_window()
        window.showFullScreen()
        QTimer.singleShot(3400, capture_frame)

    def capture_frame() -> None:
        window = state["window"]
        app.processEvents()
        window.is_saved = True
        window.updateTitle()
        window.update_page_info()
        window.update_status_bar()
        app.processEvents()
        pages = window.DocumentArea.get_page_count()
        if pages != 2:
            raise RuntimeError(
                f"expected a two-page banner document, got {pages} pages"
            )
        pixmap = window.grab()
        output.parent.mkdir(parents=True, exist_ok=True)
        if not pixmap.save(str(output)):
            raise RuntimeError(f"could not save banner to {output}")
        print(
            f"Banner saved to {output} ({pixmap.width()} x {pixmap.height()}, "
            f"{pages} pages at {ZOOM}% zoom)"
        )
        window.is_saved = True
        window.close()
        app.quit()

    def setup() -> None:
        window = app_module.WorkspaceWindow()
        state["window"] = window
        QTimer.singleShot(800, configure)

    QTimer.singleShot(0, setup)
    try:
        app.exec()
    finally:
        finish()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    capture(args.output.resolve())


if __name__ == "__main__":
    main()
