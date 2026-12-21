"""Docimo LLM panel: local model lifecycle and chat orchestration."""

import gc
import json
import logging
import os
import time
from typing import ClassVar

import pycld2 as cld2
from PySide6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QMessageBox,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from segmentillion.modules.appstate import settings
from segmentillion.modules.llm_common import (
    active_theme,
    parseThinkingTags,
    stripThinkTags,
    trl,
)
from segmentillion.modules.llm_providers import (
    PROVIDER_REGISTRY,
    CustomProviderDialog,
    OpenRouterModelFetcher,
    OpenRouterSettings,
    OpenRouterThread,
    readApiKey,
    readProviderKey,
    storeApiKey,
    storeProviderKey,
)
from segmentillion.modules.llm_ui import (
    GHOST_BUTTON_STYLE,
    PRIMARY_BUTTON_STYLE,
    SELECTOR_STYLE,
    AIMessageWidget,
    ArrowComboBox,
    ChatInput,
    ClickableLabel,
    DotSpinner,
    FadeScrollArea,
    HoverIconButton,
    InnerBrowser,
    UserMessageWidget,
    ghost_button_style,
    make_icon_button,
    make_svg_icon,
    primary_button_style,
    selector_style,
    set_button_a11y,
    set_icon_button,
)

logger = logging.getLogger(__name__)

__all__ = [
    "GHOST_BUTTON_STYLE",
    "PRIMARY_BUTTON_STYLE",
    "PROVIDER_REGISTRY",
    "SELECTOR_STYLE",
    "AIMessageWidget",
    "ArrowComboBox",
    "ChatInput",
    "ClickableLabel",
    "CustomProviderDialog",
    "DotSpinner",
    "FadeScrollArea",
    "HoverIconButton",
    "InnerBrowser",
    "LLMDocimoMixin",
    "LLMThread",
    "ModelLoader",
    "OpenRouterModelFetcher",
    "OpenRouterSettings",
    "OpenRouterThread",
    "UserMessageWidget",
    "active_theme",
    "ghost_button_style",
    "make_icon_button",
    "make_svg_icon",
    "parseThinkingTags",
    "primary_button_style",
    "readApiKey",
    "readProviderKey",
    "selector_style",
    "set_button_a11y",
    "set_icon_button",
    "storeApiKey",
    "storeProviderKey",
    "stripThinkTags",
    "trl",
]


class LLMThread(QThread):
    token_received = Signal(str)
    generation_finished = Signal()
    error_occurred = Signal(str)
    usage_received = Signal(int)

    def __init__(self, prompt, llm):
        super().__init__()
        self.prompt = prompt
        self.llm = llm
        self.abort_flag = False

    def abort(self):
        self.abort_flag = True

    def run(self):
        if not self.llm:
            self.error_occurred.emit(trl("model_not_loaded"))
            return

        try:
            stream = self.llm.create_chat_completion(
                messages=[{"role": "user", "content": self.prompt}], stream=True
            )

            for chunk in stream:
                if self.abort_flag:
                    break

                delta = chunk["choices"][0]["delta"]
                if "content" in delta:
                    self.token_received.emit(delta["content"])
                usage = chunk.get("usage") or {}
                completion_tokens = usage.get("completion_tokens")
                if completion_tokens:
                    self.usage_received.emit(int(completion_tokens))

            self.generation_finished.emit()

        except Exception as e:  # noqa: BLE001
            if not self.abort_flag:
                self.error_occurred.emit(str(e))


class ModelLoader(QThread):
    """Loads a GGUF model in the background via the profile chain.

    UI thread stays free; results return to the main thread via signals.
    error messages are not sniffed - the real message is shown.
    """

    model_loaded = Signal(object)  # Llama instance
    load_failed = Signal(str)

    PROFILES: ClassVar = [
        # (n_ctx, n_gpu_layers, n_threads, n_batch, flash_attn, cache_k, cache_v)
        (8192, -1, 4, 1024, True, "q8_0", "q4_0"),
        (8192, 20, 4, 1024, True, "q8_0", "q4_0"),
        (4096, 10, 4, 512, True, "q4_0", "q4_0"),
        (2048, 0, 6, 256, False, "f16", "f16"),  # CPU fallback
    ]

    OOM_KEYWORDS = (
        "out of memory",
        "out_of_memory",
        "out of host memory",
        "out of device memory",
        "unable to allocate",
        "failed to allocate",
        "not enough memory",
    )

    def __init__(self, model_path, old_llm, loader_fn):
        super().__init__()
        self.model_path = model_path
        self._old_llm = old_llm
        self._loader_fn = loader_fn

    def run(self):
        # Keep the old model here - UI does not freeze for 1 s
        if self._old_llm is not None:
            del self._old_llm
            self._old_llm = None
        time.sleep(1.0)

        last_error = None
        for profile in self.PROFILES:
            time.sleep(0.5)
            try:
                llm = self._loader_fn(self.model_path, *profile)
                self.model_loaded.emit(llm)
                return
            except Exception as e:  # noqa: BLE001
                last_error = e
                error_string = str(e).lower()
                is_oom = self._is_oom(error_string)

                if "gguf" in error_string or ("magic" in error_string and not is_oom):
                    self.load_failed.emit(trl("invalid_gguf"))
                    return
                if not is_oom:
                    self.load_failed.emit(str(e))  # REAL message
                    return
                # OOM -> drop to the next profile

        self.load_failed.emit(trl("vram_msg").format(last_error))

    @staticmethod
    def _is_oom(error_string):
        # vulkan/cuda not listed - driver error != memory error
        return any(keyword in error_string for keyword in ModelLoader.OOM_KEYWORDS)


