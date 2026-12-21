import base64
import io
import logging
import os

logger = logging.getLogger(__name__)

from PIL import Image as PILImage
from PIL import ImageEnhance, ImageFilter, ImageOps
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Qt, Signal
from PySide6.QtGui import QImage, QTextCursor, QTextImageFormat, QTransform
from PySide6.QtWidgets import QApplication, QFileDialog

maximum_pixel_dimension = 2500


class ImgOmni(QObject):
    image_processed = Signal(str)
    image_warning = Signal(str)
    image_availability_changed = Signal(bool)

    def __init__(self, text_editor, save_format="ORIGINAL", parent=None):
        super().__init__(parent)
        self.editor = text_editor
        self.save_format = save_format.upper()
        self.editor.cursorPositionChanged.connect(self._check_image_availability)

    def _check_image_availability(self):
        is_available = self.has_image_at_cursor()
        is_writable = not self.editor.isReadOnly()
        self.image_availability_changed.emit(is_available and is_writable)

    def has_image_at_cursor(self) -> bool:
        return self.find_image_cursor() is not None

    def find_image_cursor(self) -> QTextCursor | None:
        cursor = self.editor.textCursor()
        document = cursor.document()

        if cursor.hasSelection():
            start_position = cursor.selectionStart()
            end_position = cursor.selectionEnd()
            for position in range(start_position, end_position):
                if document.characterAt(position) == "\ufffc":
                    image_cursor = QTextCursor(document)
                    image_cursor.setPosition(position)
                    image_cursor.setPosition(position + 1, QTextCursor.KeepAnchor)
                    if image_cursor.charFormat().isImageFormat():
                        return image_cursor
            return None

        for offset in (0, -1):
            current_position = cursor.position() + offset
            if (
                current_position >= 0
                and document.characterAt(current_position) == "\ufffc"
            ):
                image_cursor = QTextCursor(document)
                image_cursor.setPosition(current_position)
                image_cursor.setPosition(current_position + 1, QTextCursor.KeepAnchor)
                if image_cursor.charFormat().isImageFormat():
                    return image_cursor

        return None

    def get_data_url(self) -> str | None:
        image_cursor = self.find_image_cursor()
        if not image_cursor:
            return None
        character_format = image_cursor.charFormat()
        if character_format.isImageFormat():
            image_name = QTextImageFormat(character_format).name()
            if image_name and image_name.startswith("data:image"):
                return image_name
        return None

    def get_display_width(self) -> int:
        image_cursor = self.find_image_cursor()
        if image_cursor and image_cursor.charFormat().isImageFormat():
            width = int(QTextImageFormat(image_cursor.charFormat()).width())
            if 0 < width <= 5000:
                return width
        return 0

    def calculate_target_width(self, requested_width=None) -> int:
        target_width = (
            requested_width if requested_width else (self.get_display_width() or 800)
        )
        document_width = self.editor.viewport().width() - 20
        if document_width < 50:
            document_width = 800
        return min(target_width, document_width)

    def _get_format_from_data_url(self, data_url: str) -> str:
        try:
            mime_part = data_url.split(";")[0]
            return mime_part.split("/")[1].upper()
        except ValueError:
            return "JPEG"

    def _resolve_target_format(self, source_data_url: str) -> str:
        if self.save_format in ("JPEG", "PNG"):
            return self.save_format
        return self._get_format_from_data_url(source_data_url)

    def data_url_to_qimage(self, data_url: str) -> QImage | None:
        try:
            parts = data_url.split(",", 1)
            if len(parts) == 2:
                raw_data = base64.b64decode(parts[1])
                qt_image = QImage()
                if qt_image.loadFromData(raw_data):
                    return qt_image
        except Exception:
            logger.debug("Qt image decode skipped", exc_info=True)
        return None

    def qimage_to_pil(self, qt_image: QImage) -> PILImage.Image:
        qt_image = qt_image.convertToFormat(QImage.Format_RGBA8888)
        raw_bytes = bytes(qt_image.constBits())
        return PILImage.frombytes(
            "RGBA",
            (qt_image.width(), qt_image.height()),
            raw_bytes,
            "raw",
            "RGBA",
            0,
            1,
        )

    def pil_to_base64(self, pil_image: PILImage.Image, target_format="JPEG") -> str:
        if (
            pil_image.width > maximum_pixel_dimension
            or pil_image.height > maximum_pixel_dimension
        ):
            pil_image.thumbnail(
                (maximum_pixel_dimension, maximum_pixel_dimension), PILImage.LANCZOS
            )
            self.image_warning.emit(
                f"Resolution capped to {maximum_pixel_dimension}px."
            )

        byte_buffer = io.BytesIO()

        if target_format == "PNG":
            if pil_image.mode not in ("RGBA", "RGB", "P"):
                pil_image = pil_image.convert("RGBA")
            pil_image.save(byte_buffer, format="PNG", optimize=True)
            base64_string = base64.b64encode(byte_buffer.getvalue()).decode("utf-8")
            return f"data:image/png;base64,{base64_string}"

        if pil_image.mode == "RGBA":
            background = PILImage.new("RGB", pil_image.size, (255, 255, 255))
            background.paste(pil_image, mask=pil_image.split()[3])
            pil_image = background
        elif pil_image.mode != "RGB":
            pil_image = pil_image.convert("RGB")

        pil_image.save(byte_buffer, format="JPEG", quality=85, optimize=True)
        base64_string = base64.b64encode(byte_buffer.getvalue()).decode("utf-8")

        return f"data:image/jpeg;base64,{base64_string}"

    def qimage_to_base64(self, qt_image: QImage, target_format="JPEG") -> str:
        if (
            qt_image.width() > maximum_pixel_dimension
            or qt_image.height() > maximum_pixel_dimension
        ):
            qt_image = qt_image.scaled(
                maximum_pixel_dimension,
                maximum_pixel_dimension,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            self.image_warning.emit(
                f"Resolution capped to {maximum_pixel_dimension}px."
            )

        byte_array = QByteArray()
        byte_buffer = QBuffer(byte_array)
        byte_buffer.open(QIODevice.WriteOnly)

        if target_format == "PNG":
            qt_image.save(byte_buffer, "PNG")
            byte_buffer.close()
            base64_string = base64.b64encode(bytes(byte_array)).decode("utf-8")
            return f"data:image/png;base64,{base64_string}"

        if qt_image.hasAlphaChannel():
            qt_image = qt_image.convertToFormat(QImage.Format_RGB32)

        qt_image.save(byte_buffer, "JPEG", 85)
        byte_buffer.close()

        base64_string = base64.b64encode(bytes(byte_array)).decode("utf-8")
        return f"data:image/jpeg;base64,{base64_string}"

    def update_display_format(self, requested_width=None) -> bool:
        image_cursor = self.find_image_cursor()
        if not image_cursor:
            return False

        target_width = self.calculate_target_width(requested_width)
        image_cursor.beginEditBlock()

        current_format = image_cursor.charFormat()
        new_format = QTextImageFormat(current_format)
        new_format.setWidth(target_width)
        image_cursor.setCharFormat(new_format)

        image_cursor.endEditBlock()
        return True

    def replace_image_data(self, new_data_url: str, requested_width=None) -> bool:
        image_cursor = self.find_image_cursor()
        if not image_cursor:
            return False

        target_width = self.calculate_target_width(requested_width)
        html_tag = f'<img src="{new_data_url}" width="{target_width}" style="max-width: 100%; height: auto;"/>'

        image_cursor.beginEditBlock()
        image_cursor.removeSelectedText()
        image_cursor.insertHtml(html_tag)
        image_cursor.endEditBlock()
        return True

    def apply_operation(
        self, operation_function, requested_width=None, use_pillow=False
    ):
        source_data_url = self.get_data_url()
        if not source_data_url:
            self.image_warning.emit("No image selected")
            return False

        source_qt_image = self.data_url_to_qimage(source_data_url)
        if not source_qt_image:
            self.image_warning.emit("Failed to read image")
            return False

        target_format = self._resolve_target_format(source_data_url)

        if use_pillow:
            source_pil_image = self.qimage_to_pil(source_qt_image)
            result_pil_image = operation_function(source_pil_image)
            new_data_url = self.pil_to_base64(result_pil_image, target_format)
            natural_width = result_pil_image.width
        else:
            result_qt_image = operation_function(source_qt_image)
            new_data_url = self.qimage_to_base64(result_qt_image, target_format)
            natural_width = result_qt_image.width()

        self.replace_image_data(new_data_url, requested_width=requested_width)

        final_width = requested_width if requested_width else natural_width
        self.update_display_format(requested_width=final_width)

        return True

    def upscale_image(self):
        current_width = self.get_display_width()
        target_width = current_width * 2 if current_width > 0 else None

        def _perform_upscale(pil_image):
            return pil_image.resize(
                (pil_image.width * 2, pil_image.height * 2), PILImage.BICUBIC
            )

        if self.apply_operation(
            _perform_upscale, requested_width=target_width, use_pillow=True
        ):
            self.image_processed.emit("Upscaled 2x")

    def reset_image_width(self):
        source_data_url = self.get_data_url()
        if not source_data_url:
            return
        source_qt_image = self.data_url_to_qimage(source_data_url)
        if not source_qt_image:
            return
        natural_width = source_qt_image.width()
        self.update_display_format(requested_width=natural_width)
        self.image_processed.emit("Reset to auto size")

    def copy_image(self):
        source_data_url = self.get_data_url()
        if not source_data_url:
            return
        source_qt_image = self.data_url_to_qimage(source_data_url)
        if source_qt_image:
            QApplication.clipboard().setImage(source_qt_image)
            self.image_processed.emit("Image copied")

    def save_image(self):
        source_data_url = self.get_data_url()
        if not source_data_url:
            self.image_warning.emit("No image selected")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            None, "Save Image", "", "JPEG (*.jpg *.jpeg);;PNG (*.png);;BMP (*.bmp)"
        )

        if not file_path:
            return

        try:
            header, base64_data = source_data_url.split(",", 1)
            mime_part = header.split(":")[1].split(";")[0]
            source_format = mime_part.split("/")[1]

            target_extension = os.path.splitext(file_path)[1][1:].lower()
            if target_extension == "jpg":
                target_extension = "jpeg"

            if source_format == target_extension:
                raw_bytes = base64.b64decode(base64_data)
                with open(file_path, "wb") as file:
                    file.write(raw_bytes)
                self.image_processed.emit("Image saved directly (fast)")
                return

        except Exception:
            logger.debug("image processing step skipped", exc_info=True)

        source_qt_image = self.data_url_to_qimage(source_data_url)
        if not source_qt_image:
            self.image_warning.emit("Failed to read image")
            return

        if source_qt_image.save(file_path):
            self.image_processed.emit("Image saved successfully")
        else:
            self.image_warning.emit("Failed to save image")

    def rotate_90_degrees(self):
        def _perform_rotation(qt_image: QImage) -> QImage:
            return qt_image.transformed(QTransform().rotate(90))

        if self.apply_operation(_perform_rotation):
            self.image_processed.emit("Rotated 90")

    def flip_image_horizontal(self):
        def _perform_horizontal_flip(qt_image: QImage) -> QImage:
            return qt_image.mirrored(True, False)

        if self.apply_operation(_perform_horizontal_flip):
            self.image_processed.emit("Flipped horizontal")

    def flip_image_vertical(self):
        def _perform_vertical_flip(qt_image: QImage) -> QImage:
            return qt_image.mirrored(False, True)

        if self.apply_operation(_perform_vertical_flip):
            self.image_processed.emit("Flipped vertical")

    def convert_to_grayscale(self):
        def _perform_grayscale(pil_image):
            pil_image = pil_image.convert("RGBA")
            _, _, _, alpha_channel = pil_image.split()
            grayscale_channel = pil_image.convert("L")
            return PILImage.merge(
                "RGBA",
                (
                    grayscale_channel,
                    grayscale_channel,
                    grayscale_channel,
                    alpha_channel,
                ),
            )

        if self.apply_operation(_perform_grayscale, use_pillow=True):
            self.image_processed.emit("Grayscale applied")

    def auto_color_correction(self):
        def _perform_color_correction(pil_image):
            pil_image = pil_image.convert("RGBA")
            red_channel, green_channel, blue_channel, alpha_channel = pil_image.split()
            corrected_image = ImageOps.autocontrast(
                PILImage.merge("RGB", (red_channel, green_channel, blue_channel))
            )
            corrected_red, corrected_green, corrected_blue = corrected_image.split()
            return PILImage.merge(
                "RGBA", (corrected_red, corrected_green, corrected_blue, alpha_channel)
            )

        if self.apply_operation(_perform_color_correction, use_pillow=True):
            self.image_processed.emit("Auto color corrected")

    def increase_brightness(self):
        def _perform_brightness_increase(pil_image):
            return ImageEnhance.Brightness(pil_image).enhance(1.2)

        if self.apply_operation(_perform_brightness_increase, use_pillow=True):
            self.image_processed.emit("Brightness +20%")

    def decrease_brightness(self):
        def _perform_brightness_decrease(pil_image):
            return ImageEnhance.Brightness(pil_image).enhance(0.8)

        if self.apply_operation(_perform_brightness_decrease, use_pillow=True):
            self.image_processed.emit("Brightness -20%")

    def increase_contrast(self):
        def _perform_contrast_increase(pil_image):
            return ImageEnhance.Contrast(pil_image).enhance(1.5)

        if self.apply_operation(_perform_contrast_increase, use_pillow=True):
            self.image_processed.emit("Contrast +50%")

    def decrease_contrast(self):
        def _perform_contrast_decrease(pil_image):
            return ImageEnhance.Contrast(pil_image).enhance(0.5)

        if self.apply_operation(_perform_contrast_decrease, use_pillow=True):
            self.image_processed.emit("Contrast -50%")

    def increase_color_saturation(self):
        def _perform_color_increase(pil_image):
            return ImageEnhance.Color(pil_image).enhance(1.3)

        if self.apply_operation(_perform_color_increase, use_pillow=True):
            self.image_processed.emit("Color +30%")

    def decrease_color_saturation(self):
        def _perform_color_decrease(pil_image):
            return ImageEnhance.Color(pil_image).enhance(0.7)

        if self.apply_operation(_perform_color_decrease, use_pillow=True):
            self.image_processed.emit("Color -30%")

    def apply_blur_filter(self):
        def _perform_blur(pil_image):
            return pil_image.filter(ImageFilter.GaussianBlur(2))

        if self.apply_operation(_perform_blur, use_pillow=True):
            self.image_processed.emit("Blur applied")

    def apply_sharpen_filter(self):
        def _perform_sharpen(pil_image):
            return pil_image.filter(ImageFilter.SHARPEN)

        if self.apply_operation(_perform_sharpen, use_pillow=True):
            self.image_processed.emit("Sharpened")
