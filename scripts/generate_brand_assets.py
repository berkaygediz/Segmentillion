"""Generate the flat Segmentillion icon and store art set.

Run from the repository root with PySide6 and Pillow installed:

    python scripts/generate_brand_assets.py

The application screenshot banner is captured separately with
scripts/capture_banner.py.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
)

INK = "#0E211D"
CREAM = "#FFF0D6"
CORAL = "#FF7357"
MINT = "#45E0B5"

S_CURVES = [
    ((356, 170), (342, 118), (286, 100), (232, 114)),
    ((232, 114), (179, 128), (148, 164), (160, 202)),
    ((160, 202), (170, 238), (208, 252), (254, 262)),
    ((254, 262), (302, 272), (344, 290), (354, 328)),
    ((354, 328), (364, 368), (330, 402), (276, 408)),
    ((276, 408), (220, 414), (170, 390), (152, 344)),
]
STROKE_WIDTH = 78
SEGMENT_CUTS = ((0.335, 0.365), (0.635, 0.665))
ICON_SIZES = {
    "mdpi": (48, 108),
    "hdpi": (72, 162),
    "xhdpi": (96, 216),
    "xxhdpi": (144, 324),
    "xxxhdpi": (192, 432),
}


def _cubic(p0, p1, p2, p3, t):
    u = 1.0 - t
    x = u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
    y = u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
    return QPointF(x, y)


def _curve_points(steps=96):
    points = []
    for curve in S_CURVES:
        for index in range(steps):
            points.append(_cubic(*curve, index / steps))
    points.append(QPointF(*S_CURVES[-1][3]))
    return points


_POINTS = _curve_points()


def _subpath(t0, t1):
    last = len(_POINTS) - 1
    start = max(0, min(last, round(t0 * last)))
    end = max(start, min(last, round(t1 * last)))
    path = QPainterPath()
    path.moveTo(_POINTS[start])
    for point in _POINTS[start + 1 : end + 1]:
        path.lineTo(point)
    return path


def _draw_mark(painter, scale=1.0, offset=(0.0, 0.0), mono=None):
    painter.save()
    painter.translate(*offset)
    painter.scale(scale, scale)
    ranges = [
        (0.0, SEGMENT_CUTS[0][0]),
        (SEGMENT_CUTS[0][1], SEGMENT_CUTS[1][0]),
        (SEGMENT_CUTS[1][1], 1.0),
    ]
    colors = (CORAL, CREAM, MINT) if mono is None else (mono, mono, mono)
    for (t0, t1), color in zip(ranges, colors):
        pen = QPen(QColor(color), STROKE_WIDTH)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(_subpath(t0, t1))
    painter.restore()


def _squircle(rect: QRectF, radius: float):
    x, y, width, height = rect.x(), rect.y(), rect.width(), rect.height()
    k = 0.5522847498
    r = radius
    path = QPainterPath()
    path.moveTo(x + r, y)
    path.lineTo(x + width - r, y)
    path.cubicTo(x + width - r + r * k, y, x + width, y + r - r * k, x + width, y + r)
    path.lineTo(x + width, y + height - r)
    path.cubicTo(
        x + width,
        y + height - r + r * k,
        x + width - r + r * k,
        y + height,
        x + width - r,
        y + height,
    )
    path.lineTo(x + r, y + height)
    path.cubicTo(
        x + r - r * k, y + height, x, y + height - r + r * k, x, y + height - r
    )
    path.lineTo(x, y + r)
    path.cubicTo(x, y + r - r * k, x + r - r * k, y, x + r, y)
    path.closeSubpath()
    return path


def _to_pil(qimage: QImage) -> Image.Image:
    rgba = qimage.convertToFormat(QImage.Format.Format_RGBA8888)
    raw = bytes(rgba.constBits())
    return Image.frombuffer(
        "RGBA", (rgba.width(), rgba.height()), raw, "raw", "RGBA", 0, 1
    ).copy()


def _render_icon(
    size: int, style: str = "tile", mono: str | None = None, mark_scale=1.0
):
    supersample = 4 if size < 512 else 2
    canvas = size * supersample
    image = QImage(canvas, canvas, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.scale(canvas / 512.0, canvas / 512.0)
    if style == "tile":
        painter.fillPath(_squircle(QRectF(0, 0, 512, 512), 112), QColor(INK))
        _draw_mark(painter, mono=mono)
    elif style in ("fullbleed", "background"):
        painter.fillRect(QRectF(0, 0, 512, 512), QColor(INK))
        if style == "fullbleed":
            _draw_mark(painter, mono=mono)
    elif style == "mark":
        offset = 256.0 * (1.0 - mark_scale)
        _draw_mark(painter, scale=mark_scale, offset=(offset, offset), mono=mono)
    else:
        raise ValueError(f"unknown style: {style}")
    painter.end()
    rendered = image.scaled(
        size,
        size,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    return _to_pil(rendered)


def _font(kind: str, size: int):
    windows = os.environ.get("WINDIR", r"C:\Windows")
    if kind == "bold":
        candidates = [
            os.path.join(windows, "Fonts", "segoeuib.ttf"),
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ]
    else:
        candidates = [
            os.path.join(windows, "Fonts", "segoeui.ttf"),
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
        ]
    for path in candidates:
        if os.path.isfile(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def _fit_title(draw: ImageDraw.ImageDraw, size: int, max_width: int):
    while size > 10:
        font = _font("bold", size)
        if draw.textlength("Segmentillion", font=font) <= max_width:
            return font
        size -= 1
    return _font("bold", 10)


def _draw_wordmark(base: Image.Image, x: int, center_y: int, max_width: int, size: int):
    draw = ImageDraw.Draw(base)
    font = _fit_title(draw, size, max_width)
    first, second = "Segment", "illion"
    draw.text((x, center_y), first, font=font, fill=CREAM, anchor="lm")
    width = draw.textlength(first, font=font)
    draw.text((x + width, center_y), second, font=font, fill=MINT, anchor="lm")


def _flat_canvas(width: int, height: int):
    return Image.new("RGBA", (width, height), INK)


def _make_feature_graphic(out_dir: Path):
    base = _flat_canvas(1024, 500)
    tile = _render_icon(224, "tile")
    base.alpha_composite(tile, (70, 138))
    _draw_wordmark(base, 334, 250, 630, 96)
    target = (
        out_dir / "images" / "icons" / "play-store" / "play_store_feature_graphic.png"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(target, optimize=True)


def _make_tv_banner(out_dir: Path):
    base = _flat_canvas(320, 180)
    tile = _render_icon(92, "tile")
    base.alpha_composite(tile, (18, 44))
    _draw_wordmark(base, 128, 90, 176, 38)
    target = (
        out_dir
        / "images"
        / "icons"
        / "androidtv"
        / "res"
        / "drawable-xhdpi"
        / "tv_banner.png"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(target, optimize=True)


def _make_tvos_store_icon(out_dir: Path):
    base = _flat_canvas(1280, 768)
    tile = _render_icon(320, "tile")
    base.alpha_composite(tile, (148, 224))
    _draw_wordmark(base, 542, 384, 650, 132)
    target = out_dir / "images" / "icons" / "tvos" / "app_store_icon.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(target, optimize=True)


def _save_png(image: Image.Image, path: Path, opaque=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if opaque and image.mode == "RGBA":
        background = Image.new("RGB", image.size, INK)
        background.paste(image, mask=image.getchannel("A"))
        image = background
    image.save(path, optimize=True)


def _tv_layers(width: int, height: int):
    background = Image.new("RGBA", (width, height), INK)
    foreground = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    size = int(height * 0.74)
    mark = _render_icon(size, "mark", mark_scale=1.0)
    foreground.alpha_composite(mark, ((width - size) // 2, (height - size) // 2))
    return background, foreground


def generate(out_dir: Path):
    out_dir = out_dir.resolve()
    tile_512 = _render_icon(512, "tile")
    _save_png(tile_512, out_dir / "segmentillion_icon.png")
    _render_icon(256, "tile").save(
        out_dir / "segmentillion_icon.ico",
        format="ICO",
        sizes=[
            (16, 16),
            (24, 24),
            (32, 32),
            (48, 48),
            (64, 64),
            (128, 128),
            (256, 256),
        ],
    )

    web = out_dir / "images" / "icons" / "web"
    _save_png(_render_icon(192, "tile"), web / "icon-192.png")
    _save_png(tile_512, web / "icon-512.png")
    _save_png(
        _render_icon(192, "fullbleed"), web / "icon-192-maskable.png", opaque=True
    )
    _save_png(
        _render_icon(512, "fullbleed"), web / "icon-512-maskable.png", opaque=True
    )
    _save_png(_render_icon(180, "fullbleed"), web / "apple-touch-icon.png", opaque=True)
    _render_icon(48, "tile").save(
        web / "favicon.ico", format="ICO", sizes=[(16, 16), (32, 32), (48, 48)]
    )

    for density, (legacy_size, layer_size) in ICON_SIZES.items():
        folder = out_dir / "images" / "icons" / "android" / "res" / f"mipmap-{density}"
        _save_png(_render_icon(legacy_size, "tile"), folder / "segmentillion.png")
        _save_png(
            _render_icon(layer_size, "background"),
            folder / "segmentillion_background.png",
            opaque=True,
        )
        _save_png(
            _render_icon(layer_size, "mark", mark_scale=0.86),
            folder / "segmentillion_foreground.png",
        )
        _save_png(
            _render_icon(layer_size, "mark", mark_scale=0.86, mono="#FFFFFF"),
            folder / "segmentillion_monochrome.png",
        )
    _save_png(
        _render_icon(512, "fullbleed"),
        out_dir / "images" / "icons" / "android" / "play_store_512.png",
        opaque=True,
    )

    icons_root = out_dir / "images" / "icons"
    for platform_dir in (icons_root / "ios", icons_root / "watchos"):
        if not platform_dir.is_dir():
            continue
        for path in sorted(platform_dir.glob("*.png")):
            with Image.open(path) as existing:
                size = existing.size[0]
            _save_png(_render_icon(size, "fullbleed"), path, opaque=True)

    for scale, width, height in (("1x", 400, 240), ("2x", 800, 480)):
        background, foreground = _tv_layers(width, height)
        _save_png(
            background, icons_root / "tvos" / scale / "background.png", opaque=True
        )
        _save_png(foreground, icons_root / "tvos" / scale / "foreground.png")

    _make_tvos_store_icon(out_dir)
    macos = _render_icon(1024, "fullbleed")
    macos_dir = icons_root / "macos"
    macos_dir.mkdir(parents=True, exist_ok=True)
    macos.save(macos_dir / "AppIcon.icns", format="ICNS")

    _make_feature_graphic(out_dir)
    _make_tv_banner(out_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path(__file__).resolve().parent.parent
    )
    args = parser.parse_args()
    if QGuiApplication.instance() is None:
        QGuiApplication([])
    generate(args.output)
    print(f"Brand assets written under {args.output}")


if __name__ == "__main__":
    main()
