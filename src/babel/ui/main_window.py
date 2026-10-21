from __future__ import annotations

from pathlib import Path
import queue

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from babel.adapters.audio.windows.output_loopback import OutputDevice, list_wasapi_outputs
from babel.adapters.audio.windows.wasapi_microphone import InputDevice, list_wasapi_microphones
from babel.adapters.teams.window_titles import CachedCallParticipant
from babel.adapters.windows_user import local_display_name
from babel.application.live_microphone import (
    MIN_VOICE_RMS,
    LiveMicrophoneSession,
    SessionEvent,
)
from babel.application.local_models import ModelPreloader
from babel.domain.types import AudioSource, TranscriptMessage, TranslationDirection


_SPEAKER_CARD_COLORS_LIGHT = ("#f1effa", "#edf3fa", "#edf5f0", "#faf2e9", "#f8eef0", "#eef1fa")
_SPEAKER_CARD_COLORS_DARK = ("#302d42", "#293444", "#29372f", "#3b3227", "#3a2c32", "#293347")
_UNTRANSLATED_NOTE = "Transcripción provisional; todavía no traducida"
# Session events are drained on this period; it bounds the extra delay before text appears.
_EVENT_POLL_MS = 20


class ModernComboBox(QComboBox):
    """Qt combo box with a small chevron that matches Babel's active theme."""

    def __init__(self) -> None:
        super().__init__()
        self._dark_mode = False

    def set_dark_mode(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API name
        super().paintEvent(event)
        color = (
            "#c6c0f5" if self._dark_mode else "#6d5bd0"
        ) if self.underMouse() or self.hasFocus() else (
            "#aaa7bb" if self._dark_mode else "#858195"
        )
        if not self.isEnabled():
            color = "#9492a0" if self._dark_mode else "#777584"

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(
            QPen(
                QColor(color),
                1.8,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        center_x = self.width() - 17
        center_y = self.height() // 2
        painter.drawLine(center_x - 4, center_y - 2, center_x, center_y + 2)
        painter.drawLine(center_x, center_y + 2, center_x + 4, center_y - 2)


class MessageCard(QFrame):
    def __init__(self, message: TranscriptMessage, background_color: str) -> None:
        super().__init__()
        self.timestamp = message.timestamp
        self.speaker_label = message.author_label
        self.setObjectName("messageCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)
        source = "Micrófono" if message.source is AudioSource.LOCAL_MICROPHONE else "Teams"
        header = QLabel(f"{message.author_label} · {source} · {message.timestamp.strftime('%H:%M:%S')}")
        header.setObjectName("messageSource")
        initials = "".join(part[0] for part in message.author_label.split()[:2]).upper()
        self._speaker_avatar = QLabel(initials or "?")
        self._speaker_avatar.setObjectName("speakerAvatar")
        self._speaker_avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._speaker_avatar.setFixedSize(34, 34)
        header_row = QHBoxLayout()
        header_row.setSpacing(10)
        header_row.addWidget(self._speaker_avatar)
        header_row.addWidget(header, 1)
        original_caption = QLabel("Texto transcrito")
        original_caption.setObjectName("messageCaption")
        original = QLabel(message.original_text)
        original.setWordWrap(True)
        original.setObjectName("messageOriginal")

        translation_panel = QFrame()
        translation_panel.setObjectName("translationPanel")
        translation_layout = QVBoxLayout(translation_panel)
        translation_layout.setContentsMargins(10, 8, 10, 8)
        translation_layout.setSpacing(3)
        translation_caption = QLabel("Traducción")
        translation_caption.setObjectName("messageCaption")
        translated = QLabel(message.translated_text)
        translated.setWordWrap(True)
        translated.setObjectName("messageTranslation")
        layout.addLayout(header_row)
        layout.addWidget(original_caption)
        layout.addWidget(original)
        translation_layout.addWidget(translation_caption)
        translation_layout.addWidget(translated)
        layout.addWidget(translation_panel)
        self.set_theme(background_color, dark_mode=False)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        super().resizeEvent(event)
        self._sync_content_height()

    def _sync_content_height(self) -> None:
        if self.width() > 0 and self.hasHeightForWidth():
            content_height = self.heightForWidth(self.width())
            if content_height > 0 and self.minimumHeight() != content_height:
                self.setMinimumHeight(content_height)

    def set_theme(self, background_color: str, dark_mode: bool) -> None:
        border = "#4a485c" if dark_mode else "#e4e2ec"
        self.setStyleSheet(
            f"QFrame#messageCard {{ background: {background_color}; "
            f"border: 1px solid {border}; border-radius: 9px; }}"
        )
        avatar_background = "#817bd0" if dark_mode else "#7065bd"
        self._speaker_avatar.setStyleSheet(
            "QLabel#speakerAvatar { "
            f"background: {avatar_background}; color: white; "
            "border: none; border-radius: 17px; font-weight: 700; }"
        )


class HypothesisCard(QFrame):
    def __init__(
        self,
        source: AudioSource,
        author: str,
        text: str,
        background_color: str,
        utterance_id: int | None = None,
        color_key: str | None = None,
    ) -> None:
        super().__init__()
        self.utterance_id = utterance_id
        self.color_key = color_key or author
        self.setObjectName("hypothesisCard")
        self.set_theme(background_color, dark_mode=False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)
        self._origin = "Micrófono" if source is AudioSource.LOCAL_MICROPHONE else "Teams"
        self._header = QLabel(f"{author} · {self._origin} · provisional")
        self._header.setObjectName("messageSource")
        self._caption = QLabel("Texto en curso")
        self._caption.setObjectName("messageCaption")
        self._text = QLabel(text)
        self._text.setWordWrap(True)
        self._text.setObjectName("messageOriginal")
        self._note = QLabel(_UNTRANSLATED_NOTE)
        self._note.setWordWrap(True)
        self._note.setObjectName("messageTranslation")
        layout.addWidget(self._header)
        layout.addWidget(self._caption)
        layout.addWidget(self._text)
        layout.addWidget(self._note)

    def set_text(self, text: str) -> None:
        self._text.setText(text)
        self.updateGeometry()
        self._sync_content_height()

    def set_author(self, author: str) -> None:
        self._header.setText(f"{author} · {self._origin} · provisional")
        self.updateGeometry()
        self._sync_content_height()

    def set_translation(self, translation: str | None) -> None:
        # The header already marks the whole card as provisional.
        self._note.setText(translation or _UNTRANSLATED_NOTE)
        self.updateGeometry()
        self._sync_content_height()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        super().resizeEvent(event)
        self._sync_content_height()

    def _sync_content_height(self) -> None:
        if self.width() > 0 and self.hasHeightForWidth():
            content_height = self.heightForWidth(self.width())
            if content_height > 0 and self.minimumHeight() != content_height:
                self.setMinimumHeight(content_height)

    def set_theme(self, background_color: str, dark_mode: bool) -> None:
        border = "#817ca9" if dark_mode else "#aaa7c7"
        self.setStyleSheet(
            f"QFrame#hypothesisCard {{ background: {background_color}; "
            f"border: 1px dashed {border}; border-radius: 9px; }}"
        )


class ConversationCanvas(QWidget):
    """Message canvas with a centered first-run state outside the message layout."""

    def __init__(self) -> None:
        super().__init__()
        self._empty_state = QFrame(self)
        self._empty_state.setObjectName("emptyState")
        self._empty_state.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        empty_layout = QVBoxLayout(self._empty_state)
        self._empty_layout = empty_layout
        empty_layout.setContentsMargins(18, 16, 18, 16)
        empty_layout.setSpacing(6)

        self._empty_eyebrow = QLabel("SESIÓN TEMPORAL")
        self._empty_eyebrow.setObjectName("emptyEyebrow")
        self._empty_icon = QLabel("↔")
        self._empty_icon.setObjectName("emptyIcon")
        self._empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_icon.setFixedSize(50, 50)
        self._empty_title = QLabel("Tu conversación aparecerá aquí")
        self._empty_title.setObjectName("emptyTitle")
        self._empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_title.setWordWrap(True)
        self._empty_detail = QLabel("Inicia la sesión y verás juntos el texto original y su traducción.")
        self._empty_detail.setObjectName("emptyDetail")
        self._empty_detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_detail.setWordWrap(True)
        empty_layout.addWidget(self._empty_icon, 0, Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self._empty_eyebrow, 0, Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self._empty_title)
        empty_layout.addWidget(self._empty_detail)

    def set_has_content(self, has_content: bool) -> None:
        self._empty_state.setVisible(has_content is False)
        self._position_empty_state()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        super().resizeEvent(event)
        self._position_empty_state()

    def _position_empty_state(self) -> None:
        width = min(470, max(260, self.width() - 48))
        available_height = max(1, self.height())
        compact = available_height < 200
        very_compact = available_height < 100
        self._empty_eyebrow.setVisible(not compact)
        self._empty_detail.setVisible(not compact)
        self._empty_icon.setVisible(not very_compact)
        self._empty_layout.setContentsMargins(
            12 if compact else 18,
            8 if compact else 16,
            12 if compact else 18,
            8 if compact else 16,
        )
        self._empty_layout.setSpacing(4 if compact else 6)
        height = min(190, max(1, available_height - 16))
        self._empty_state.setGeometry(
            max(0, (self.width() - width) // 2),
            max(0, (available_height - height) // 2),
            width,
            height,
        )


class MainWindow(QMainWindow):
    def __init__(self, models_dir: Path, model_preloader: ModelPreloader | None = None) -> None:
        super().__init__()
        self._models_dir = models_dir
        self._model_preloader = model_preloader
        self._shown_preload_status: str | None = None
        self._devices: list[InputDevice] = []
        self._outputs: list[OutputDevice] = []
        self._remote_participant: str | None = None
        self._session: LiveMicrophoneSession | None = None
        self._teams_signal_reported = False
        self._degraded_sources: set[AudioSource] = set()
        self._behind_sources: set[AudioSource] = set()
        self._speaker_colors: dict[str, str] = {}
        self._dark_mode = False
        self._hypothesis_cards: dict[AudioSource, HypothesisCard] = {}
        self._confirmed_message_count = 0
        self._active_local_user_name = ""
        self._terminal_message: str | None = None
        self._pending_scroll_to_latest = False
        self.setWindowTitle("Babel")
        self.resize(1120, 780)
        self.setMinimumSize(900, 640)
        self._build_ui()
        self._load_devices()
        self._prefill_local_name()

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_events)
        self._poll_timer.start(_EVENT_POLL_MS)

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("windowBackdrop")
        self.setCentralWidget(root)
        outer_layout = QHBoxLayout(root)
        outer_layout.setContentsMargins(12, 12, 12, 12)
        outer_layout.setSpacing(0)

        shell = QFrame()
        shell.setObjectName("appShell")
        shell_layout = QHBoxLayout(shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(168)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(14, 20, 14, 16)
        sidebar_layout.setSpacing(12)

        sidebar_brand = QHBoxLayout()
        sidebar_brand.setSpacing(9)
        sidebar_logo = QLabel("B")
        sidebar_logo.setObjectName("sidebarLogo")
        sidebar_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sidebar_logo.setFixedSize(34, 34)
        sidebar_name = QLabel("Babel")
        sidebar_name.setObjectName("sidebarBrand")
        sidebar_brand.addWidget(sidebar_logo)
        sidebar_brand.addWidget(sidebar_name)
        sidebar_brand.addStretch(1)
        sidebar_layout.addLayout(sidebar_brand)

        sidebar_section = QLabel("ESPACIO DE TRABAJO")
        sidebar_section.setObjectName("sidebarSection")
        sidebar_layout.addSpacing(18)
        sidebar_layout.addWidget(sidebar_section)
        live_item = QFrame()
        live_item.setObjectName("sidebarActiveItem")
        live_item_layout = QHBoxLayout(live_item)
        live_item_layout.setContentsMargins(10, 9, 10, 9)
        live_item_layout.setSpacing(9)
        live_icon = QLabel("●")
        live_icon.setObjectName("sidebarLiveIcon")
        live_name = QLabel("En directo")
        live_name.setObjectName("sidebarActiveText")
        live_item_layout.addWidget(live_icon)
        live_item_layout.addWidget(live_name)
        live_item_layout.addStretch(1)
        sidebar_layout.addWidget(live_item)
        sidebar_layout.addStretch(1)

        privacy_card = QFrame()
        privacy_card.setObjectName("sidebarPrivacyCard")
        privacy_layout = QVBoxLayout(privacy_card)
        privacy_layout.setContentsMargins(11, 11, 11, 11)
        privacy_layout.setSpacing(5)
        privacy_title = QLabel("LOCAL Y TEMPORAL")
        privacy_title.setObjectName("sidebarPrivacyTitle")
        privacy_detail = QLabel("Audio y mensajes se descartan al detener la sesión.")
        privacy_detail.setObjectName("sidebarPrivacyDetail")
        privacy_detail.setWordWrap(True)
        privacy_layout.addWidget(privacy_title)
        privacy_layout.addWidget(privacy_detail)
        sidebar_layout.addWidget(privacy_card)

        content = QWidget()
        content.setObjectName("page")
        page = QVBoxLayout(content)
        page.setContentsMargins(22, 14, 22, 14)
        page.setSpacing(10)
        shell_layout.addWidget(sidebar)
        shell_layout.addWidget(content, 1)
        outer_layout.addWidget(shell)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        brand_copy = QVBoxLayout()
        brand_copy.setSpacing(0)
        title = QLabel("En directo")
        title.setObjectName("title")
        subtitle = QLabel("Traducción local para tu llamada de Teams")
        subtitle.setObjectName("subtitle")
        brand_copy.addWidget(title)
        brand_copy.addWidget(subtitle)
        brand_row.addLayout(brand_copy)
        brand_row.addStretch(1)
        self._theme_button = QPushButton("Oscuro")
        self._theme_button.setObjectName("themeButton")
        self._theme_button.setCheckable(True)
        self._theme_button.setFixedHeight(36)
        self._theme_button.setToolTip("Cambiar al modo oscuro")
        self._theme_button.setAccessibleName("Alternar modo claro u oscuro")
        self._theme_button.toggled.connect(self._apply_theme)
        brand_row.addWidget(self._theme_button, 0, Qt.AlignmentFlag.AlignVCenter)
        local_badge = QLabel("●  PROCESAMIENTO LOCAL")
        local_badge.setObjectName("localBadge")
        brand_row.addWidget(local_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        page.addLayout(brand_row)

        warning = QFrame()
        warning.setObjectName("blockedCard")
        warning_layout = QVBoxLayout(warning)
        warning_layout.setContentsMargins(12, 8, 12, 8)
        warning_layout.setSpacing(4)
        self._teams_status = QLabel("Teams: etiquetas acústicas experimentales")
        self._teams_status.setObjectName("blockedTitle")
        self._teams_detail = QLabel(
            "En llamadas 1 a 1 intenta usar el título de Teams; en grupos muestra etiquetas acústicas. Captura toda la salida elegida, incluidas otras aplicaciones."
        )
        self._teams_detail.setObjectName("teamsDetail")
        self._teams_detail.setWordWrap(True)
        warning_layout.addWidget(self._teams_status)
        warning_layout.addWidget(self._teams_detail)
        page.addWidget(warning)

        controls = QFrame()
        controls.setObjectName("controlsCard")
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(12, 10, 12, 10)
        controls_layout.setSpacing(8)

        controls_header = QHBoxLayout()
        controls_title = QLabel("Preparar sesión")
        controls_title.setObjectName("cardTitle")
        controls_hint = QLabel("Elige los dispositivos y el sentido de traducción")
        controls_hint.setObjectName("muted")
        self._refresh_button = QPushButton("Actualizar dispositivos")
        self._refresh_button.setObjectName("quietButton")
        self._refresh_button.setToolTip("Volver a buscar las salidas y los micrófonos disponibles")
        # Bluetooth headsets may expose their Hands-Free endpoint only during a call.
        self._refresh_button.clicked.connect(self._refresh_devices)
        controls_header.addWidget(controls_title)
        controls_header.addSpacing(8)
        controls_header.addWidget(controls_hint)
        controls_header.addStretch(1)
        controls_header.addWidget(self._refresh_button)
        controls_layout.addLayout(controls_header)

        sources_row = QHBoxLayout()
        sources_row.setSpacing(12)

        output_card = QFrame()
        output_card.setObjectName("sourceCard")
        output_group = QVBoxLayout(output_card)
        output_group.setContentsMargins(10, 8, 10, 8)
        output_group.setSpacing(4)
        output_label = QLabel("SALIDA DE AUDIO")
        output_label.setObjectName("fieldLabel")
        self._output_combo = ModernComboBox()
        self._output_combo.setMinimumWidth(160)
        self._output_combo.addItem("Selecciona la salida de audio…", None)
        self._output_combo.currentTextChanged.connect(self._output_combo.setToolTip)
        self._output_combo.setAccessibleName("Salida de audio a capturar; incluye todas las aplicaciones")
        output_note = QLabel("Capta todo lo que suena en esa salida, no solo Teams.")
        output_note.setObjectName("fieldNote")
        output_note.setWordWrap(True)
        output_group.addWidget(output_label)
        output_group.addWidget(self._output_combo)
        output_group.addWidget(output_note)

        microphone_card = QFrame()
        microphone_card.setObjectName("sourceCard")
        microphone_group = QVBoxLayout(microphone_card)
        microphone_group.setContentsMargins(10, 8, 10, 8)
        microphone_group.setSpacing(4)
        microphone_label = QLabel("MICRÓFONO LOCAL")
        microphone_label.setObjectName("fieldLabel")
        self._device_combo = ModernComboBox()
        self._device_combo.setMinimumWidth(160)
        self._device_combo.addItem("Selecciona micrófono WASAPI…", None)
        self._device_combo.currentTextChanged.connect(self._device_combo.setToolTip)
        self._user_name_input = QLineEdit()
        self._user_name_input.setPlaceholderText("Tu nombre (solo esta sesión)")
        self._user_name_input.setAccessibleName("Tu nombre para identificar el micrófono local")
        microphone_group.addWidget(microphone_label)
        microphone_group.addWidget(self._device_combo)
        microphone_group.addWidget(self._user_name_input)

        translation_card = QFrame()
        translation_card.setObjectName("sourceCard")
        translation_group = QVBoxLayout(translation_card)
        translation_group.setContentsMargins(10, 8, 10, 8)
        translation_group.setSpacing(4)
        direction_label = QLabel("IDIOMA Y DIRECCIÓN")
        direction_label.setObjectName("fieldLabel")
        self._direction_combo = ModernComboBox()
        self._direction_combo.addItem("Selecciona dirección…", None)
        self._direction_combo.currentTextChanged.connect(self._direction_combo.setToolTip)
        for direction in TranslationDirection:
            self._direction_combo.addItem(direction.display_name, direction.value)
        self._engine_label = QLabel("ASR streaming NeMo · CPU local")
        self._engine_label.setObjectName("engineLabel")
        self._engine_label.setWordWrap(True)
        translation_group.addWidget(direction_label)
        translation_group.addWidget(self._direction_combo)
        translation_group.addWidget(self._engine_label)

        sources_row.addWidget(output_card, 1)
        sources_row.addWidget(microphone_card, 1)
        sources_row.addWidget(translation_card, 1)
        controls_layout.addLayout(sources_row)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self._start_button = QPushButton("Iniciar sesión en directo")
        self._start_button.setObjectName("primaryButton")
        self._start_button.setMinimumHeight(40)
        self._stop_button = QPushButton("Detener y descartar")
        self._stop_button.setObjectName("secondaryButton")
        self._stop_button.setMinimumHeight(40)
        self._stop_button.setEnabled(False)
        self._state_label = QLabel("Inactivo")
        self._state_label.setObjectName("stateLabel")
        self._state_label.setWordWrap(True)
        self._state_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        buttons.addWidget(self._start_button)
        buttons.addWidget(self._stop_button)
        buttons.addStretch(1)
        buttons.addWidget(self._state_label)
        controls_layout.addLayout(buttons)

        audio_levels = QHBoxLayout()
        audio_levels.setSpacing(8)
        self._teams_audio_level = QLabel("Teams: sin chunk")
        self._teams_audio_level.setObjectName("teamsAudioLevel")
        self._microphone_audio_level = QLabel("Micrófono: sin chunk")
        self._microphone_audio_level.setObjectName("microphoneAudioLevel")
        for indicator in (self._teams_audio_level, self._microphone_audio_level):
            indicator.setMinimumHeight(30)
            indicator.setToolTip(
                "RMS del último bloque y decisión de envío al ASR. El nivel no detecta voz."
            )
            audio_levels.addWidget(indicator, 1)
        controls_layout.addLayout(audio_levels)

        page.addWidget(controls)
        self._start_button.clicked.connect(self._start_session)
        self._stop_button.clicked.connect(self._stop_session)

        conversation_header = QHBoxLayout()
        conversation_title = QLabel("Conversación en directo")
        conversation_title.setObjectName("sectionTitle")
        conversation_hint = QLabel("Texto original y traducción, ordenados por llegada")
        conversation_hint.setObjectName("muted")
        self._message_count = QLabel("0 mensajes")
        self._message_count.setObjectName("countBadge")
        conversation_header.addWidget(conversation_title)
        conversation_header.addSpacing(8)
        conversation_header.addWidget(conversation_hint)
        conversation_header.addStretch(1)
        conversation_header.addWidget(self._message_count)
        page.addLayout(conversation_header)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setObjectName("chatScroll")
        self._scroll.verticalScrollBar().rangeChanged.connect(
            self._on_chat_scroll_range_changed
        )
        self._chat = ConversationCanvas()
        self._chat.setObjectName("chatCanvas")
        self._chat_layout = QVBoxLayout(self._chat)
        self._chat_layout.setContentsMargins(14, 14, 14, 14)
        self._chat_layout.setSpacing(10)
        self._chat_layout.addStretch(1)
        self._chat.set_has_content(False)
        self._scroll.setWidget(self._chat)
        page.addWidget(self._scroll, 1)

        self._light_stylesheet = (
            "QMainWindow, QWidget { color: #242331; font-family: 'Segoe UI'; font-size: 10pt; }"
            "#windowBackdrop { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #eeecf8, stop:1 #f8f7fb); }"
            "#appShell { background: white; border: 1px solid #e5e2ef; border-radius: 18px; }"
            "#sidebar { background: #fbfaff; border-right: 1px solid #efedf5; border-top-left-radius: 18px; border-bottom-left-radius: 18px; }"
            "#sidebarLogo { background: #6d5bd0; color: white; border-radius: 10px; font-size: 17pt; font-weight: 750; }"
            "#sidebarBrand { color: #29273a; font-size: 15pt; font-weight: 750; }"
            "#sidebarSection { color: #777486; font-size: 7pt; font-weight: 750; letter-spacing: 0.8px; }"
            "#sidebarActiveItem { background: #eeeafd; border-radius: 8px; }"
            "#sidebarLiveIcon { color: #6d5bd0; font-size: 9pt; }"
            "#sidebarActiveText { color: #5f4bc7; font-weight: 700; }"
            "#sidebarPrivacyCard { background: #f3f1fb; border: 1px solid #eae7f5; border-radius: 9px; }"
            "#sidebarPrivacyTitle { color: #6255aa; font-size: 7pt; font-weight: 750; letter-spacing: 0.6px; }"
            "#sidebarPrivacyDetail { color: #666374; font-size: 8pt; }"
            "#page { background: white; }"
            "#title { font-size: 21pt; font-weight: 750; color: #252338; }"
            "#subtitle, #muted { color: #737382; }"
            "#localBadge { color: #5e4cba; background: #f0edff; border-radius: 10px; padding: 7px 10px; font-size: 8pt; font-weight: 750; }"
            "#sectionTitle { font-size: 15pt; font-weight: 650; color: #28273a; }"
            "#blockedCard { background: #fff9ee; border: 1px solid #f0dfc2; border-radius: 10px; }"
            "#blockedTitle { font-weight: 700; color: #855214; }"
            "#teamsDetail { color: #554b3b; }"
            "#controlsCard { background: white; border: 1px solid #e8e6ef; border-radius: 12px; }"
            "#cardTitle { font-size: 11pt; font-weight: 700; color: #302f42; }"
            "#sourceCard { background: #fcfbfe; border: 1px solid #eeecf4; border-radius: 9px; }"
            "#fieldLabel { color: #656474; font-size: 8pt; font-weight: 700; letter-spacing: 0.5px; }"
            "#fieldNote { color: #8b5a17; font-size: 8pt; }"
            "#engineLabel { color: #777684; font-size: 9pt; padding-top: 2px; }"
            "QComboBox { min-height: 34px; color: #343347; background: white; border: 1px solid #d8d6e1; border-radius: 8px; padding: 4px 36px 4px 11px; selection-color: #343347; selection-background-color: #efecff; }"
            "QComboBox:hover { border-color: #aaa4ca; }"
            "QComboBox:focus { border: 1px solid #6d5bd0; }"
            "QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; width: 32px; border: none; border-top-right-radius: 7px; border-bottom-right-radius: 7px; }"
            "QComboBox::down-arrow { image: none; width: 0px; height: 0px; }"
            "QComboBox:disabled { color: #777584; background: #f7f6f9; border-color: #e4e1ea; }"
            "QComboBox QAbstractItemView { color: #343347; background: white; border: 1px solid #e7e4ef; border-radius: 8px; padding: 4px; outline: 0; selection-color: #343347; selection-background-color: #efecff; }"
            "QComboBox QAbstractItemView::item { min-height: 30px; padding: 6px 9px; border-radius: 5px; }"
            "QComboBox QAbstractItemView::item:selected { color: #343347; background: #efecff; }"
            "QComboBox QAbstractItemView::item:hover { color: #343347; background: #f7f5ff; }"
            "QLineEdit { min-height: 34px; color: #343347; background: white; border: 1px solid #d8d6e1; border-radius: 8px; padding: 4px 11px; selection-color: white; selection-background-color: #6d5bd0; }"
            "QLineEdit:hover { border-color: #aaa4ca; }"
            "QLineEdit:focus { border: 1px solid #6d5bd0; }"
            "QPushButton { border: 1px solid #d0cfda; border-radius: 7px; padding: 8px 13px; background: white; color: #343347; }"
            "QPushButton:hover { background: #f4f3f9; border-color: #a9a8bc; }"
            "QPushButton:disabled { color: #9998a5; background: #f1f0f4; border-color: #e4e3e9; }"
            "#quietButton { color: #55548a; border-color: transparent; background: transparent; }"
            "#quietButton:hover { background: #f0eff7; }"
            "#primaryButton { background: #6d5bd0; color: white; border: 1px solid #6d5bd0; font-weight: 700; }"
            "#primaryButton:hover { background: #5b49bf; border-color: #5b49bf; }"
            "#primaryButton:disabled { background: #b9b9ce; color: white; border-color: #b9b9ce; }"
            "#secondaryButton { color: #4f4d75; }"
            "#themeButton { color: #5e4cba; background: #f6f4ff; border: 1px solid #e8e4fb; border-radius: 9px; padding: 6px 12px; font-weight: 650; }"
            "#themeButton:hover { background: #efecff; }"
            "#stateLabel { color: #4f507d; background: #efeff7; border-radius: 8px; padding: 7px 10px; font-size: 9pt; font-weight: 650; }"
            "#teamsAudioLevel, #microphoneAudioLevel { color: #676675; background: #f7f6fa; border: 1px solid #ebeaf0; border-radius: 6px; padding: 6px 9px; font-size: 8pt; }"
            "#chatScroll { border: 1px solid #e7e5ed; border-radius: 12px; background: white; }"
            "#chatCanvas { background: white; }"
            "#countBadge { color: #62617a; background: #eeedf4; border-radius: 9px; padding: 5px 9px; font-size: 9pt; }"
            "#emptyState { background: #fcfbff; border: 1px solid #eeebf7; border-radius: 12px; }"
            "#emptyIcon { color: white; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #8b79ed, stop:1 #624ec7); border-radius: 15px; font-size: 21pt; font-weight: 600; }"
            "#emptyEyebrow { color: #77768a; font-size: 8pt; font-weight: 700; letter-spacing: 0.7px; }"
            "#emptyTitle { color: #37364c; font-size: 13pt; font-weight: 700; }"
            "#emptyDetail { color: #777684; }"
            "#messageCaption { color: #777684; font-size: 8pt; font-weight: 600; }"
            "#messageSource { color: #55548a; font-size: 9pt; font-weight: 700; }"
            "#messageOriginal { color: #292838; font-size: 10.5pt; }"
            "#translationPanel { background: rgba(255, 255, 255, 150); border: none; border-radius: 6px; }"
            "#messageTranslation { color: #45445a; font-size: 10pt; }"
            "#hypothesisCard #messageTranslation { color: #7a7988; font-size: 9pt; }"
            "QScrollBar:vertical { width: 10px; background: transparent; margin: 3px; }"
            "QScrollBar::handle:vertical { background: #d8d5e2; border-radius: 5px; min-height: 28px; }"
            "QScrollBar::handle:vertical:hover { background: #b7b3c5; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; border: none; }"
        )
        self._dark_theme_overrides = (
            "QMainWindow, QWidget { color: #eeedf5; }"
            "#windowBackdrop { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #171620, stop:1 #211e2c); }"
            "#appShell { background: #201f29; border-color: #393744; }"
            "#sidebar { background: #1d1c25; border-right-color: #35333e; }"
            "#sidebarLogo { background: #8071df; color: white; }"
            "#sidebarBrand { color: #f0eef7; }"
            "#sidebarSection { color: #898697; }"
            "#sidebarActiveItem { background: #343047; }"
            "#sidebarLiveIcon, #sidebarActiveText { color: #c9c0ff; }"
            "#sidebarPrivacyCard { background: #292735; border-color: #3c394a; }"
            "#sidebarPrivacyTitle { color: #c2b8ff; }"
            "#sidebarPrivacyDetail { color: #aaa7b6; }"
            "#page { background: #191821; }"
            "#title { color: #f3f1fb; }"
            "#subtitle, #muted { color: #aaa8b8; }"
            "#localBadge { color: #c8c4f4; background: #302e42; }"
            "#sectionTitle { color: #eeedf5; }"
            "#blockedCard { background: #30291f; border-color: #665234; }"
            "#blockedTitle { color: #f0c77d; }"
            "#teamsDetail { color: #e3d7c4; }"
            "#controlsCard { background: #23222d; border-color: #393744; }"
            "#cardTitle { color: #eeedf5; }"
            "#sourceCard { background: #282732; border-color: #3b3946; }"
            "#fieldLabel { color: #b7b5c3; }"
            "#fieldNote { color: #e6bd79; }"
            "#engineLabel { color: #aaa8b7; }"
            "QComboBox { color: #eeedf5; background: #2c2b37; border-color: #494754; selection-color: #f4f2ff; selection-background-color: #45405e; }"
            "QComboBox:hover { border-color: #79768f; }"
            "QComboBox:focus { border: 1px solid #918edb; }"
            "QComboBox::drop-down { border: none; }"
            "QComboBox:disabled { color: #b7b4c2; background: #292833; border-color: #3b3946; }"
            "QComboBox QAbstractItemView { color: #eeedf5; background: #2c2b37; selection-color: #f4f2ff; selection-background-color: #45405e; border: 1px solid #494754; }"
            "QComboBox QAbstractItemView::item:selected { color: #f4f2ff; background: #45405e; }"
            "QComboBox QAbstractItemView::item:hover { color: #f4f2ff; background: #383549; }"
            "QComboBox QAbstractItemView::item:selected:hover { color: #f4f2ff; background: #45405e; }"
            "QLineEdit { color: #eeedf5; background: #2c2b37; border-color: #494754; selection-color: #f4f2ff; selection-background-color: #4c496c; }"
            "QLineEdit:hover { border-color: #79768f; }"
            "QLineEdit:focus { border: 1px solid #918edb; }"
            "QPushButton { color: #e8e6f1; background: #2c2b37; border-color: #494754; }"
            "QPushButton:hover { background: #383744; border-color: #686579; }"
            "QPushButton:disabled { color: #858391; background: #292833; border-color: #3b3946; }"
            "#quietButton { color: #c7c3f1; background: transparent; border-color: transparent; }"
            "#quietButton:hover { background: #302e40; }"
            "#primaryButton { color: white; background: #7774c8; border-color: #7774c8; }"
            "#primaryButton:hover { background: #8986d7; border-color: #8986d7; }"
            "#primaryButton:disabled { color: #cac8d9; background: #4c4a64; border-color: #4c4a64; }"
            "#secondaryButton { color: #dedbf4; }"
            "#themeButton { color: #eceafa; background: #302e40; border-color: #48465c; }"
            "#themeButton:hover { background: #3b394e; }"
            "#stateLabel { color: #d1cef4; background: #302e43; }"
            "#teamsAudioLevel, #microphoneAudioLevel { color: #c0becb; background: #292833; border-color: #3c3a47; }"
            "#chatScroll { background: #201f29; border-color: #393744; }"
            "#chatCanvas { background: #201f29; }"
            "#countBadge { color: #cbc8df; background: #302f3b; }"
            "#emptyState { background: #25242f; border-color: #3a3947; }"
            "#emptyIcon { color: white; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #8172dc, stop:1 #5b4ab5); }"
            "#emptyEyebrow { color: #a7a4bb; }"
            "#emptyTitle { color: #e8e6f1; }"
            "#emptyDetail { color: #aaa8b7; }"
            "#messageCaption { color: #aaa8b7; }"
            "#messageSource { color: #d1cef4; }"
            "#messageOriginal { color: #f0eef7; }"
            "#translationPanel { background: rgba(22, 21, 29, 115); }"
            "#messageTranslation { color: #dfddeb; }"
            "#hypothesisCard #messageTranslation { color: #b8b6c5; }"
            "QScrollBar:vertical { width: 10px; background: transparent; margin: 3px; }"
            "QScrollBar::handle:vertical { background: #494754; border-radius: 5px; min-height: 28px; }"
            "QScrollBar::handle:vertical:hover { background: #666377; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
        )
        self.setStyleSheet(self._light_stylesheet)

    def _apply_theme(self, dark_mode: bool) -> None:
        self._dark_mode = dark_mode
        self._theme_button.setText("Claro" if dark_mode else "Oscuro")
        next_mode = "claro" if dark_mode else "oscuro"
        self._theme_button.setToolTip(f"Cambiar al modo {next_mode}")
        self._theme_button.setAccessibleName(f"Cambiar al modo {next_mode}")
        self.setStyleSheet(
            self._light_stylesheet
            + (self._dark_theme_overrides if dark_mode else "")
        )
        for combo in (self._output_combo, self._device_combo, self._direction_combo):
            combo.set_dark_mode(dark_mode)

        palette = _SPEAKER_CARD_COLORS_DARK if dark_mode else _SPEAKER_CARD_COLORS_LIGHT
        self._speaker_colors = {
            speaker: palette[index % len(palette)]
            for index, speaker in enumerate(self._speaker_colors)
        }
        for index in range(self._chat_layout.count() - 1):
            widget = self._chat_layout.itemAt(index).widget()
            if isinstance(widget, MessageCard):
                color = self._speaker_colors.get(widget.speaker_label, palette[0])
                widget.set_theme(color, dark_mode)
            elif isinstance(widget, HypothesisCard):
                color = self._speaker_colors.get(widget.color_key, palette[0])
                widget.set_theme(color, dark_mode)

    def _prefill_local_name(self) -> None:
        # The Windows account name labels the microphone; the field stays editable.
        if self._user_name_input.text().strip():
            return
        try:
            name = local_display_name()
        except Exception:
            name = None
        if name:
            self._user_name_input.setText(name)

    def _set_device_controls_enabled(self, enabled: bool) -> None:
        # The capture devices are fixed for a running session.
        for widget in (self._device_combo, self._output_combo, self._refresh_button):
            widget.setEnabled(enabled)

    def _refresh_devices(self) -> None:
        selected_output = self._output_combo.currentText()
        selected_microphone = self._device_combo.currentText()
        for combo in (self._output_combo, self._device_combo):
            while combo.count() > 1:
                combo.removeItem(1)
        self._load_devices(prefer_default_output=False)
        for combo, text in (
            (self._output_combo, selected_output),
            (self._device_combo, selected_microphone),
        ):
            index = combo.findText(text)
            if index > 0:
                combo.setCurrentIndex(index)

    def _load_devices(self, prefer_default_output: bool = True) -> None:
        try:
            self._outputs = list_wasapi_outputs()
        except Exception:
            self._outputs = []
            self._state_label.setText("No se pudieron enumerar las salidas de audio")
        for output in self._outputs:
            self._output_combo.addItem(output.name, output.index)
            if output.is_default and prefer_default_output:
                self._output_combo.setCurrentIndex(self._output_combo.count() - 1)
        try:
            self._devices = list_wasapi_microphones()
        except Exception:
            self._state_label.setText("No se pudieron enumerar entradas WASAPI")
            return
        for device in self._devices:
            self._device_combo.addItem(device.name, device.index)
        if not self._devices:
            self._device_combo.addItem("No hay micrófonos WASAPI disponibles", None)

    def _start_session(self) -> None:
        device_index = self._device_combo.currentData()
        direction_value = self._direction_combo.currentData()
        if device_index is None or direction_value is None:
            self._state_label.setText("Elige micrófono y dirección de traducción")
            return
        local_user_name = self._user_name_input.text().strip()
        if not local_user_name:
            self._state_label.setText("Escribe tu nombre para etiquetar el micrófono")
            return
        device = next((item for item in self._devices if item.index == device_index), None)
        if device is None:
            self._state_label.setText("El micrófono seleccionado ya no está disponible")
            return
        output_index = self._output_combo.currentData()
        output = next((item for item in self._outputs if item.index == output_index), None)
        if output is None:
            self._state_label.setText("Elige la salida de audio a capturar")
            return

        self._clear_messages()
        self._reset_audio_levels()
        self._teams_signal_reported = False
        self._degraded_sources.clear()
        self._behind_sources.clear()
        self._terminal_message = None
        self._active_local_user_name = local_user_name
        self._teams_status.setText("Teams: etiquetas acústicas experimentales")
        self._teams_detail.setText(
            "En 1 a 1 intenta usar el título de Teams; en grupos muestra etiquetas acústicas. La salida elegida incluye otras aplicaciones."
        )
        self._session = LiveMicrophoneSession(
            device=device,
            direction=TranslationDirection(direction_value),
            models_dir=self._models_dir,
            local_user_name=local_user_name,
            model_preloader=self._model_preloader,
            output_device=output,
            remote_participant_name=CachedCallParticipant(),
        )
        self._session.start()
        self._user_name_input.setEnabled(False)
        self._set_device_controls_enabled(False)
        self._start_button.setEnabled(False)
        self._stop_button.setEnabled(True)
        self._state_label.setText("Preparando ASR y traducción locales")

    def _stop_session(self) -> None:
        if self._session is not None:
            self._session.stop_and_discard()
        self._clear_messages()
        self._reset_audio_levels()
        self._active_local_user_name = ""
        self._user_name_input.clear()
        self._user_name_input.setEnabled(True)
        self._start_button.setEnabled(False)
        self._stop_button.setEnabled(False)
        self._state_label.setText("Deteniendo; descartando audio y mensajes temporales…")

    def _show_backlog_state(self) -> None:
        # Loss warnings (degraded sources) take precedence over delay warnings.
        if self._degraded_sources:
            return
        if not self._behind_sources:
            self._state_label.setText("Transcripción y traducción locales al día")
            return
        origin = (
            "Teams" if AudioSource.TEAMS in self._behind_sources else "El micrófono"
        )
        self._state_label.setText(
            f"{origin} va con retraso; procesando audio acumulado sin descartarlo"
        )

    def _show_preload_status(self) -> None:
        status = self._model_preloader.status if self._model_preloader is not None else None
        if status is None or status == self._shown_preload_status:
            return
        self._shown_preload_status = status
        if self._session is not None:
            return
        self._state_label.setText(
            {
                "loading": "Preparando y calentando ASR y traducción locales…",
                "ready": "Modelos locales listos; pulsa Iniciar",
                "missing": "Falta runtime NeMo, modelo ASR o modelos de traducción; consulta el README",
                "failed": "No se pudieron cargar los modelos locales",
            }[status]
        )

    def _poll_events(self) -> None:
        self._show_preload_status()
        if self._session is None:
            return
        while True:
            try:
                event: SessionEvent = self._session.events.get_nowait()
            except queue.Empty:
                break
            if event.kind == "loading_models":
                self._state_label.setText("Cargando ASR NeMo y traducción local…")
            elif event.kind == "waiting_for_audio":
                self._state_label.setText("Iniciando micrófono y captura de la salida de audio…")
            elif event.kind == "capturing_microphone":
                if not self._teams_signal_reported:
                    self._state_label.setText("Micrófono activo; esperando voz de Teams")
            elif event.kind == "capturing_teams":
                self._teams_status.setText("Teams: captura de la salida activa (todas las aplicaciones)")
                if not self._teams_signal_reported:
                    self._state_label.setText("Esperando voz de Teams")
            elif (
                event.kind == "audio_level"
                and event.source is not None
                and event.signal_rms is not None
                and event.asr_submitted is not None
            ):
                self._set_audio_level(event.source, event.signal_rms, event.asr_submitted)
            elif event.kind == "teams_signal_below_asr_gate":
                self._teams_signal_reported = True
                if AudioSource.TEAMS not in self._degraded_sources:
                    self._teams_status.setText("Teams: muestras por debajo del gate ASR")
                    self._teams_detail.setText(
                        "Babel recibe muestras de la salida capturada, pero quedan por debajo del nivel RMS y no pasan al ASR. Esto no confirma si contienen voz inteligible. Puede incluir sonido de otras aplicaciones."
                    )
                    self._state_label.setText(
                        "Muestras de Teams bajo el gate; no se envian a ASR"
                    )
            elif event.kind == "teams_signal_at_asr_gate":
                self._teams_signal_reported = True
                if AudioSource.TEAMS not in self._degraded_sources:
                    self._teams_status.setText("Teams: bloques por encima del gate ASR")
                    self._teams_detail.setText(
                        "Los bloques de Teams alcanzan el nivel RMS configurado y se envian al ASR local. El nivel no confirma voz ni una transcripcion. Las etiquetas acusticas no son nombres reales. Puede incluir sonido de otras aplicaciones."
                    )
                    self._state_label.setText("Bloques de Teams enviados al ASR local")
            elif event.kind == "hypothesis" and event.source is not None and event.hypothesis_text:
                self._upsert_hypothesis(event.source, event.hypothesis_text, event.utterance_id)
                if not self._degraded_sources and not self._behind_sources:
                    origin = "Teams" if event.source is AudioSource.TEAMS else "micrófono"
                    self._state_label.setText(f"Transcribiendo {origin}; texto provisional")
            elif (
                event.kind == "hypothesis_translation"
                and event.source is not None
                and event.translated_text
            ):
                card = self._hypothesis_cards.get(event.source)
                if card is not None and card.utterance_id == event.utterance_id:
                    card.set_translation(event.translated_text)
            elif event.kind == "remote_participant":
                self._remote_participant = event.participant_name
                remote_card = self._hypothesis_cards.get(AudioSource.TEAMS)
                if remote_card is not None:
                    remote_card.set_author(event.participant_name or "Audio de Teams")
                self._teams_status.setText(
                    f"Teams: llamada 1 a 1 con {event.participant_name} (título de la ventana de Teams)"
                    if event.participant_name
                    else "Teams: sin llamada 1 a 1 detectada; etiquetas acústicas experimentales"
                )
            elif event.kind == "audio_backlog" and event.source is not None:
                self._behind_sources.add(event.source)
                self._show_backlog_state()
            elif event.kind == "audio_backlog_cleared" and event.source is not None:
                self._behind_sources.discard(event.source)
                self._show_backlog_state()
            elif event.kind == "hypothesis_clear" and event.source is not None:
                self._remove_hypothesis(event.source, event.utterance_id)
            elif event.kind == "teams_capture_error":
                self._teams_status.setText("Teams: error al capturar la salida de audio")
                self._teams_detail.setText(
                    "No se pudo captar el audio de salida. Revisa que el dispositivo elegido siga conectado."
                )
                operation = {
                    "unsupported_platform": "usar process-loopback en este sistema",
                    "initialize_com": "inicializar COM de Windows",
                    "select_teams_process": "encontrar el proceso de Teams",
                    "activate_process_loopback": "activar process-loopback de Teams",
                    "initialize_audio_client": "configurar el cliente de audio",
                    "get_capture_service": "abrir el servicio de captura",
                    "start_capture": "iniciar la captura de Teams",
                    "read_packet_size": "leer paquetes de audio de Teams",
                    "read_audio": "leer audio capturado de Teams",
                    "release_audio_buffer": "liberar un paquete de audio de Teams",
                    "find_output_loopback": "encontrar la captura de la salida de audio para Teams",
                    "open_output_loopback": "abrir la captura de la salida de audio para Teams",
                }.get(event.failure_stage, "capturar el audio de Teams")
                code = (
                    f" (código 0x{event.failure_code:08X})"
                    if event.failure_code is not None
                    else ""
                )
                self._terminal_message = (
                    f"No se pudo {operation}{code}; sesión detenida. "
                    "Revisa la salida de audio elegida."
                )
            elif event.kind == "models_missing":
                self._terminal_message = (
                    "Falta runtime NeMo, modelo ASR o modelos de traducción; consulta el README"
                )
            elif event.kind == "capture_error":
                self._terminal_message = "Error al capturar el micrófono WASAPI"
            elif event.kind == "asr_error" and event.source is None:
                # Raised while loading models, before any source is processed.
                self._terminal_message = "Error al cargar los modelos locales; sesión detenida"
            elif event.kind == "asr_error":
                source = "Teams" if event.source is AudioSource.TEAMS else "micrófono"
                stage_message = {
                    "initialize": f"inicializar el ASR NeMo local para {source}",
                    "reinitialize": f"reiniciar el stream ASR de {source}",
                    "prepare_audio": f"preparar el audio de {source}",
                    "recognize": f"reconocer el audio de {source} con el ASR NeMo local",
                }.get(event.failure_stage, f"ejecutar el ASR local de {source}")
                if event.source is AudioSource.TEAMS:
                    self._teams_status.setText("Teams: error de ASR")
                self._terminal_message = f"Error al {stage_message}; sesión detenida"
            elif event.kind == "translation_error":
                self._terminal_message = "Error al cargar o ejecutar la traducción local"
            elif event.kind == "audio_queue_overrun":
                source = "de Teams" if event.source is AudioSource.TEAMS else "del micrófono"
                if event.source is not None:
                    self._degraded_sources.add(event.source)
                self._state_label.setText(
                    f"Audio {source} retrasado; pueden faltar algunas frases"
                )
                if event.source is AudioSource.TEAMS:
                    self._teams_status.setText("Teams: retraso por carga; captura activa")
                    self._teams_detail.setText(
                        "Para mantener la sesión al día, Babel descartó audio antiguo de la cola. "
                        "Puede faltar parte de una frase; el audio reciente continúa procesándose."
                    )
            elif event.kind == "stopped":
                self._session = None
                self._reset_audio_levels()
                self._user_name_input.clear()
                self._user_name_input.setEnabled(True)
                self._prefill_local_name()
                self._remote_participant = None
                self._set_device_controls_enabled(True)
                self._start_button.setEnabled(True)
                self._stop_button.setEnabled(False)
                self._active_local_user_name = ""
                self._clear_messages()
                if self._terminal_message:
                    self._teams_status.setText("Teams: sesión detenida")
                else:
                    self._teams_status.setText("Teams: sesión detenida; datos descartados")
                self._state_label.setText(
                    self._terminal_message or "Detenida; datos temporales descartados"
                )
                return
            elif event.kind == "message" and event.message is not None:
                self._remove_hypothesis(event.message.source, event.utterance_id)
                self._add_message(event.message)
                if (
                    event.message.source is AudioSource.TEAMS
                    and event.message.source not in self._degraded_sources
                ):
                    # Keep visible where the remote name comes from.
                    self._teams_status.setText(
                        f"Teams: llamada 1 a 1 con {self._remote_participant} "
                        "(título de la ventana de Teams); transcripción activa"
                        if self._remote_participant
                        else "Teams: transcripción y traducción locales activas"
                    )
                    if not self._degraded_sources and not self._behind_sources:
                        self._state_label.setText("Transcripción y traducción locales activas")

    def _add_message(self, message: TranscriptMessage) -> None:
        label = message.author_label
        color = self._color_for_speaker(label)
        card = MessageCard(message, color)
        insert_at = self._chat_layout.count() - 1
        for index in range(self._chat_layout.count() - 1):
            widget = self._chat_layout.itemAt(index).widget()
            if widget is None:
                continue
            # Provisional cards always stay below confirmed messages.
            if widget.objectName() == "hypothesisCard" or (
                widget.objectName() == "messageCard" and widget.timestamp > message.timestamp
            ):
                insert_at = index
                break
        self._chat_layout.insertWidget(insert_at, card)
        self._confirmed_message_count += 1
        self._message_count.setText(f"{self._confirmed_message_count} mensajes")
        self._sync_empty_state()
        self._request_scroll_to_latest()

    def _upsert_hypothesis(
        self, source: AudioSource, text: str, utterance_id: int | None = None
    ) -> None:
        card = self._hypothesis_cards.get(source)
        if card is None:
            if source is AudioSource.LOCAL_MICROPHONE:
                author = color_key = self._active_local_user_name
            else:
                author = self._remote_participant or "Audio de Teams"
                # Same colour as that person's confirmed messages.
                color_key = self._remote_participant or "Teams"
            card = HypothesisCard(
                source,
                author,
                text,
                self._color_for_speaker(color_key),
                utterance_id,
                color_key=color_key,
            )
            self._hypothesis_cards[source] = card
            self._chat_layout.insertWidget(self._chat_layout.count() - 1, card)
        else:
            if card.utterance_id != utterance_id:
                card.set_translation(None)  # a new emission must not show the previous translation
            card.set_text(text)
            card.utterance_id = utterance_id
        self._sync_empty_state()
        self._request_scroll_to_latest()

    def _remove_hypothesis(self, source: AudioSource, utterance_id: int | None = None) -> None:
        card = self._hypothesis_cards.get(source)
        if card is None:
            return
        # Translation finishes after recognition moves on: keep the next emission's card.
        if utterance_id is not None and card.utterance_id is not None and card.utterance_id != utterance_id:
            return
        del self._hypothesis_cards[source]
        self._chat_layout.removeWidget(card)
        card.deleteLater()
        self._sync_empty_state()

    def _sync_empty_state(self) -> None:
        self._chat.set_has_content(
            self._confirmed_message_count > 0 or bool(self._hypothesis_cards)
        )

    def _scroll_to_latest(self) -> None:
        scrollbar = self._scroll.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _request_scroll_to_latest(self) -> None:
        self._pending_scroll_to_latest = True
        self._scroll_to_latest()
        QTimer.singleShot(40, self._flush_pending_scroll_to_latest)

    def _on_chat_scroll_range_changed(self, minimum: int, maximum: int) -> None:
        if self._pending_scroll_to_latest:
            self._scroll.verticalScrollBar().setValue(maximum)
            self._pending_scroll_to_latest = False

    def _flush_pending_scroll_to_latest(self) -> None:
        if self._pending_scroll_to_latest:
            self._scroll_to_latest()
            self._pending_scroll_to_latest = False

    def _color_for_speaker(self, label: str) -> str:
        color = self._speaker_colors.get(label)
        if color is None:
            palette = (
                _SPEAKER_CARD_COLORS_DARK
                if self._dark_mode
                else _SPEAKER_CARD_COLORS_LIGHT
            )
            color = palette[len(self._speaker_colors) % len(palette)]
            self._speaker_colors[label] = color
        return color

    def _clear_messages(self) -> None:
        while self._chat_layout.count() > 1:
            item = self._chat_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._message_count.setText("0 mensajes")
        self._confirmed_message_count = 0
        self._speaker_colors.clear()
        self._hypothesis_cards.clear()
        self._sync_empty_state()

    def _set_audio_level(self, source: AudioSource, rms: float, asr_submitted: bool) -> None:
        indicator = (
            self._teams_audio_level
            if source is AudioSource.TEAMS
            else self._microphone_audio_level
        )
        gate_state = "sobre gate" if rms >= MIN_VOICE_RMS else "bajo gate"
        disposition = "enviado al ASR" if asr_submitted else "omitido por gate"
        if asr_submitted and rms < MIN_VOICE_RMS:
            disposition += " (endpointing)"
        prefix = "Teams" if source is AudioSource.TEAMS else "Micrófono"
        indicator.setText(f"{prefix}: RMS {rms:.6f} · {gate_state} · {disposition}")

    def _reset_audio_levels(self) -> None:
        self._teams_audio_level.setText("Teams: sin chunk")
        self._microphone_audio_level.setText("Micrófono: sin chunk")

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        self._poll_timer.stop()
        session_stopped = True
        if self._session is not None:
            session = self._session
            session.stop_and_discard()
            session_stopped = session.wait_until_stopped(timeout=2)
            self._session = None
        if self._model_preloader is not None and session_stopped:
            # A session still unwinding may be using the shared models; the process exit frees them.
            self._model_preloader.close()
        self._user_name_input.clear()
        self._clear_messages()
        self._reset_audio_levels()
        super().closeEvent(event)


def run_app(models_dir: Path) -> None:
    application = QApplication.instance() or QApplication([])
    model_preloader = ModelPreloader(models_dir)
    model_preloader.start()
    window = MainWindow(models_dir, model_preloader=model_preloader)
    window.show()
    application.exec()
