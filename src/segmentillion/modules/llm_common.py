"""Shared helpers for the Docimo LLM panel."""

import logging
import re

from segmentillion.modules.appstate import settings
from segmentillion.modules.globals import translations
from segmentillion.themes import get_theme

logger = logging.getLogger(__name__)


def trl(key):
    """Translation reader - current language + English fallback."""
    lang = settings.value("appLanguage", "1033")
    return translations[lang].get(key) or translations["1033"][key]


def active_theme():
    return get_theme(settings.value("appTheme", "light"))


THINK_TAG_RE = re.compile(r"</?(?:think|thinking|reason)\b[^>]*>", re.IGNORECASE)


def stripThinkTags(text: str) -> str:
    """Sweeps LLM think-tag leftovers (LLM-10: single sweep source)."""
    return THINK_TAG_RE.sub("", text or "")


def parseThinkingTags(text):
    thinking_text, response_text, is_streaming = "", "", False

    opening_tag = re.search(r"<(?:think|thinking|reason)\b[^>]*>", text, re.IGNORECASE)
    if not opening_tag:
        opening_tag = re.search(r"<(?:think|thinking|reason)\b\s", text, re.IGNORECASE)
    if not opening_tag:
        opening_tag = re.search(r"<(?:think|thinking|reason)\b$", text, re.IGNORECASE)

    if opening_tag:
        text_after_opening = text[opening_tag.end() :]
        closing_tag = re.search(
            r"</(?:think|thinking|reason)\b[^>]*>", text_after_opening, re.IGNORECASE
        )
        if closing_tag:
            thinking_text = text_after_opening[: closing_tag.start()]
            response_text = text_after_opening[closing_tag.end() :]
        else:
            thinking_text = text_after_opening
            is_streaming = True
    else:
        closing_tag = re.search(
            r"</(?:think|thinking|reason)\b[^>]*>", text, re.IGNORECASE
        )
        if closing_tag:
            thinking_text = text[: closing_tag.start()]
            response_text = text[closing_tag.end() :]
        else:
            response_text = text

    return (
        THINK_TAG_RE.sub("", thinking_text).strip(),
        THINK_TAG_RE.sub("", response_text).strip(),
        is_streaming,
    )


