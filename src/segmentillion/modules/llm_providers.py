"""Provider registry, API-key storage and OpenAI-compatible workers."""

import base64
import json
import logging

import keyring
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from segmentillion.modules.appstate import settings
from segmentillion.modules.llm_common import parseThinkingTags, stripThinkTags, trl

logger = logging.getLogger(__name__)

KEYRING_SERVICE = "Segmentillion"
KEYRING_USER = "openrouter"

class OpenRouterThread(QThread):
    token_received = Signal(str)
    generation_finished = Signal()
    error_occurred = Signal(str)
    usage_received = Signal(int)

    def __init__(self, prompt, model_id, api_key, history, base_url=None):
        super().__init__()
        self.prompt = prompt
        self.model_id = model_id
        self.api_key = api_key
        self.history = history
        self.base_url = base_url or "https://openrouter.ai/api/v1"
        self.abort_flag = False

    def run(self):
        try:
            import requests

            messages = []
            for role, content in self.history[-10:]:
                _, clean_content, _ = parseThinkingTags(content)
                clean_content = stripThinkTags(clean_content or content).strip()
                if clean_content:
                    messages.append(
                        {
                            "role": "user" if role == "user" else "assistant",
                            "content": clean_content,
                        }
                    )

            messages.append({"role": "user", "content": self.prompt})

            payload = {
                "model": self.model_id,
                "messages": messages,
                "stream": True,
                "stream_options": {"include_usage": True},
            }
            response = requests.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                stream=True,
                timeout=(5, 30),
            )
            if response.status_code in (400, 422):
                # Older OpenAI-compatible servers reject stream_options;
                # retry without usage reporting instead of failing the chat.
                response.close()
                payload.pop("stream_options", None)
                response = requests.post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    stream=True,
                    timeout=(5, 30),
                )
            response.raise_for_status()

            try:
                for line in response.iter_lines():
                    if self.abort_flag:
                        break
                    if line:
                        decoded_line = line.decode("utf-8").strip()
                        if decoded_line.startswith("data: "):
                            json_data = decoded_line[6:]
                            if json_data == "[DONE]":
                                break
                            try:
                                parsed_json = json.loads(json_data)
                                token_text = (
                                    parsed_json.get("choices", [{}])[0]
                                    .get("delta", {})
                                    .get("content", "")
                                )
                                if token_text:
                                    self.token_received.emit(token_text)
                                usage = parsed_json.get("usage") or {}
                                completion_tokens = usage.get("completion_tokens")
                                if completion_tokens:
                                    self.usage_received.emit(int(completion_tokens))
                            except Exception:
                                logger.debug("token parsing skipped", exc_info=True)
            finally:
                response.close()
            self.generation_finished.emit()
        except Exception as e:  # noqa: BLE001
            if not self.abort_flag:
                self.error_occurred.emit(str(e))

    def abort(self):
        self.abort_flag = True


class OpenRouterModelFetcher(QThread):
    models_fetched = Signal(list)
    fetch_error = Signal(str)

    def __init__(self, api_key, base_url=None):
        super().__init__()
        self.api_key = api_key
        self.base_url = base_url or "https://openrouter.ai/api/v1"

    def run(self):
        try:
            import requests

            response = requests.get(
                f"{self.base_url}/models",
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=(5, 30),
            )
            response.raise_for_status()
            self.models_fetched.emit(response.json().get("data", []))
        except Exception as e:  # noqa: BLE001
            self.fetch_error.emit(str(e))


def storeApiKey(api_key):
    """Writes the API key to Windows Credential Manager. Success -> True."""
    try:
        if api_key:
            keyring.set_password(KEYRING_SERVICE, KEYRING_USER, api_key)
        else:
            try:
                keyring.delete_password(KEYRING_SERVICE, KEYRING_USER)
            except Exception:  # noqa: BLE001, S110
                pass
        return True
    except Exception:  # noqa: BLE001
        return False


def readApiKey():
    """Reads the key + migrates legacy registry/base64 record once."""
    legacy = settings.value("or_key", "")
    if legacy:
        try:
            decoded = base64.b64decode(legacy.encode()).decode()
            if decoded:
                keyring.set_password(KEYRING_SERVICE, KEYRING_USER, decoded)
        except Exception:  # noqa: BLE001, S110
            pass
        settings.remove("or_key")
        settings.sync()
    try:
        return keyring.get_password(KEYRING_SERVICE, KEYRING_USER) or ""
    except Exception:  # noqa: BLE001
        return ""


