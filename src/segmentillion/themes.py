"""Semantic theme registry for Segmentillion.

Themes are data, not code branches: every surface asks the active palette for
a semantic token instead of hardcoding a colour.  New themes can be added by
appending one ThemePalette entry; no widget code needs to change.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemePalette:
    code: str
    label: str
    is_dark: bool

    # Main window / editor chrome
    window: str
    window_text: str
    base: str
    text: str
    highlight: str
    highlight_text: str
    button: str
    button_text: str
    toolbar_bg: str
    toolbar_label: str
    toolbar_button_bg: str
    toolbar_button_hover: str
    toolbar_button_checked: str
    toolbar_button_disabled_bg: str
    toolbar_button_disabled_text: str
    toolbar_button_disabled_border: str
    ai_button_bg: str
    ai_button_hover: str
    page: str
    desk: str
    scroll_track: str
    scroll_handle: str

    # Docimo panel semantic tokens
    panel_bg: str
    panel_border: str
    panel_text: str
    panel_text_muted: str
    panel_text_dim: str
    panel_bubble: str
    panel_input: str
    panel_input_border: str
    panel_input_focus: str
    panel_selector: str
    panel_selector_border: str
    panel_popup: str
    panel_hover: str
    panel_accent: str
    panel_accent_text: str
    panel_scroll_handle: str
    panel_scroll_hover: str
    panel_fade: str
    panel_thinking: str


THEMES = {
    "light": ThemePalette(
        code="light",
        label="Light",
        is_dark=False,
        window="#034187",
        window_text="#ffffff",
        base="#ffffff",
        text="#000000",
        highlight="#69759C",
        highlight_text="#ffffff",
        button="#000000",
        button_text="#ffffff",
        toolbar_bg="#F9F9F9",
        toolbar_label="#333333",
        toolbar_button_bg="#FFFFFF",
        toolbar_button_hover="#DCE6F7",
        toolbar_button_checked="#1A73E8",
        toolbar_button_disabled_bg="#E0E0E0",
        toolbar_button_disabled_text="#A0A0A0",
        toolbar_button_disabled_border="#C0C0C0",
        ai_button_bg="#6A1B9A",
        ai_button_hover="#8E24AA",
        page="#FFFFFF",
        desk="#FDF4DC",
        scroll_track="#FDF4DC",
        scroll_handle="#555555",
        panel_bg="rgba(250,250,252,246)",
        panel_border="rgba(0,0,0,28)",
        panel_text="#1c1c1e",
        panel_text_muted="#6e6e73",
        panel_text_dim="#9a9aa2",
        panel_bubble="rgba(0,0,0,14)",
        panel_input="rgba(0,0,0,6)",
        panel_input_border="rgba(0,0,0,22)",
        panel_input_focus="rgba(0,0,0,55)",
        panel_selector="rgba(0,0,0,6)",
        panel_selector_border="rgba(0,0,0,22)",
        panel_popup="#ffffff",
        panel_hover="rgba(0,0,0,22)",
        panel_accent="#1c1c1e",
        panel_accent_text="#ffffff",
        panel_scroll_handle="rgba(0,0,0,60)",
        panel_scroll_hover="rgba(0,0,0,95)",
        panel_fade="#fafafc",
        panel_thinking="rgba(0,0,0,8)",
    ),
    "dark": ThemePalette(
        code="dark",
        label="Dark",
        is_dark=True,
        window="#232734",
        window_text="#ffffff",
        base="#50557A",
        text="#ffffff",
        highlight="#69759C",
        highlight_text="#ffffff",
        button="#000000",
        button_text="#ffffff",
        toolbar_bg="#2C2F38",
        toolbar_label="#999999",
        toolbar_button_bg="#3B3F4B",
        toolbar_button_hover="#505766",
        toolbar_button_checked="#3399FF",
        toolbar_button_disabled_bg="#555A6B",
        toolbar_button_disabled_text="#AAAAAA",
        toolbar_button_disabled_border="#666D80",
        ai_button_bg="#5C2D91",
        ai_button_hover="#7B42C7",
        page="#FFFFFF",
        desk="#1E1E1E",
        scroll_track="#1E1E1E",
        scroll_handle="#888888",
        panel_bg="rgba(39,41,49,246)",
        panel_border="rgba(255,255,255,30)",
        panel_text="#ececef",
        panel_text_muted="#9b9ba2",
        panel_text_dim="#85858d",
        panel_bubble="rgba(72,74,84,235)",
        panel_input="rgba(255,255,255,10)",
        panel_input_border="rgba(255,255,255,18)",
        panel_input_focus="rgba(255,255,255,45)",
        panel_selector="rgba(255,255,255,10)",
        panel_selector_border="rgba(255,255,255,18)",
        panel_popup="#242427",
        panel_hover="rgba(255,255,255,18)",
        panel_accent="#f2f2f4",
        panel_accent_text="#17171a",
        panel_scroll_handle="rgba(255,255,255,55)",
        panel_scroll_hover="rgba(255,255,255,95)",
        panel_fade="#272931",
        panel_thinking="rgba(255,255,255,8)",
    ),
    "frutiger_aero": ThemePalette(
        code="frutiger_aero",
        label="Frutiger Aero",
        is_dark=False,
        window="#DDF3FB",
        window_text="#123247",
        base="#ffffff",
        text="#123247",
        highlight="#4AA3C7",
        highlight_text="#ffffff",
        button="#E8F7FF",
        button_text="#123247",
        toolbar_bg="#E8F7FF",
        toolbar_label="#2C6B80",
        toolbar_button_bg="#FFFFFF",
        toolbar_button_hover="#C9EEF9",
        toolbar_button_checked="#4AA3C7",
        toolbar_button_disabled_bg="#E0F2F7",
        toolbar_button_disabled_text="#9DB8C0",
        toolbar_button_disabled_border="#B8D8E0",
        ai_button_bg="#2E8FB5",
        ai_button_hover="#3FA7CC",
        page="#FFFFFF",
        desk="#CFEFF7",
        scroll_track="#E8F7FF",
        scroll_handle="#7FB7C9",
        panel_bg="rgba(235,250,255,245)",
        panel_border="rgba(30,120,150,70)",
        panel_text="#0d3b4f",
        panel_text_muted="#4f7a88",
        panel_text_dim="#73929b",
        panel_bubble="rgba(255,255,255,170)",
        panel_input="rgba(255,255,255,190)",
        panel_input_border="rgba(30,120,150,70)",
        panel_input_focus="rgba(30,120,150,150)",
        panel_selector="rgba(255,255,255,170)",
        panel_selector_border="rgba(30,120,150,70)",
        panel_popup="#eafaff",
        panel_hover="rgba(30,120,150,30)",
        panel_accent="#1B9CC4",
        panel_accent_text="#ffffff",
        panel_scroll_handle="rgba(30,120,150,80)",
        panel_scroll_hover="rgba(30,120,150,130)",
        panel_fade="#ebfaff",
        panel_thinking="rgba(30,120,150,12)",
    ),
    "win98": ThemePalette(
        code="win98",
        label="Windows 98",
        is_dark=False,
        window="#C0C0C0",
        window_text="#000000",
        base="#ffffff",
        text="#000000",
        highlight="#000080",
        highlight_text="#ffffff",
        button="#C0C0C0",
        button_text="#000000",
        toolbar_bg="#C0C0C0",
        toolbar_label="#000000",
        toolbar_button_bg="#C0C0C0",
        toolbar_button_hover="#D4D0C8",
        toolbar_button_checked="#000080",
        toolbar_button_disabled_bg="#C0C0C0",
        toolbar_button_disabled_text="#808080",
        toolbar_button_disabled_border="#808080",
        ai_button_bg="#000080",
        ai_button_hover="#0000A0",
        page="#FFFFFF",
        desk="#008080",
        scroll_track="#C0C0C0",
        scroll_handle="#808080",
        panel_bg="#C0C0C0",
        panel_border="#808080",
        panel_text="#000000",
        panel_text_muted="#404040",
        panel_text_dim="#606060",
        panel_bubble="#FFFFFF",
        panel_input="#FFFFFF",
        panel_input_border="#808080",
        panel_input_focus="#000080",
        panel_selector="#FFFFFF",
        panel_selector_border="#808080",
        panel_popup="#C0C0C0",
        panel_hover="#D4D0C8",
        panel_accent="#000080",
        panel_accent_text="#ffffff",
        panel_scroll_handle="#808080",
        panel_scroll_hover="#606060",
        panel_fade="#C0C0C0",
        panel_thinking="#D4D0C8",
    ),
    "luna": ThemePalette(
        code="luna",
        label="Windows XP Luna",
        is_dark=False,
        window="#245EDB",
        window_text="#ffffff",
        base="#ffffff",
        text="#000000",
        highlight="#316AC5",
        highlight_text="#ffffff",
        button="#ECE9D8",
        button_text="#000000",
        toolbar_bg="#ECE9D8",
        toolbar_label="#333333",
        toolbar_button_bg="#ECE9D8",
        toolbar_button_hover="#FFF0C8",
        toolbar_button_checked="#316AC5",
        toolbar_button_disabled_bg="#D4D0C8",
        toolbar_button_disabled_text="#808080",
        toolbar_button_disabled_border="#ACA899",
        ai_button_bg="#7A3DB8",
        ai_button_hover="#9B59D0",
        page="#FFFFFF",
        desk="#3A6EA5",
        scroll_track="#ECE9D8",
        scroll_handle="#7F9DB9",
        panel_bg="#ECE9D8",
        panel_border="#ACA899",
        panel_text="#1A1A1A",
        panel_text_muted="#5A5A4A",
        panel_text_dim="#7A7A6A",
        panel_bubble="#FFFFFF",
        panel_input="#FFFFFF",
        panel_input_border="#7F9DB9",
        panel_input_focus="#316AC5",
        panel_selector="#FFFFFF",
        panel_selector_border="#7F9DB9",
        panel_popup="#FFFFFF",
        panel_hover="#FFF0C8",
        panel_accent="#316AC5",
        panel_accent_text="#ffffff",
        panel_scroll_handle="#7F9DB9",
        panel_scroll_hover="#316AC5",
        panel_fade="#ECE9D8",
        panel_thinking="#E4E0D0",
    ),
    "aqua": ThemePalette(
        code="aqua",
        label="Aqua",
        is_dark=False,
        window="#D6D6D6",
        window_text="#1d1d1f",
        base="#ffffff",
        text="#000000",
        highlight="#007AFF",
        highlight_text="#ffffff",
        button="#F5F5F5",
        button_text="#1d1d1f",
        toolbar_bg="#ECECEC",
        toolbar_label="#6e6e73",
        toolbar_button_bg="#F5F5F5",
        toolbar_button_hover="#E3F0FF",
        toolbar_button_checked="#007AFF",
        toolbar_button_disabled_bg="#EDEDED",
        toolbar_button_disabled_text="#A0A0A0",
        toolbar_button_disabled_border="#D0D0D0",
        ai_button_bg="#5E5CE6",
        ai_button_hover="#7D7AFF",
        page="#FFFFFF",
        desk="#A8C8E8",
        scroll_track="#E8E8E8",
        scroll_handle="#9A9A9E",
        panel_bg="rgba(245,245,247,246)",
        panel_border="rgba(0,0,0,26)",
        panel_text="#1d1d1f",
        panel_text_muted="#6e6e73",
        panel_text_dim="#9a9aa2",
        panel_bubble="rgba(0,0,0,10)",
        panel_input="rgba(255,255,255,200)",
        panel_input_border="rgba(0,0,0,25)",
        panel_input_focus="rgba(0,122,255,160)",
        panel_selector="rgba(255,255,255,180)",
        panel_selector_border="rgba(0,0,0,25)",
        panel_popup="#ffffff",
        panel_hover="rgba(0,0,0,18)",
        panel_accent="#007AFF",
        panel_accent_text="#ffffff",
        panel_scroll_handle="rgba(0,0,0,55)",
        panel_scroll_hover="rgba(0,0,0,90)",
        panel_fade="#f5f5f7",
        panel_thinking="rgba(0,0,0,7)",
    ),
}


def theme_codes():
    return list(THEMES.keys())


def normalize_theme_code(code):
    """Accept legacy light/dark values and unknown names safely."""
    code = (code or "light").strip().lower()
    if code in THEMES:
        return code
    if code in ("light_theme", "lightmode", "light-mode"):
        return "light"
    if code in ("dark_theme", "darkmode", "dark-mode"):
        return "dark"
    return "light"


def get_theme(code):
    return THEMES[normalize_theme_code(code)]