class LLMDocimoMixin:
    def llm_init_state(self):
        self.conversation_history = []
        self.last_user_prompt = ""
        self.current_streaming_text = ""
        self.generation_start_time = 0.0
        self.generated_token_count = 0
        self.is_generating = False
        self.llm = None
        self.active_model_name = ""
        self.loaded_model_name = ""
        self.loaded_model_path = ""
        self.local_models = settings.value("local_models", [])
        if not isinstance(self.local_models, list):
            self.local_models = []

        # single-shot timer batching stream updates
        self._stream_flush_timer = QTimer(self)
        self._stream_flush_timer.setSingleShot(True)
        self._stream_flush_timer.setInterval(120)
        self._stream_flush_timer.timeout.connect(self.LLMupdateUI)

    def _load_try(
        self,
        model_path,
        context_size,
        gpu_layers,
        thread_count,
        batch_size,
        flash_attn,
        cache_k,
        cache_v,
    ):
        from importlib.util import find_spec

        if find_spec("llama_cpp") is None:
            raise ImportError(
                "llama-cpp-python is not installed.\n"
                "CPU:  pip install llama-cpp-python\n"
                "Vulkan (GPU):  set CMAKE_ARGS=-DGGML_VULKAN=on before install."
            )

        from llama_cpp import Llama

        return Llama(
            model_path=model_path,
            n_gpu_layers=gpu_layers,
            n_ctx=context_size,
            n_threads=thread_count,
            n_batch=batch_size,
            n_ubatch=batch_size // 2,
            use_mmap=True,
            use_mlock=False,
            offload_kqv=True,
            flash_attn=flash_attn,
            cache_type_k=cache_k,
            cache_type_v=cache_v,
            verbose=False,
        )

    def load_model(self):
        if self.is_generating:
            return  # no model loading while generation runs
        model_path = self.local_model_selector.currentData()
        if not model_path or not os.path.exists(model_path):
            return

        loader = getattr(self, "_model_loader", None)
        if loader is not None and loader.isRunning():
            return  # load already in progress - double-click guard

        # Hand the old model reference to the worker (freed in the worker)
        old_llm = self.llm
        self.llm = None
        self.loaded_model_name = ""
        self.loaded_model_path = ""
        gc.collect()  # main thread only: worker-side GC can kill GUI objects
        self.updateLocalModelsUI()

        self._model_loader = ModelLoader(model_path, old_llm, self._load_try)
        self._model_loader.model_loaded.connect(self._onModelLoaded)
        self._model_loader.load_failed.connect(self._onModelLoadFailed)
        self._model_loader.finished.connect(self.updateLocalModelsUI)
        self._model_loader.start()
        self.updateLocalModelsUI()

    def _onModelLoaded(self, llm):
        self.llm = llm
        model_path = self._model_loader.model_path
        self.loaded_model_name = os.path.basename(model_path)
        self.loaded_model_path = model_path
        if model_path not in self.local_models:
            self.local_models.append(model_path)
        settings.setValue("local_models", self.local_models)
        settings.sync()
        self.refreshLocalModelsList()

    def _onModelLoadFailed(self, error_message):
        self.loaded_model_name = ""
        self.loaded_model_path = ""
        self.refreshLocalModelsList()
        QMessageBox.critical(self.ai_widget, trl("error"), error_message)

    def eject_model(self):
        if self.is_generating:
            return  # no eject while generation runs (RAM 2x / half state)
        loader = getattr(self, "_model_loader", None)
        if loader is not None and loader.isRunning():
            return  # no eject while loading
        if self.llm:
            self.eject_model_button.setEnabled(False)
            QApplication.setOverrideCursor(Qt.WaitCursor)
            QApplication.processEvents()
            try:
                del self.llm
                self.llm = None
                gc.collect()
                time.sleep(1.5)
            finally:
                QApplication.restoreOverrideCursor()
        self.loaded_model_name = ""
        self.loaded_model_path = ""
        self.refreshLocalModelsList()
        self.updateLocalModelsUI()

    def refreshLocalModelsList(self):
        previous_path = self.local_model_selector.currentData()
        self.local_model_selector.clear()
        valid_models = []
        target_index = -1
        for model_path in self.local_models:
            if os.path.exists(model_path):
                valid_models.append(model_path)
                self.local_model_selector.addItem(
                    os.path.basename(model_path), model_path
                )
                index = self.local_model_selector.count() - 1
                wanted_path = self.loaded_model_path or previous_path
                if wanted_path and model_path == wanted_path:
                    target_index = index
        self.local_models = valid_models
        settings.setValue("local_models", self.local_models)
        settings.sync()

        if target_index >= 0:
            self.local_model_selector.setCurrentIndex(target_index)
        for i in range(self.local_model_selector.count()):
            self.local_model_selector.setItemData(
                i, self.local_model_selector.itemData(i), Qt.ToolTipRole
            )
        self.updateLocalModelsUI()

    def add_model(self):
        selected_path, _ = QFileDialog.getOpenFileName(
            self, trl("select_gguf"), "", "GGUF (*.gguf)"
        )
        if not selected_path:
            return
        if selected_path not in self.local_models:
            self.local_models.append(selected_path)
            settings.setValue("local_models", self.local_models)
        self.refreshLocalModelsList()
        for i in range(self.local_model_selector.count()):
            if self.local_model_selector.itemData(i) == selected_path:
                self.local_model_selector.setCurrentIndex(i)
                break

    def delete_model(self):
        selected_path = self.local_model_selector.currentData()
        if selected_path and selected_path in self.local_models:
            self.local_models.remove(selected_path)
            settings.setValue("local_models", self.local_models)
            self.refreshLocalModelsList()

    def _loader_is_running(self):
        loader = getattr(self, "_model_loader", None)
        return loader is not None and loader.isRunning()

    def updateLocalModelsUI(self):
        is_loading = self._loader_is_running()
        is_model_loaded = self.llm is not None
        has_models = self.local_model_selector.count() > 0

        self.load_model_button.setVisible(not is_model_loaded)
        self.add_model_button.setVisible(not is_model_loaded)
        self.delete_model_button.setVisible(not is_model_loaded)
        self.eject_model_button.setVisible(is_model_loaded)
        self.eject_model_button.setEnabled(is_model_loaded)
        self.local_model_selector.setEnabled(not is_model_loaded and not is_loading)
        self.load_model_button.setEnabled(has_models and not is_loading)
        self.add_model_button.setEnabled(not is_loading)
        self.delete_model_button.setEnabled(has_models and not is_loading)
        if hasattr(self, "loading_spinner"):
            if is_loading:
                self.loading_spinner.start()
            else:
                self.loading_spinner.stop()
        if hasattr(self, "load_progress"):
            self.load_progress.setVisible(is_loading)
        if is_loading:
            set_button_a11y(self.load_model_button, trl("panel_loading"))
        else:
            set_button_a11y(
                self.load_model_button,
                getattr(self, "_load_button_tooltip", trl("panel_load")),
            )
        for button in (
            self.load_model_button,
            self.add_model_button,
            self.delete_model_button,
            self.eject_model_button,
        ):
            button.setCursor(
                Qt.PointingHandCursor if button.isEnabled() else Qt.ArrowCursor
            )

    def openProviderSettings(self):
        provider_id = self.service_provider_selector.currentData() or "openrouter"
        if provider_id == "custom":
            CustomProviderDialog(self.ai_widget).exec()
            return
        OpenRouterSettings(self.ai_widget, provider_id).exec()

    def fetchProviderModels(self):
        provider_id = self.service_provider_selector.currentData() or "openrouter"
        provider = PROVIDER_REGISTRY.get(provider_id, PROVIDER_REGISTRY["openrouter"])
        base_url = provider["base"] or settings.value("custom_provider_base_url", "")
        if not base_url:
            QMessageBox.warning(self, trl("error"), "Base URL is not set.")
            return
        api_key = readProviderKey(provider_id)
        if not api_key and provider_id != "custom":
            QMessageBox.warning(self, trl("error"), trl("api_key_first"))
            return
        if getattr(self, "_model_fetcher", None) is not None and (
            self._model_fetcher.isRunning()
        ):
            return
        self._model_fetcher = OpenRouterModelFetcher(api_key, base_url)

        def finish_fetch(models):
            if hasattr(self, "fetch_spinner"):
                self.fetch_spinner.stop()
            self._populateProviderModels(models, provider_id)

        def fail_fetch(message):
            if hasattr(self, "fetch_spinner"):
                self.fetch_spinner.stop()
            QMessageBox.critical(self.ai_widget, trl("error"), message)

        self._model_fetcher.models_fetched.connect(finish_fetch)
        self._model_fetcher.fetch_error.connect(fail_fetch)
        if hasattr(self, "fetch_spinner"):
            self.fetch_spinner.start()
        self._model_fetcher.start()

    def _populateProviderModels(self, models_data, provider_id="openrouter"):
        selector = self.openrouter_model_selector
        selector.clear()
        if provider_id == "custom":
            model = settings.value("custom_provider_model", "")
            if model:
                selector.addItem(model, model)
            return
        free_models = []
        paid_models = []
        for item in models_data:
            model_id = item.get("id", "")
            if not model_id:
                continue
            if provider_id == "openrouter" and model_id.endswith(":free"):
                free_models.append(model_id)
            else:
                paid_models.append(model_id)
        for model_id in free_models:
            selector.addItem(model_id, model_id)
        if free_models and paid_models:
            selector.insertSeparator(selector.count())
        for model_id in paid_models:
            selector.addItem(model_id, model_id)

    def fetchOpenRouterModels(self):
        api_key = readApiKey()
        if not api_key:
            QMessageBox.warning(self, trl("error"), trl("api_key_first"))
            return

        if (
            getattr(self, "_model_fetcher", None) is not None
            and self._model_fetcher.isRunning()
        ):
            return  # previous fetch still running - double-click guard

        self._model_fetcher = OpenRouterModelFetcher(api_key)
        self._model_fetcher.models_fetched.connect(self._populateOpenRouterModels)
        self._model_fetcher.fetch_error.connect(
            lambda msg: QMessageBox.critical(None, "Error", msg)
        )
        self._model_fetcher.start()

    def _populateOpenRouterModels(self, models_data):
        free_models = [m for m in models_data if m.get("id", "").endswith(":free")]
        paid_models = [m for m in models_data if not m.get("id", "").endswith(":free")]
        self.openrouter_model_selector.clear()
        for model in free_models:
            self.openrouter_model_selector.addItem(
                model.get("id", ""), model.get("id", "")
            )
        if free_models:
            self.openrouter_model_selector.insertSeparator(
                self.openrouter_model_selector.count()
            )
        for model in paid_models:
            self.openrouter_model_selector.addItem(
                model.get("id", ""), model.get("id", "")
            )

    def _contextCharBudget(self):
        """Approximate input budget from the model context (chars, not tokens)."""
        is_local = self.service_provider_selector.currentText() == "llama-cpp"
        if is_local:
            n_ctx = 8192
            try:
                if self.llm is not None:
                    n_ctx = int(self.llm.n_ctx())
            except Exception:
                logger.debug("n_ctx unavailable", exc_info=True)
            # ~3.4 chars/token and 55% of the window for input, 45% for output.
            return max(6000, int(n_ctx * 0.55 * 3.4))
        return 24000

    def buildContextHistory(self, prompt, use_context=True):
        prompt = prompt or ""
        if not use_context or not self.conversation_history:
            return prompt
        budget = self._contextCharBudget()
        header = f"User: {prompt}\nAssistant:"
        if len(header) > budget:
            keep = max(200, budget - 45)
            prompt = f"...[truncated]\n{prompt[-keep:]}"
            header = f"User: {prompt}\nAssistant:"
        remaining = budget - len(header)
        context_parts = []
        dropped = 0
        for role, content in reversed(self.conversation_history[-10:]):
            _, clean_content, _ = parseThinkingTags(content)
            clean_content = stripThinkTags(clean_content or content).strip()
            if not clean_content:
                continue
            prefix = "User: " if role == "user" else "Assistant: "
            line = f"{prefix}{clean_content}"
            separator = 2 if context_parts else 0
            if len(line) + separator <= remaining:
                context_parts.append(line)
                remaining -= len(line) + separator
            elif not context_parts and remaining > 300:
                keep = max(200, remaining - len(prefix) - 20)
                line = f"{prefix}...[truncated]\n{clean_content[-keep:]}"
                context_parts.append(line)
                break
            else:
                dropped += 1
                break
        context_parts.reverse()
        context_parts.append(header)
        if dropped:
            logger.debug(
                "adaptive context: dropped %d older messages (budget %d chars)",
                dropped,
                budget,
            )
        return "\n\n".join(context_parts)

    def LLMinitBar(self):
        self._panel_collapsed = False
        self._panel_anim = None
        self.ai_widget = QWidget(self)
        self.ai_widget.setObjectName("AI")
        self.ai_widget.setContentsMargins(0, 0, 0, 0)
        self.ai_widget.setMinimumHeight(515)
        self.ai_widget.setMaximumHeight(515)
        self.ai_widget.setMinimumWidth(340)
        self.ai_widget.setMaximumWidth(450)
        self.ai_widget.hide()

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(14, 12, 14, 12)
        main_layout.setSpacing(8)
        self.panel_layout = main_layout

        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(6)

        self.ai_label = ClickableLabel("Docimo")
        self.ai_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.ai_label.setCursor(Qt.PointingHandCursor)
        self.ai_label.setToolTip(trl("panel_collapse"))
        self.ai_label.setAccessibleName("Docimo")
        self.ai_label.setAccessibleDescription(trl("panel_collapse"))
        self.ai_label.setStyleSheet(
            "color:#f5f5f7;font-weight:600;font-size:15px;"
            "background:transparent;padding:4px 6px;"
        )
        self.ai_label.setMinimumHeight(30)
        self.ai_label.clicked.connect(self.togglePanelCollapsed)
        self.minimize_button = make_icon_button(
            "minimize", trl("panel_collapse"), size=30, icon_size=15, color="#9a9aa2"
        )
        self.minimize_button.setStyleSheet(GHOST_BUTTON_STYLE)
        self.minimize_button.clicked.connect(self.togglePanelCollapsed)
        self.hide_button = HoverIconButton(
            "close",
            trl("panel_close"),
            size=30,
            icon_size=15,
            color="#9a9aa2",
            hover_color="#e04040",
        )
        self.hide_button.setStyleSheet(GHOST_BUTTON_STYLE)
        self.hide_button.clicked.connect(self.hideAIWidget)

        header_layout.addWidget(self.ai_label, 1)
        header_layout.addWidget(self.minimize_button, 0, Qt.AlignVCenter)
        header_layout.addWidget(self.hide_button, 0, Qt.AlignVCenter)
        main_layout.addLayout(header_layout)

        self.panel_body = QWidget()
        body_layout = QVBoxLayout(self.panel_body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(8)

        self.service_provider_selector = ArrowComboBox()
        self.service_provider_selector.addItem("llama-cpp", "llama-cpp")
        for provider_id, provider in PROVIDER_REGISTRY.items():
            self.service_provider_selector.addItem(provider["label"], provider_id)
        self.service_provider_selector.currentTextChanged.connect(
            self.onServiceProviderChanged
        )
        self.service_provider_selector.setFixedHeight(32)
        self.service_provider_selector.setStyleSheet(SELECTOR_STYLE)

        self.local_model_container = QWidget()
        local_model_layout = QHBoxLayout(self.local_model_container)
        local_model_layout.setContentsMargins(0, 0, 0, 0)
        local_model_layout.setSpacing(4)

        self.local_model_selector = ArrowComboBox()
        self.local_model_selector.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Fixed
        )
        self.local_model_selector.setFixedHeight(32)
        self.local_model_selector.setStyleSheet(SELECTOR_STYLE)

        self.loading_spinner = DotSpinner(self.local_model_container)

        self.load_model_button = make_icon_button(
            "load", trl("panel_load"), size=32, icon_size=16
        )
        load_tip = (
            "Load a local GGUF model (llama-cpp-python).\n\n"
            "Not installed?\n"
            "CPU:     pip install llama-cpp-python\n"
            "Vulkan:  set CMAKE_ARGS=-DGGML_VULKAN=on before install"
        )
        self.load_model_button.setToolTip(load_tip)
        self.load_model_button.setAccessibleDescription(load_tip)
        self._load_button_tooltip = load_tip
        self.load_model_button.setStyleSheet(GHOST_BUTTON_STYLE)
        self.load_model_button.clicked.connect(self.load_model)

        self.add_model_button = make_icon_button(
            "add", trl("panel_add_tip"), size=32, icon_size=16
        )
        self.add_model_button.setStyleSheet(GHOST_BUTTON_STYLE)
        self.add_model_button.clicked.connect(self.add_model)

        self.delete_model_button = make_icon_button(
            "delete", trl("panel_del_tip"), size=32, icon_size=16
        )
        self.delete_model_button.setStyleSheet(GHOST_BUTTON_STYLE)
        self.delete_model_button.clicked.connect(self.delete_model)

        self.eject_model_button = make_icon_button(
            "eject", trl("panel_eject_tip"), size=32, icon_size=16
        )
        self.eject_model_button.setStyleSheet(GHOST_BUTTON_STYLE)
        self.eject_model_button.clicked.connect(self.eject_model)

        local_model_layout.addWidget(self.loading_spinner)
        local_model_layout.addWidget(self.local_model_selector, 1)
        local_model_layout.addWidget(self.load_model_button)
        local_model_layout.addWidget(self.add_model_button)
        local_model_layout.addWidget(self.delete_model_button)
        local_model_layout.addWidget(self.eject_model_button)

        self.openrouter_model_container = QWidget()
        openrouter_layout = QHBoxLayout(self.openrouter_model_container)
        openrouter_layout.setContentsMargins(0, 0, 0, 0)
        openrouter_layout.setSpacing(2)

        self.openrouter_model_selector = ArrowComboBox()
        self.openrouter_model_selector.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Fixed
        )
        self.openrouter_model_selector.setFixedHeight(34)
        self.openrouter_model_selector.setStyleSheet(SELECTOR_STYLE)

        self.fetch_spinner = DotSpinner(self.openrouter_model_container)

        self.api_key_button = make_icon_button(
            "key", trl("panel_key"), size=32, icon_size=16
        )
        self.api_key_button.setStyleSheet(GHOST_BUTTON_STYLE)
        self.api_key_button.clicked.connect(self.openProviderSettings)

        self.refresh_models_button = make_icon_button(
            "refresh", trl("panel_ref"), size=32, icon_size=16
        )
        self.refresh_models_button.setStyleSheet(GHOST_BUTTON_STYLE)
        self.refresh_models_button.clicked.connect(self.fetchProviderModels)

        openrouter_layout.addWidget(self.fetch_spinner)
        openrouter_layout.addWidget(self.openrouter_model_selector, 1)
        openrouter_layout.addWidget(self.api_key_button)
        openrouter_layout.addWidget(self.refresh_models_button)
        self.openrouter_model_container.hide()

        body_layout.addWidget(self.service_provider_selector)
        body_layout.addWidget(self.local_model_container)
        body_layout.addWidget(self.openrouter_model_container)

        self.load_progress = QProgressBar()
        self.load_progress.setRange(0, 0)
        self.load_progress.setTextVisible(False)
        self.load_progress.setFixedHeight(3)
        self.load_progress.hide()
        body_layout.addWidget(self.load_progress)
        self.refreshLocalModelsList()

        self.scrollable_area = FadeScrollArea()
        self.scrollable_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.scrollable_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scrollable_area.setWidgetResizable(True)
        self.scrollable_area.setStyleSheet(
            "QScrollArea{background:transparent;border:none;}"
            "QScrollBar:vertical{background:transparent;width:8px;"
            "border:none;margin:2px 0px;}"
            "QScrollBar::handle:vertical{background:rgba(255,255,255,55);"
            "min-height:28px;border-radius:4px;}"
            "QScrollBar::handle:vertical:hover{background:rgba(255,255,255,95);}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical"
            "{height:0px;background:none;}"
            "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical"
            "{background:transparent;}"
        )
        self.messages_layout = QVBoxLayout()
        self.messages_layout.setSpacing(14)
        self.messages_layout.setContentsMargins(6, 6, 6, 36)
        self.messages_layout.addStretch()

        scroll_contents = QWidget()
        scroll_contents.setLayout(self.messages_layout)
        self.scrollable_area.setWidget(scroll_contents)
        body_layout.addWidget(self.scrollable_area, 1)

        self.input_shell = QFrame()
        self.input_shell.setObjectName("inputShell")
        self.input_shell.setMinimumHeight(64)
        shell_layout = QHBoxLayout(self.input_shell)
        shell_layout.setContentsMargins(10, 6, 6, 6)
        shell_layout.setSpacing(6)

        self.input_text = ChatInput(self)
        self.input_text.setPlaceholderText(trl("message_placeholder"))
        self.input_text.setMinimumHeight(40)
        self.input_text.setMaximumHeight(100)
        self.input_text.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.input_text.setStyleSheet(
            "QPlainTextEdit{background:transparent;border:none;"
            "font-size:14px;padding:4px 2px;}"
        )
        input_palette = self.input_text.palette()
        input_palette.setColor(QPalette.PlaceholderText, QColor("#8c8c94"))
        self.input_text.setPalette(input_palette)

        self.clear_button = make_icon_button(
            "clear", trl("clear"), size=24, icon_size=14, color="#9a9aa2"
        )
        self.clear_button.setStyleSheet(GHOST_BUTTON_STYLE)
        self.clear_button.clicked.connect(self.clearMessages)

        self.predict_button = make_icon_button(
            "send", trl("panel_send"), size=38, icon_size=18, color="#17171a"
        )
        self.predict_button.setStyleSheet(PRIMARY_BUTTON_STYLE)
        self.predict_button.clicked.connect(self.LLMpredict)

        right_buttons = QVBoxLayout()
        right_buttons.setContentsMargins(0, 0, 0, 0)
        right_buttons.setSpacing(2)
        right_buttons.addWidget(self.clear_button, 0, Qt.AlignRight)
        right_buttons.addStretch(1)
        right_buttons.addWidget(self.predict_button, 0, Qt.AlignRight)

        shell_layout.addWidget(self.input_text, 1)
        shell_layout.addLayout(right_buttons)
        body_layout.addWidget(self.input_shell)
        main_layout.addWidget(self.panel_body, 1)

        container = QWidget(self.ai_widget)
        # Scope the panel paint: an unscoped sheet cascades into every
        # descendant and was repainting QScrollBar handles invisible.
        container.setObjectName("aiPanel")
        container.setLayout(main_layout)
        self.panel_container = container
        container.setStyleSheet(
            "#aiPanel{background:rgba(23,23,26,246);"
            "border-radius:18px;"
            "border:1px solid rgba(255,255,255,22);}"
        )
        self.ai_widget.setLayout(QVBoxLayout())
        self.ai_widget.layout().setContentsMargins(0, 0, 0, 0)
        self.ai_widget.layout().addWidget(container, 1)
        self.ai_widget.setStyleSheet("background:transparent;")
        self.applyLLMTheme(active_theme())

    def applyLLMTheme(self, theme):
        """Repaints the whole Docimo panel from semantic theme tokens."""
        if theme is None:
            theme = active_theme()
        self._theme = theme
        if hasattr(self, "panel_container"):
            self.panel_container.setStyleSheet(
                f"#aiPanel{{background:{theme.panel_bg};"
                "border-radius:18px;"
                f"border:1px solid {theme.panel_border};}}"
            )
        if hasattr(self, "ai_label"):
            self.ai_label.setStyleSheet(
                f"color:{theme.panel_text};font-size:15px;font-weight:600;"
                "background:transparent;"
            )

        icon_buttons = (
            ("load_model_button", "load", 16),
            ("add_model_button", "add", 16),
            ("delete_model_button", "delete", 16),
            ("eject_model_button", "eject", 16),
            ("api_key_button", "key", 16),
            ("refresh_models_button", "refresh", 16),
            ("clear_button", "clear", 14),
        )
        for attr, default_icon, icon_px in icon_buttons:
            button = getattr(self, attr, None)
            if button is None:
                continue
            icon_name = button.property("iconName") or default_icon
            set_icon_button(button, icon_name, theme.panel_text_muted, icon_px)
            button.setStyleSheet(ghost_button_style(theme))

        for attr, icon_name in (
            ("hide_button", "close"),
            ("minimize_button", "minimize"),
        ):
            button = getattr(self, attr, None)
            if button is None:
                continue
            normal = theme.panel_text_dim
            if isinstance(button, HoverIconButton):
                button._normal_color = normal
                button._hover_color = (
                    "#e04040" if attr == "hide_button" else theme.panel_text
                )
                button._paint_icon(normal)
            else:
                set_icon_button(button, icon_name, normal, 15)
            button.setStyleSheet(ghost_button_style(theme))

        if hasattr(self, "predict_button"):
            current_icon = self.predict_button.property("iconName") or "send"
            set_icon_button(
                self.predict_button,
                current_icon,
                theme.panel_accent_text,
                18,
            )
            self.predict_button.setStyleSheet(primary_button_style(theme))

        for combo in (
            getattr(self, "service_provider_selector", None),
            getattr(self, "local_model_selector", None),
            getattr(self, "openrouter_model_selector", None),
        ):
            if combo is None:
                continue
            combo.setStyleSheet(selector_style(theme))
            if isinstance(combo, ArrowComboBox):
                combo.setArrowColor(theme.panel_text_muted)

        if hasattr(self, "input_shell"):
            self.input_shell.setStyleSheet(
                f"QFrame#inputShell{{background:{theme.panel_input};"
                f"border:1px solid {theme.panel_input_border};"
                "border-radius:14px;}"
            )
        if hasattr(self, "input_text"):
            self.input_text.setStyleSheet(
                f"QPlainTextEdit{{background:transparent;color:{theme.panel_text};"
                "border:none;font-size:14px;padding:4px 2px;}"
            )
            palette = self.input_text.palette()
            palette.setColor(QPalette.PlaceholderText, QColor(theme.panel_text_dim))
            self.input_text.setPalette(palette)

        if hasattr(self, "scrollable_area"):
            self.scrollable_area.setStyleSheet(
                "QScrollArea{background:transparent;border:none;}"
                "QScrollBar:vertical{background:transparent;width:8px;"
                "border:none;margin:2px 0px;}"
                "QScrollBar::handle:vertical{"
                f"background:{theme.panel_scroll_handle};"
                "min-height:28px;border-radius:4px;}"
                "QScrollBar::handle:vertical:hover{"
                f"background:{theme.panel_scroll_hover};}}"
                "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical"
                "{height:0px;background:none;}"
                "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical"
                "{background:transparent;}"
            )
            if isinstance(self.scrollable_area, FadeScrollArea):
                self.scrollable_area.setFadeColor(theme.panel_fade)

        if hasattr(self, "load_progress"):
            self.load_progress.setStyleSheet(
                "QProgressBar{background:transparent;border:none;}"
                "QProgressBar::chunk{"
                f"background:{theme.panel_accent};"
                "border-radius:1px;}"
            )
        for attr in ("loading_spinner", "fetch_spinner"):
            spinner = getattr(self, attr, None)
            if spinner is not None:
                spinner.setColor(theme.panel_text_muted)

        if hasattr(self, "messages_layout"):
            for index in range(self.messages_layout.count()):
                item = self.messages_layout.itemAt(index)
                widget = item.widget() if item is not None else None
                if widget is None:
                    continue
                for target in [widget, *widget.findChildren(QWidget)]:
                    if hasattr(target, "applyTheme"):
                        target.applyTheme(theme)

    def translate_ai_panel(self):
        """Updates AI panel labels/tooltips/accessibility on language change."""
        if self._loader_is_running():
            set_button_a11y(self.load_model_button, trl("panel_loading"))
        else:
            set_button_a11y(self.load_model_button, trl("panel_load"))
        set_button_a11y(self.add_model_button, trl("panel_add_tip"))
        set_button_a11y(self.delete_model_button, trl("panel_del_tip"))
        set_button_a11y(self.eject_model_button, trl("panel_eject_tip"))
        set_button_a11y(self.api_key_button, trl("panel_key"))
        set_button_a11y(self.refresh_models_button, trl("panel_ref"))
        set_button_a11y(self.clear_button, trl("clear"))
        set_button_a11y(self.hide_button, trl("panel_close"))
        if self.is_generating:
            set_icon_button(self.predict_button, "stop")
            set_button_a11y(self.predict_button, trl("panel_stop"))
        else:
            set_icon_button(self.predict_button, "send")
            set_button_a11y(self.predict_button, trl("panel_send"))
        if getattr(self, "_panel_collapsed", False):
            self.ai_label.setToolTip(trl("panel_expand"))
            self.ai_label.setAccessibleDescription(trl("panel_expand"))
        else:
            self.ai_label.setToolTip(trl("panel_collapse"))
            self.ai_label.setAccessibleDescription(trl("panel_collapse"))
        self.input_text.setPlaceholderText(trl("message_placeholder"))

    def onServiceProviderChanged(self, service_name):
        is_local = service_name == "llama-cpp"
        self.local_model_container.setVisible(is_local)
        self.openrouter_model_container.setVisible(not is_local)

    # @profile
    def LLMmessage(self, text, is_user=True, return_widget=False):
        if is_user:
            message_widget = UserMessageWidget(text)
            message_widget.applyTheme(
                getattr(self, "_theme", None) or active_theme()
            )
            self.messages_layout.insertWidget(
                self.messages_layout.count() - 1, message_widget
            )
            self._trim_message_widgets()
            return

        ai_widget = AIMessageWidget()
        ai_widget.applyTheme(getattr(self, "_theme", None) or active_theme())
        if text:
            thinking_text, response_text, _ = parseThinkingTags(text)
            clean_thinking = self.cleanJSONResponse(thinking_text)
            clean_response = self.cleanJSONResponse(response_text)
            if thinking_text:
                ai_widget.thinking_frame.show()
                ai_widget.thinking_text_browser.setMarkdown(clean_thinking)
                ai_widget.thinking_toggle_button.setText(" " + trl("thought"))
            if response_text:
                ai_widget.response_text_browser.setMarkdown(clean_response)
            elif not thinking_text:
                ai_widget.response_text_browser.setMarkdown(
                    self.cleanJSONResponse(text)
                )
            ai_widget.showActions(True)

        if self.last_user_prompt:
            ai_widget.setRegenerateCallback(self.regenerateResponse)

        wrapper_widget = QWidget()
        wrapper_layout = QHBoxLayout(wrapper_widget)
        wrapper_layout.setContentsMargins(0, 0, 0, 0)
        wrapper_layout.addWidget(ai_widget)
        self.messages_layout.insertWidget(
            self.messages_layout.count() - 1, wrapper_widget
        )
        self._trim_message_widgets()

        if return_widget:
            return ai_widget

    def _trim_message_widgets(self, keep=40):
        while self.messages_layout.count() > keep + 1:
            item = self.messages_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            else:
                del item

    def regenerateResponse(self):
        if not self.last_user_prompt or self.is_generating:
            return
        prompt = self.last_user_prompt
        self.LLMmessage(prompt, True)
        self.current_ai_widget = self.LLMmessage("", False, True)
        self.current_streaming_text = ""
        self.startGeneration(prompt)

    def LLMpredict(self):
        if self.is_generating:
            self.stopGeneration()
            return

        prompt = self.input_text.toPlainText().strip()
        if not prompt:
            return

        is_local = self.service_provider_selector.currentText() == "llama-cpp"
        if is_local and not self.llm:
            error_widget = self.LLMmessage(trl("local_model_not_loaded"), False, True)
            if error_widget:
                error_widget.setAsSystemMessage()
            return
        if not is_local and not self.openrouter_model_selector.currentData():
            error_widget = self.LLMmessage(trl("select_or_model"), False, True)
            if error_widget:
                error_widget.setAsSystemMessage()
            return

        self.last_user_prompt = prompt
        self.LLMmessage(prompt, True)
        self.input_text.clear()
        self.current_ai_widget = self.LLMmessage("", False, True)
        self.current_ai_widget.setRegenerateCallback(self.regenerateResponse)
        self.current_streaming_text = ""
        self.startGeneration(prompt)

    def startGeneration(self, prompt):
        self.is_generating = True
        self.generation_start_time = time.time()
        self.generated_token_count = 0
        self._usage_token_count = 0

        is_local = self.service_provider_selector.currentText() == "llama-cpp"
        if is_local:
            self.active_model_name = (
                self.loaded_model_name
                if self.loaded_model_name
                else os.path.basename(self.local_model_selector.currentText())
            )
        else:
            self.active_model_name = self.openrouter_model_selector.currentText()

        set_icon_button(self.predict_button, "stop")
        set_button_a11y(self.predict_button, trl("panel_stop"))
        self.runLLM(self.buildContextHistory(prompt, True))

    def _parkThread(self):
        """Holds the outgoing thread until it finishes (GC-safe).

    A QThread left unreferenced is destroyed while running (destroy crash).
        Bayat thread'in geciken sinyalleri LLMfinishGeneration'daki sender
    check silently swallows it.
        """
        old = getattr(self, "llm_thread", None)
        if old is not None and old.isRunning():
            if not hasattr(self, "_retired_threads"):
                self._retired_threads = []
            self._retired_threads.append(old)
            old.finished.connect(
                lambda t=old: (
                    self._retired_threads.remove(t)
                    if t in self._retired_threads
                    else None,
                    t.deleteLater(),
                )
            )

    def runLLM(self, prompt):
        self._parkThread()
        is_local = self.service_provider_selector.currentText() == "llama-cpp"
        if is_local:
            self.llm_thread = LLMThread(prompt, self.llm)
            self.llm_thread.token_received.connect(self.LLMappendToken)
            self.llm_thread.usage_received.connect(self.LLMsetUsage)
            self.llm_thread.generation_finished.connect(self.LLMfinishGeneration)
            self.llm_thread.error_occurred.connect(self.LLMhandleError)
            self.llm_thread.start()
        else:
            provider_id = self.service_provider_selector.currentData() or "openrouter"
            provider = PROVIDER_REGISTRY.get(
                provider_id, PROVIDER_REGISTRY["openrouter"]
            )
            base_url = provider["base"] or settings.value(
                "custom_provider_base_url", ""
            )
            api_key = readProviderKey(provider_id)
            model_id = self.openrouter_model_selector.currentData()
            self.llm_thread = OpenRouterThread(
                prompt,
                model_id,
                api_key,
                self.conversation_history,
                base_url=base_url,
            )
            self.llm_thread.token_received.connect(self.LLMappendToken)
            self.llm_thread.usage_received.connect(self.LLMsetUsage)
            self.llm_thread.generation_finished.connect(self.LLMfinishGeneration)
            self.llm_thread.error_occurred.connect(self.LLMhandleError)
            self.llm_thread.start()

    def stopGeneration(self):
        if hasattr(self, "llm_thread") and self.llm_thread.isRunning():
            self.llm_thread.abort()
        if self.current_streaming_text:
            self.current_streaming_text += "\n\n[Stopped]"
            self.LLMupdateUI()
        self.LLMfinishGeneration()

    def LLMsetUsage(self, completion_tokens):
        """Exact token count from the provider's usage block, when sent."""
        if not completion_tokens:
            return
        self._usage_token_count = int(completion_tokens)
        elapsed = max(time.time() - self.generation_start_time, 0.001)
        if hasattr(self, "current_ai_widget") and self.isWidgetAlive(
            self.current_ai_widget
        ):
            self.current_ai_widget.setTokenMetadata(
                self._usage_token_count, elapsed
            )

    # @profile
    def LLMappendToken(self, token_text):
        self.current_streaming_text += token_text
        self.generated_token_count += 1
        # NO full markdown re-render per token - flush at 120 ms
        if not self._stream_flush_timer.isActive():
            self._stream_flush_timer.start()

        scrollbar = self.scrollable_area.verticalScrollBar()
        if scrollbar.value() >= scrollbar.maximum() - 50:
            self._scroll_to_bottom_pending = True

    # @profile
    def LLMupdateUI(self):
        if not hasattr(self, "current_ai_widget") or not self.isWidgetAlive(
            self.current_ai_widget
        ):
            return
        active_widget = self.current_ai_widget

        if self.active_model_name and not active_widget.model_label.text():
            active_widget.model_label.setText(self.active_model_name)
            active_widget.model_label.show()

        thinking_text, response_text, is_streaming = parseThinkingTags(
            self.current_streaming_text
        )

        if thinking_text or is_streaming:
            active_widget.thinking_frame.show()
            active_widget.thinking_text_browser.setMarkdown(
                self.cleanJSONResponse(thinking_text)
            )
            if is_streaming:
                active_widget.thinking_toggle_button.setText(" " + trl("thinking"))
                active_widget.is_thinking_collapsed = False
                active_widget.thinking_toggle_button.setArrowType(Qt.DownArrow)
                active_widget.thinking_text_browser.show()
            else:
                active_widget.thinking_toggle_button.setText(" " + trl("thought"))
        else:
            active_widget.thinking_frame.hide()

        if response_text:
            active_widget.response_text_browser.setMarkdown(
                self.cleanJSONResponse(response_text)
            )
        elif not thinking_text and not is_streaming:
            active_widget.response_text_browser.setMarkdown(
                self.cleanJSONResponse(self.current_streaming_text)
            )

        elapsed_time = time.time() - self.generation_start_time
        display_tokens = self._usage_token_count or self.generated_token_count
        if elapsed_time > 0 and display_tokens > 0:
            active_widget.metadata_label.setText(
                f"{display_tokens / elapsed_time:.1f} tok/sec - {display_tokens} tokens"
            )
            active_widget.metadata_label.setVisible(True)

        if getattr(self, "_scroll_to_bottom_pending", False):
            self._scroll_to_bottom_pending = False
            sb = self.scrollable_area.verticalScrollBar()
            sb.setValue(sb.maximum())

    # @profile
    def LLMfinishGeneration(self):
        sender = self.sender()
        if (
            sender is not None
            and getattr(self, "llm_thread", None) is not None
            and sender is not self.llm_thread
        ):
            return  # stale thread delayed signal - new generation already running

        if not self.is_generating:
            return  # already finished (double-call guard of stop)

        self.is_generating = False
        self._stream_flush_timer.stop()  # pending throttle flush - final render below
        set_icon_button(self.predict_button, "send")
        set_button_a11y(self.predict_button, trl("panel_send"))
        if self.last_user_prompt:
            self.conversation_history.append(("user", self.last_user_prompt))

        _, response_text, _ = parseThinkingTags(self.current_streaming_text)
        clean_text = (
            response_text if response_text.strip() else self.current_streaming_text
        )

        if clean_text.strip():
            self.conversation_history.append(("assistant", clean_text))

        if len(self.conversation_history) > 40:
            del self.conversation_history[:-40]

        if hasattr(self, "current_ai_widget") and self.isWidgetAlive(
            self.current_ai_widget
        ):
            self.current_ai_widget.setRawText(self.current_streaming_text)
            self.current_ai_widget.setTokenMetadata(
                self._usage_token_count or self.generated_token_count,
                time.time() - self.generation_start_time,
            )
            self.current_ai_widget.showActions(bool(clean_text.strip()))
            self.LLMupdateUI()
            # Force exact sizing when generation ends (prevents leftover gaps)
            widget = self.current_ai_widget
            QTimer.singleShot(100, lambda: self._safeForceResize(widget))

    def LLMhandleError(self, error_message):
        if hasattr(self, "current_ai_widget") and self.isWidgetAlive(
            self.current_ai_widget
        ):
            self.current_ai_widget.response_text_browser.setHtml(
                f'<p style="color:#e06060;">Error: {error_message}</p>'
            )
            self.current_ai_widget.setAsSystemMessage()
        self.LLMfinishGeneration()

    def clearMessages(self):
        if (
            QMessageBox.question(
                self,
                trl("clear"),
                trl("clear_all_messages"),
                QMessageBox.Yes | QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            if self.is_generating:
                self.stopGeneration()  # stop generation before deleting

            while self.messages_layout.count():
                item = self.messages_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
                elif item.layout():
                    while item.layout().count():
                        sub_item = item.layout().takeAt(0)
                        if sub_item.widget():
                            sub_item.widget().deleteLater()
            self.messages_layout.addStretch()
            self.conversation_history = []
            self.last_user_prompt = ""
            self.current_streaming_text = ""

    def isWidgetAlive(self, widget):
        try:
            return widget is not None and widget.parent() is not None
        except RuntimeError:
            return False

    def _safeForceResize(self, widget):
        if self.isWidgetAlive(widget):
            widget.forceExactResize()

    def cleanJSONResponse(self, text):
        if not text:
            return text
        stripped_text = text.strip()
        if stripped_text.startswith(("[{", '{"type"')):
            try:
                parsed_data = json.loads(stripped_text)
                if (
                    isinstance(parsed_data, list)
                    and len(parsed_data) > 0
                    and isinstance(parsed_data[0], dict)
                    and "text" in parsed_data[0]
                ):
                    return parsed_data[0]["text"]
                if isinstance(parsed_data, dict) and "text" in parsed_data:
                    return parsed_data["text"]
            except Exception:
                logger.debug("JSON cleanup skipped", exc_info=True)
        return text

    def hideAIWidget(self):
        self.ai_widget.setVisible(False)

    def _detect_language(self, text):
        """cld2 language of the given text; language detection lives
        HERE only -- the editor's statistics never guess languages.
        Unreliable verdicts (short input) return None: no instruction."""
        try:
            is_reliable, _, details = cld2.detect(text)
            if not is_reliable:
                return None
            return details[0][1]
        except Exception:
            logger.debug("cld2 language detection skipped", exc_info=True)
            return None

    def LLMcontextPredict(self, action_type):
        if self.is_generating:
            self.stopGeneration()
        selected_text = self._editor.textCursor().selectedText().strip()
        if not selected_text:
            self.ai_widget.show()
            self.updateAiWidgetPosition()
            self.LLMmessage(trl("no_text_selected"), True)
            return

        prompt = f"{action_type}: {selected_text}" if action_type else selected_text
        detected = self._detect_language(selected_text)
        if detected:
            prompt = f"{prompt}\n\nRespond in {detected}."
        self.ai_widget.show()
        self.updateAiWidgetPosition()
        self.LLMmessage(prompt, True)

        is_local = self.service_provider_selector.currentText() == "llama-cpp"
        if is_local and not self.llm:
            error_widget = self.LLMmessage(trl("local_model_not_loaded"), False, True)
            if error_widget:
                error_widget.setAsSystemMessage()
            return
        if not is_local and not self.openrouter_model_selector.currentData():
            error_widget = self.LLMmessage(trl("select_or_model"), False, True)
            if error_widget:
                error_widget.setAsSystemMessage()
            return

        self.last_user_prompt = prompt
        self.current_ai_widget = self.LLMmessage("", False, True)
        self.current_ai_widget.setRegenerateCallback(self.regenerateResponse)
        self.current_streaming_text = ""
        self.startGeneration(prompt)

    def panelTopLimit(self):
        """Keep the floating panel below the protected-mode banner."""
        notice = getattr(self, "readonly_notice", None)
        if notice is not None and notice.isVisible():
            return notice.geometry().bottom() + 8
        return 138

    def panelBottomInset(self):
        """Bottom reservation so the panel stays clear of the status bar."""
        bar = getattr(self, "status_bar", None)
        height = 22
        if bar is not None:
            try:
                height = max(height, bar.sizeHint().height(), bar.height())
            except Exception:  # noqa: BLE001, S110
                pass
        return height + 8

    def panelExpandedHeight(self):
        desired = max(515, min(int(self.height() * 0.8), 800))
        available = self.height() - self.panelTopLimit() - self.panelBottomInset()
        return max(380, min(desired, available))

    def panelCollapsedHeight(self):
        return 42

    def togglePanelCollapsed(self):
        if getattr(self, "_panel_anim", None) is not None:
            return  # one smooth transition at a time
        collapsed = not self._panel_collapsed
        target_height = (
            self.panelCollapsedHeight() if collapsed else self.panelExpandedHeight()
        )
        start_pos = self.ai_widget.pos()
        end_pos = QPoint(
            start_pos.x(),
            self.height() - target_height - self.panelBottomInset(),
        )
        group = QParallelAnimationGroup(self)
        self._panel_anim = group
        self._panel_collapsed = collapsed
        self.panel_body.show()

        if not collapsed:
            # Resize while the panel is still docked below the window: the
            self.panel_layout.setContentsMargins(14, 12, 14, 12)
            self.ai_widget.setMinimumHeight(target_height)
            self.ai_widget.setMaximumHeight(target_height)

        move = QPropertyAnimation(self.ai_widget, b"pos", group)
        move.setDuration(320)
        move.setStartValue(start_pos)
        move.setEndValue(end_pos)
        move.setEasingCurve(QEasingCurve.InOutCubic)
        group.addAnimation(move)

        def finish():
            self.ai_widget.setMinimumHeight(target_height)
            self.ai_widget.setMaximumHeight(target_height)
            if collapsed:
                self.panel_body.hide()
            self._panel_anim = None
            self.updateAiWidgetPosition()
            group.deleteLater()

        group.finished.connect(finish)
        self.ai_label.setToolTip(
            trl("panel_expand") if collapsed else trl("panel_collapse")
        )
        self.ai_label.setAccessibleDescription(
            trl("panel_expand") if collapsed else trl("panel_collapse")
        )
        group.start()

    def updateAiWidgetPosition(self):
        if getattr(self, "_panel_anim", None) is not None:
            return  # the toggle animation owns geometry right now
        target_width = max(340, min(450, int(self.width() * 0.32)))
        self.ai_widget.setMinimumWidth(target_width)
        self.ai_widget.setMaximumWidth(target_width)
        collapsed = getattr(self, "_panel_collapsed", False)
        self.panel_layout.setContentsMargins(14, 12, 14, 0 if collapsed else 12)
        target_height = (
            self.panelCollapsedHeight()
            if collapsed
            else self.panelExpandedHeight()
        )
        self.ai_widget.setMinimumHeight(target_height)
        self.ai_widget.setMaximumHeight(target_height)
        if self.ai_widget.height() != target_height:
            self.ai_widget.resize(target_width, target_height)
        if self.ai_widget.width() != target_width:
            self.ai_widget.resize(target_width, self.ai_widget.height())
        ai_widget_width = self.ai_widget.width()
        ai_widget_height = self.ai_widget.height()

        view = getattr(self, "_segmented", None)
        if not (getattr(self, "_segmented_active", False) and view is not None):
            view = getattr(self, "graphicsView", None)
        if view is not None:
            right_x = view.mapTo(self, view.rect().topRight()).x()
            margin = view.verticalScrollBar().width() + 7
        else:
            right_x = self.width()
            margin = 9
        self.ai_widget.move(
            right_x - ai_widget_width - margin,
            self.height() - ai_widget_height - self.panelBottomInset(),
        )

    def toggleDock(self):
        if self.ai_widget.isHidden():
            self.ai_widget.show()
            self.updateAiWidgetPosition()
            self.ai_widget.raise_()
        else:
            self.ai_widget.hide()
