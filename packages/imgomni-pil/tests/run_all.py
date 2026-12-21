import base64
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QTextEdit

app = QApplication.instance() or QApplication([])

from imgomni import ImgOmni, __version__


def make_data_url(width=8, height=6, color="red"):
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(color))
    blue = QColor("blue").rgb()
    for y in range(height):
        for x in range(width // 2, width):
            image.setPixel(x, y, blue)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    encoded = base64.b64encode(bytes(data)).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def sample_center(image):
    color = QColor(image.pixel(image.width() // 2, image.height() // 2))
    return color.red(), color.green(), color.blue()


def main():
    results = []

    def check(name, ok, detail=""):
        results.append(bool(ok))
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")

    check("version", __version__ == "1.0.0", __version__)

    editor = QTextEdit()
    editor.setReadOnly(False)
    editor.setHtml(f'<img src="{make_data_url()}" />')
    cursor = editor.textCursor()
    cursor.setPosition(0)
    editor.setTextCursor(cursor)

    processor = ImgOmni(editor)
    availability = []
    processed = []
    warnings = []
    processor.image_availability_changed.connect(availability.append)
    processor.image_processed.connect(processed.append)
    processor.image_warning.connect(warnings.append)

    processor._check_image_availability()
    check("image detected at cursor", processor.has_image_at_cursor())
    check("availability signal", availability and availability[-1] is True)
    check("data url readable", bool(processor.get_data_url()))

    initial = processor.data_url_to_qimage(processor.get_data_url())
    check(
        "source dimensions",
        initial is not None and initial.width() == 8 and initial.height() == 6,
        f"{initial.width()}x{initial.height()}" if initial else "none",
    )

    before = processor.get_data_url()
    processor.rotate_90_degrees()
    after = processor.get_data_url()
    rotated = processor.data_url_to_qimage(after)
    check("rotate updates image", bool(after) and after != before)
    check(
        "rotate swaps dimensions",
        rotated is not None and rotated.width() == 6 and rotated.height() == 8,
        f"{rotated.width()}x{rotated.height()}" if rotated else "none",
    )
    check("processed signal", bool(processed))

    flipped_before = processor.get_data_url()
    processor.flip_image_vertical()
    check(
        "flip updates image",
        processor.get_data_url() != flipped_before,
    )

    processor.convert_to_grayscale()
    gray = processor.data_url_to_qimage(processor.get_data_url())
    red, green, blue = sample_center(gray)
    check(
        "grayscale equalizes channels",
        abs(red - green) <= 2 and abs(green - blue) <= 2,
        f"rgb=({red},{green},{blue})",
    )

    brightness_before = processor.get_data_url()
    processor.increase_brightness()
    check(
        "brightness updates image",
        processor.get_data_url() != brightness_before,
    )

    check(
        "invalid data url returns none",
        processor.data_url_to_qimage("data:image/png;base64,not-valid") is None,
    )

    editor.setReadOnly(True)
    processor._check_image_availability()
    check(
        "readonly disables availability",
        availability and availability[-1] is False,
    )
    editor.setReadOnly(False)
    processor._check_image_availability()
    check(
        "writable re-enables availability",
        availability and availability[-1] is True,
    )

    editor.clear()
    cursor = editor.textCursor()
    cursor.setPosition(0)
    editor.setTextCursor(cursor)
    processor._check_image_availability()
    check("no image reports unavailable", availability and availability[-1] is False)
    check("no warnings on valid operations", not warnings, warnings)

    passed = sum(results)
    print(f"RESULT: {passed}/{len(results)} CHECKS PASSED")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
