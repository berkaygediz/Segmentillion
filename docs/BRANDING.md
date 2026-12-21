# Segmentillion branding

Segmentillion uses a segmented S mark: three flat ribbon segments on a solid
pine field. The mark represents documents split into segments and stays
legible from 16 px favicons to 1024 px application icons.

## Palette

| Color | Hex | Use |
| --- | --- | --- |
| Pine | `#0E211D` | Solid backgrounds and icon tiles |
| Cream | `#FFF0D6` | Wordmark "Segment", middle ribbon |
| Coral | `#FF7357` | Top ribbon |
| Mint | `#45E0B5` | Wordmark "illion", bottom ribbon |

The icon, wordmark, and flat artwork use solid colors. The project banner is
an application capture that shows the real interface.

## Typography

The wordmark uses Segoe UI Bold with cross-platform sans-serif fallbacks.
Store and TV artwork shows only the icon and the Segmentillion wordmark.
The project banner is a full-screen capture of the application with a plain
two-page document at 50% zoom in portrait orientation.

## Assets

| Path | Description |
| --- | --- |
| `segmentillion_icon.png` | 512 px application icon |
| `segmentillion_icon.ico` | Windows icon (16 to 256 px) |
| `images/banner/segmentillion_banner.png` | 1920 x 1080 project banner captured from the running application |
| `images/icons/web/` | Web icons, maskable icons, Apple touch icon, favicon |
| `images/icons/android/` | Play Store 512 px icon and adaptive mipmaps |
| `images/icons/androidtv/` | Android TV banner |
| `images/icons/play-store/` | 1024 x 500 feature graphic |
| `images/icons/ios/` | iOS app icon set |
| `images/icons/watchos/` | watchOS app icon set |
| `images/icons/tvos/` | Layered 1x and 2x icons plus App Store icon |
| `images/icons/macos/AppIcon.icns` | macOS application icon |

## Regenerating assets

Run from the repository root:

```bash
python scripts/generate_brand_assets.py
```

The generator requires PySide6 and Pillow, uses no network access, and writes
the flat icon, feature graphic, TV banner, and store assets from the same
source geometry. It does not overwrite the application screenshot banner. An
optional output directory is available for previews:

```bash
python scripts/generate_brand_assets.py --output /tmp/brand-preview
```

Capture the screenshot banner on a real desktop session, without an offscreen
Qt platform:

```bash
python scripts/capture_banner.py
```

The capture opens Segmentillion full-screen in the Dark theme with a plain
two-page portrait document at 50% zoom and saves
`images/banner/segmentillion_banner.png`.

## License

All brand assets are part of the Segmentillion project and are distributed
under the Apache License 2.0 with the source code. See
[`../LICENSE`](../LICENSE).