PROVIDER_REGISTRY = {
    "openrouter": {
        "label": "OpenRouter",
        "base": "https://openrouter.ai/api/v1",
        "keyring": KEYRING_USER,
        "docs": "https://openrouter.ai/keys",
    },
    "gemini": {
        "label": "Google Gemini",
        "base": "https://generativelanguage.googleapis.com/v1beta/openai",
        "keyring": "provider:gemini",
        "docs": "https://aistudio.google.com/apikey",
    },
    "groq": {
        "label": "Groq",
        "base": "https://api.groq.com/openai/v1",
        "keyring": "provider:groq",
        "docs": "https://console.groq.com/keys",
    },
    "mistral": {
        "label": "Mistral",
        "base": "https://api.mistral.ai/v1",
        "keyring": "provider:mistral",
        "docs": "https://console.mistral.ai/api-keys",
    },
    "sambanova": {
        "label": "SambaNova",
        "base": "https://api.sambanova.ai/v1",
        "keyring": "provider:sambanova",
        "docs": "https://cloud.sambanova.ai/apis",
    },
    "nvidia": {
        "label": "NVIDIA NIM",
        "base": "https://integrate.api.nvidia.com/v1",
        "keyring": "provider:nvidia",
        "docs": "https://build.nvidia.com",
    },
    "custom": {
        "label": "Custom (OpenAI-compatible)",
        "base": "",
        "keyring": "provider:custom",
        "docs": "",
    },
}


def readProviderKey(provider_id):
    provider = PROVIDER_REGISTRY.get(provider_id)
    if provider is None:
        return ""
    if provider_id == "openrouter":
        return readApiKey()
    try:
        return keyring.get_password(KEYRING_SERVICE, provider["keyring"]) or ""
    except Exception:  # noqa: BLE001
        return ""


def storeProviderKey(provider_id, api_key):
    provider = PROVIDER_REGISTRY.get(provider_id)
    if provider is None:
        return False
    try:
        if api_key:
            keyring.set_password(KEYRING_SERVICE, provider["keyring"], api_key)
        else:
            keyring.delete_password(KEYRING_SERVICE, provider["keyring"])
        return True
    except Exception:  # noqa: BLE001
        return False


class OpenRouterSettings(QDialog):
    def __init__(self, parent=None, provider_id="openrouter"):
        super().__init__(parent)
        self.provider_id = provider_id
        provider = PROVIDER_REGISTRY.get(provider_id, PROVIDER_REGISTRY["openrouter"])
        self.setWindowTitle(f"{provider['label']} API")
        self.setFixedSize(350, 120)
        layout = QVBoxLayout(self)
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.Password)
        saved_key = readProviderKey(self.provider_id)
        if saved_key:
            self.api_key_input.setText(saved_key)
        layout.addWidget(QLabel(trl("api_key_label")))
        layout.addWidget(self.api_key_input)
        save_button = QPushButton(trl("save"))
        save_button.clicked.connect(self.saveApiKey)
        layout.addWidget(save_button)

    def saveApiKey(self):
        if not storeProviderKey(self.provider_id, self.api_key_input.text().strip()):
            QMessageBox.warning(self, trl("error"), trl("keyring_error"))
            return
        self.accept()


class CustomProviderDialog(QDialog):
    """Custom OpenAI-compatible provider slot (base URL + model + key)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Custom Provider")
        self.setFixedSize(380, 230)
        layout = QVBoxLayout(self)
        self.base_url_input = QLineEdit()
        self.base_url_input.setPlaceholderText("https://api.example.com/v1")
        self.base_url_input.setText(settings.value("custom_provider_base_url", ""))
        self.model_input = QLineEdit()
        self.model_input.setPlaceholderText("model-id")
        self.model_input.setText(settings.value("custom_provider_model", ""))
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.Password)
        saved_key = readProviderKey("custom")
        if saved_key:
            self.api_key_input.setText(saved_key)
        layout.addWidget(QLabel("Base URL (OpenAI-compatible)"))
        layout.addWidget(self.base_url_input)
        layout.addWidget(QLabel("Model ID"))
        layout.addWidget(self.model_input)
        layout.addWidget(QLabel(trl("api_key_label")))
        layout.addWidget(self.api_key_input)
        save_button = QPushButton(trl("save"))
        save_button.clicked.connect(self.saveCustom)
        layout.addWidget(save_button)

    def saveCustom(self):
        base_url = self.base_url_input.text().strip()
        model = self.model_input.text().strip()
        if not base_url or not model:
            QMessageBox.warning(
                self, trl("error"), "Base URL and model are required."
            )
            return
        settings.setValue("custom_provider_base_url", base_url)
        settings.setValue("custom_provider_model", model)
        if not storeProviderKey("custom", self.api_key_input.text().strip()):
            QMessageBox.warning(self, trl("error"), trl("keyring_error"))
            return
        self.accept()


