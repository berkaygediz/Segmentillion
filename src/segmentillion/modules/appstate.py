import json
import os

from PySide6.QtCore import QCoreApplication, QStandardPaths


class SessionStore:
    """JSON session store under AppDataLocation.

    Document content ('content') is never persisted.
    """

    PERSISTENT_KEYS = (
        "windowScale",
        "defaultDirectory",
        "fileName",
        "isSaved",
        "scrollPosition",
        "appTheme",
        "appLanguage",
        "adaptiveResponse",
        "zoomLevel",
    )

    def __init__(self):
        base = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppDataLocation
        )
        os.makedirs(base, exist_ok=True)
        self._path = os.path.join(base, "session.json")
        self._data = {}
        self._load()

    # --- QSettings compatibility layer ---
    def value(self, key, defaultValue=None):
        if key in self._data:
            return self._data[key]
        return defaultValue

    def setValue(self, key, value):
        if key == "content":
            return  # rule: unwanted content is never persisted
        self._data[key] = value

    def remove(self, key):
        self._data.pop(key, None)

    def sync(self):
        try:
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as file:
                json.dump(self._data, file, ensure_ascii=False, indent=2)
            os.replace(tmp, self._path)  # atomic write
        except OSError:
            pass

    # --- internals ---
    def _load(self):
        try:
            with open(self._path, "r", encoding="utf-8") as file:
                loaded = json.load(file)
            if isinstance(loaded, dict):
                self._data.update(loaded)
        except OSError, ValueError:
            pass


QCoreApplication.setOrganizationName("Segmentillion")
QCoreApplication.setApplicationName("Segmentillion")

settings = SessionStore()
