"""Rotate an inline data-URL image in a Qt text editor."""

import base64
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from imgomni import ImgOmni
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QTextEdit


def make_data_url():
    image = QImage(64, 40, QImage.Format.Format_RGB32)
    image.fill(QColor("#45e0b5"))
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    encoded = base64.b64encode(bytes(data)).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    editor = QTextEdit()
    editor.setHtml(f'<img src="{make_data_url()}" />')
    cursor = editor.textCursor()
    cursor.setPosition(0)
    editor.setTextCursor(cursor)

    processor = ImgOmni(editor)
    messages = []
    processor.image_processed.connect(messages.append)

    before = processor.data_url_to_qimage(processor.get_data_url())
    processor.rotate_90_degrees()
    after = processor.data_url_to_qimage(processor.get_data_url())

    print(f"before: {before.width()}x{before.height()}")
    print(f"after:  {after.width()}x{after.height()}")
    print(f"signals: {messages}")
    editor.close()
    app.processEvents()


if __name__ == "__main__":
    main()
