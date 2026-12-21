"""Project integrity tests. Run from the repository root:

    python tests/run_all.py
"""

from __future__ import annotations

import gc
import json
import os
import re
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from segmentillion import __brandingversion__, __version__

results: list[bool] = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")


def main():
    check("application version", __version__ == "1.0.0.0", __version__)
    check(
        "branding version format",
        bool(re.fullmatch(r"\d{4}\.\d{2}", __brandingversion__)),
        __brandingversion__,
    )

    package_versions = {}
    for module_name in (
        "dynaodt",
        "dynartf",
        "imgomni",
        "paginated_document_view",
        "paginated_segment_view",
    ):
        module = __import__(module_name)
        package_versions[module_name] = getattr(module, "__version__", None)
    check(
        "library versions",
        all(version == "1.0.0" for version in package_versions.values()),
        package_versions,
    )

    # --- session store ---------------------------------------------------
    from segmentillion.modules.appstate import SessionStore

    with tempfile.TemporaryDirectory() as tmp:
        session_path = os.path.join(tmp, "session.json")
        store = SessionStore.__new__(SessionStore)
        store._path = session_path
        store._data = {}
        store.setValue("appLanguage", "1055")
        store.setValue("content", "<p>must not be persisted</p>")
        store.setValue("zoomLevel", 125)
        store.sync()
        persisted = json.loads(Path(session_path).read_text(encoding="utf-8"))
        check(
            "session store ignores content",
            persisted.get("appLanguage") == "1055"
            and persisted.get("zoomLevel") == 125
            and "content" not in persisted,
            persisted,
        )
        reloaded = SessionStore.__new__(SessionStore)
        reloaded._path = session_path
        reloaded._data = {}
        reloaded._load()
        check(
            "session store reload",
            reloaded.value("appLanguage") == "1055"
            and reloaded.value("missing", "fallback") == "fallback",
        )
        reloaded.remove("zoomLevel")
        check("session store remove", reloaded.value("zoomLevel") is None)

    # --- LLM thinking tags ----------------------------------------------
    from segmentillion.modules.llm_common import parseThinkingTags, stripThinkTags

    thinking, response, streaming = parseThinkingTags(
        "<think>plan</think>answer"
    )
    check(
        "thinking tags parsed",
        thinking == "plan" and response == "answer" and streaming is False,
    )
    thinking, response, streaming = parseThinkingTags("<think>still thinking")
    check(
        "streaming thinking detected",
        thinking == "still thinking" and response == "" and streaming is True,
    )
    check(
        "strip think tags",
        stripThinkTags("a<think>x</think>b") == "axb",
    )

    # --- SEGDOC4 container ----------------------------------------------
    from paginated_segment_view import SegmentStore

    html = "".join(f"<p>root check {index}</p>" for index in range(120))
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "root.segdoc4")
        store = SegmentStore(html, segment_blocks=40)
        store.save(path)
        raw = Path(path).read_bytes()
        check(
            "SEGDOC4 magic and structure",
            raw[:8] == b"SEGDOC4\x00" and len(raw) > 20,
            raw[:8],
        )
        warm = SegmentStore.load(path)
        check(
            "SEGDOC4 content round-trip",
            len(warm.segments) == len(store.segments)
            and "root check 119" in warm.segments[-1].document().toPlainText(),
        )
        cold = SegmentStore.load(path, early_cool=True)
        check(
            "SEGDOC4 cold open",
            len(cold.segments) == len(store.segments)
            and all(cold.is_cold(segment) for segment in cold.segments)
            and cold.total_pages() >= 1,
        )
        del cold
        gc.collect()

    # --- application smoke ----------------------------------------------
    import segmentillion.main as app_module

    app_module.app = app
    window = app_module.WorkspaceWindow()
    window.show()
    app.processEvents()
    check("main window boots", window.isVisible())
    check(
        "native status bar visible",
        window.status_bar.isVisible()
        and not hasattr(window, "glass_bar")
        and window.statistics_label.objectName() == "segmentillionStatusStats",
    )
    check(
        "AI panel bottom inset",
        window.panelBottomInset() >= 8,
        window.panelBottomInset(),
    )
    about = app_module.AboutWindow(window)
    about_text = about.about_label.text()
    check(
        "about dialog accurate",
        "Apache License 2.0" in about_text
        and __version__ in about_text
        and "GPL" not in about_text,

    )
    help_window = app_module.HelpWindow(window)
    check(
        "help dialog populated",
        "Segmentillion" in help_window.help_label.text()
        or len(help_window.help_label.text()) > 100,
    )
    with tempfile.TemporaryDirectory() as tmp:
        document_path = os.path.join(tmp, "document.SEGDOC4")
        window.file_name = document_path
        window.DocumentArea.setHtml("<p>Document round trip</p>")
        saved = window.saveProcess()
        check(
            "app saves segdoc4 document",
            saved and "Document round trip" in Path(document_path).read_text(encoding="utf-8"),
        )
        second = app_module.WorkspaceWindow()
        second.show()
        app.processEvents()
        second.openFile(document_path)
        app.processEvents()
        check(
            "app opens segdoc4 document",
            "Document round trip" in second.DocumentArea.toPlainText(),
        )
        second.is_saved = True
        second.close()
    window.DocumentArea.setHtml(
        "<p>" + " ".join(f"word{i}" for i in range(3000)) + "</p>"
    )
    window.refresh_pagination()
    app.processEvents()
    check(
        "long paragraph paginates",
        window.DocumentArea.get_page_count() > 1,
        f"pages={window.DocumentArea.get_page_count()}",
    )
    window.DocumentArea.setHtml("<p>One two three four five</p>")
    window.refresh_pagination()
    window.updateStatistics()
    check(
        "status bar shows document statistics",
        len(window._stats_visible) >= 5
        and all(part.strip() for part in window._stats_visible)
        and window.statistics_label.isVisible(),
        window.statistics_label.text(),
    )
    window.DocumentArea.setHtml("<p>Reset</p>")
    window.refresh_pagination()
    about.close()
    help_window.close()
    window.is_saved = True
    window.close()
    app.processEvents()

    passed = sum(results)
    total = len(results)
    print()
    print(f"RESULT: {passed}/{total} CHECKS PASSED")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
