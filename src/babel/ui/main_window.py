from __future__ import annotations

from pathlib import Path
import queue

from PySide6.QtCore import QTimer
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

from babel.adapters.audio.windows.wasapi_microphone import InputDevice, list_wasapi_microphones
from babel.application.live_microphone import (
    MIN_VOICE_RMS,
    LiveMicrophoneSession,
    SessionEvent,
)
from babel.domain.types import AudioSource, TranscriptMessage, TranslationDirection


_SPEAKER_CARD_COLORS = ("#edf5f8", "#f1eafa", "#eaf4e6", "#fff1df", "#f9e9eb", "#e8edfa")


class MessageCard(QFrame):
    def __init__(self, message: TranscriptMessage, background_color: str) -> None:
        super().__init__()
        self.timestamp = message.timestamp
        self.setObjectName("messageCard")
        self.setStyleSheet(
            f"QFrame#messageCard {{ background: {background_color}; "
            "border: 1px solid #d4e7ed; border-radius: 10px; }"
        )
        layout = QVBoxLayout(self)
        source = "Micrófono" if message.source is AudioSource.LOCAL_MICROPHONE else "Teams"
        header = QLabel(f"{message.author_label} · {source} · {message.timestamp.strftime('%H:%M:%S')}")
        header.setObjectName("messageSource")
        original = QLabel(message.original_text)
        original.setWordWrap(True)
        original.setObjectName("messageOriginal")
        translated = QLabel(message.translated_text)
        translated.setWordWrap(True)
        translated.setObjectName("messageTranslation")
        layout.addWidget(header)
        layout.addWidget(original)
        layout.addWidget(translated)


class HypothesisCard(QFrame):
    def __init__(self, source: AudioSource, author: str, text: str, background_color: str) -> None:
        super().__init__()
        self.setObjectName("hypothesisCard")
        self.setStyleSheet(
            f"QFrame#hypothesisCard {{ background: {background_color}; "
            "border: 1px dashed #91a8b6; border-radius: 10px; }"
        )
        layout = QVBoxLayout(self)
        origin = "Micrófono" if source is AudioSource.LOCAL_MICROPHONE else "Teams"
        self._header = QLabel(f"{author} · {origin} · provisional")
        self._header.setObjectName("messageSource")
        self._text = QLabel(text)
        self._text.setWordWrap(True)
        self._text.setObjectName("messageOriginal")
        self._note = QLabel("Transcripción provisional; todavía no traducida")
        self._note.setObjectName("messageTranslation")
        layout.addWidget(self._header)
        layout.addWidget(self._text)
        layout.addWidget(self._note)

    def set_text(self, text: str) -> None:
        self._text.setText(text)


class MainWindow(QMainWindow):
    def __init__(self, models_dir: Path) -> None:
        super().__init__()
        self._models_dir = models_dir
        self._devices: list[InputDevice] = []
        self._session: LiveMicrophoneSession | None = None
        self._teams_signal_reported = False
        self._degraded_sources: set[AudioSource] = set()
        self._speaker_colors: dict[str, str] = {}
        self._hypothesis_cards: dict[AudioSource, HypothesisCard] = {}
        self._confirmed_message_count = 0
        self._active_local_user_name = ""
        self._terminal_message: str | None = None
        self.setWindowTitle("Babel")
        self.resize(940, 720)
        self.setMinimumSize(780, 600)
        self._build_ui()
        self._load_devices()

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_events)
        self._poll_timer.start(80)

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        page = QVBoxLayout(root)
        page.setContentsMargins(28, 24, 28, 24)
        page.setSpacing(16)

        title = QLabel("Babel")
        title.setObjectName("title")
        subtitle = QLabel("Transcripción y traducción local en directo")
        subtitle.setObjectName("subtitle")
        page.addWidget(title)
        page.addWidget(subtitle)

        warning = QFrame()
        warning.setObjectName("blockedCard")
        warning_layout = QVBoxLayout(warning)
        self._teams_status = QLabel("Teams: etiquetas acústicas experimentales")
        self._teams_status.setObjectName("blockedTitle")
        self._teams_detail = QLabel(
            "Babel no ha encontrado una vía local soportada para asociar cada voz con el nombre real de Teams. Las voces remotas se etiquetan de forma acústica y experimental como «Participante N» o «Voz sin clasificar»; esas etiquetas no son identidades reales. El micrófono usa el nombre que escribas. No se captura la salida global del ordenador."
        )
        self._teams_detail.setWordWrap(True)
        warning_layout.addWidget(self._teams_status)
        warning_layout.addWidget(self._teams_detail)
        page.addWidget(warning)

        controls = QFrame()
        controls.setObjectName("controlsCard")
        controls_layout = QVBoxLayout(controls)
        controls_layout.setSpacing(10)
        first_row = QHBoxLayout()
        self._device_combo = QComboBox()
        self._device_combo.setMinimumWidth(250)
        self._device_combo.addItem("Selecciona micrófono WASAPI…", None)
        self._user_name_input = QLineEdit()
        self._user_name_input.setPlaceholderText("Tu nombre (solo esta sesión)")
        self._user_name_input.setAccessibleName("Tu nombre para identificar el micrófono local")
        first_row.addWidget(self._device_combo, 1)
        first_row.addWidget(self._user_name_input, 1)
        controls_layout.addLayout(first_row)

        second_row = QHBoxLayout()
        self._direction_combo = QComboBox()
        self._direction_combo.addItem("Selecciona dirección…", None)
        for direction in TranslationDirection:
            self._direction_combo.addItem(direction.display_name, direction.value)
        self._engine_label = QLabel("ASR streaming NeMo · CPU local")
        self._engine_label.setObjectName("muted")
        second_row.addWidget(self._direction_combo, 1)
        second_row.addWidget(self._engine_label, 1)
        controls_layout.addLayout(second_row)

        buttons = QHBoxLayout()
        self._start_button = QPushButton("Iniciar sesión en directo")
        self._start_button.setObjectName("primaryButton")
        self._stop_button = QPushButton("Detener y descartar")
        self._stop_button.setEnabled(False)
        self._state_label = QLabel("Inactivo")
        self._state_label.setObjectName("stateLabel")
        buttons.addWidget(self._start_button)
        buttons.addWidget(self._stop_button)
        buttons.addStretch(1)
        buttons.addWidget(self._state_label)
        controls_layout.addLayout(buttons)

        audio_levels = QHBoxLayout()
        self._teams_audio_level = QLabel("Teams: sin chunk")
        self._teams_audio_level.setObjectName("teamsAudioLevel")
        self._microphone_audio_level = QLabel("Micrófono: sin chunk")
        self._microphone_audio_level.setObjectName("microphoneAudioLevel")
        for indicator in (self._teams_audio_level, self._microphone_audio_level):
            indicator.setStyleSheet("color: #526778; font-size: 9pt;")
            indicator.setToolTip(
                "RMS del último bloque y decisión de envío al ASR. El nivel no detecta voz."
            )
            audio_levels.addWidget(indicator, 1)
        controls_layout.addLayout(audio_levels)
        page.addWidget(controls)

        self._start_button.clicked.connect(self._start_session)
        self._stop_button.clicked.connect(self._stop_session)

        section_header = QHBoxLayout()
        section_title = QLabel("Sesión en directo")
        section_title.setObjectName("sectionTitle")
        self._message_count = QLabel("0 mensajes")
        self._message_count.setObjectName("muted")
        section_header.addWidget(section_title)
        section_header.addStretch(1)
        section_header.addWidget(self._message_count)
        page.addLayout(section_header)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setObjectName("chatScroll")
        self._chat = QWidget()
        self._chat_layout = QVBoxLayout(self._chat)
        self._chat_layout.setContentsMargins(12, 12, 12, 12)
        self._chat_layout.setSpacing(10)
        self._chat_layout.addStretch(1)
        self._scroll.setWidget(self._chat)
        page.addWidget(self._scroll, 1)

        self.setStyleSheet(
            "QMainWindow, QWidget { background: #f4f7fa; color: #182430; font-family: 'Segoe UI'; font-size: 10pt; }"
            "#title { font-size: 25pt; font-weight: 700; color: #16324f; }"
            "#subtitle, #muted { color: #66798a; }"
            "#sectionTitle { font-size: 15pt; font-weight: 650; }"
            "#blockedCard { background: #fff5e8; border: 1px solid #f1c98d; border-radius: 12px; }"
            "#blockedTitle { font-weight: 700; color: #8b4b00; }"
            "#controlsCard { background: white; border: 1px solid #dfe7ee; border-radius: 12px; }"
            "QComboBox { background: white; border: 1px solid #bac8d5; border-radius: 7px; padding: 8px; }"
            "QLineEdit { background: white; border: 1px solid #bac8d5; border-radius: 7px; padding: 8px; }"
            "QPushButton { border: 1px solid #bac8d5; border-radius: 7px; padding: 9px 14px; background: white; }"
            "QPushButton:disabled { color: #91a0ad; background: #eef2f5; }"
            "#primaryButton { background: #155e75; color: white; border: none; font-weight: 650; }"
            "#primaryButton:disabled { background: #aec0c7; color: white; }"
            "#stateLabel { color: #155e75; font-weight: 650; }"
            "#chatScroll { border: 1px solid #dfe7ee; border-radius: 12px; background: white; }"
            "#messageCard { background: #edf5f8; border: 1px solid #d4e7ed; border-radius: 10px; }"
            "#hypothesisCard { background: #f4f7fa; border: 1px dashed #91a8b6; border-radius: 10px; }"
            "#messageSource { color: #155e75; font-size: 9pt; font-weight: 700; }"
            "#messageOriginal { font-size: 11pt; }"
            "#messageTranslation { color: #526778; }"
        )

    def _load_devices(self) -> None:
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

        self._clear_messages()
        self._reset_audio_levels()
        self._teams_signal_reported = False
        self._degraded_sources.clear()
        self._terminal_message = None
        self._active_local_user_name = local_user_name
        self._teams_status.setText("Teams: etiquetas acústicas experimentales")
        self._teams_detail.setText(
            "Los mensajes remotos usarán etiquetas acústicas pseudónimas, no nombres reales de Teams. Babel intenta mantenerlas estables durante la sesión, pero puede confundir voces. El micrófono llevará el nombre escrito. No se usa la salida global del ordenador."
        )
        self._session = LiveMicrophoneSession(
            device=device,
            direction=TranslationDirection(direction_value),
            models_dir=self._models_dir,
            local_user_name=local_user_name,
        )
        self._session.start()
        self._user_name_input.setEnabled(False)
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

    def _poll_events(self) -> None:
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
                self._state_label.setText("Iniciando micrófono y captura aislada de Teams…")
            elif event.kind == "capturing_microphone":
                if not self._teams_signal_reported:
                    self._state_label.setText("Micrófono activo; esperando voz de Teams")
            elif event.kind == "capturing_teams":
                self._teams_status.setText("Teams: process-loopback activo; etiquetas locales")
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
                        "Babel recibe muestras del proceso de Teams, pero quedan por debajo del nivel RMS y no pasan al ASR. Esto no confirma si contienen voz inteligible. No se captura audio de otras aplicaciones."
                    )
                    self._state_label.setText(
                        "Muestras de Teams bajo el gate; no se envian a ASR"
                    )
            elif event.kind == "teams_signal_at_asr_gate":
                self._teams_signal_reported = True
                if AudioSource.TEAMS not in self._degraded_sources:
                    self._teams_status.setText("Teams: bloques por encima del gate ASR")
                    self._teams_detail.setText(
                        "Los bloques de Teams alcanzan el nivel RMS configurado y se envian al ASR local. El nivel no confirma voz ni una transcripcion. Las etiquetas acusticas no son nombres reales. No se captura audio de otras aplicaciones."
                    )
                    self._state_label.setText("Bloques de Teams enviados al ASR local")
            elif event.kind == "hypothesis" and event.source is not None and event.hypothesis_text:
                self._upsert_hypothesis(event.source, event.hypothesis_text)
                if not self._degraded_sources:
                    origin = "Teams" if event.source is AudioSource.TEAMS else "micrófono"
                    self._state_label.setText(f"Transcribiendo {origin}; texto provisional")
            elif event.kind == "hypothesis_clear" and event.source is not None:
                self._remove_hypothesis(event.source)
            elif event.kind == "teams_capture_error":
                self._teams_status.setText("Teams: error en process-loopback")
                self._teams_detail.setText(
                    "No se pudo captar audio del proceso de Teams. Babel no cambia a la salida global del ordenador."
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
                }.get(event.failure_stage, "capturar audio del proceso Teams")
                code = (
                    f" (código 0x{event.failure_code:08X})"
                    if event.failure_code is not None
                    else ""
                )
                self._terminal_message = (
                    f"No se pudo {operation}{code}; sesión detenida. "
                    "No se captura la salida global del ordenador."
                )
            elif event.kind == "models_missing":
                self._terminal_message = (
                    "Falta runtime NeMo, modelo ASR o modelos de traducción; consulta el README"
                )
            elif event.kind == "capture_error":
                self._terminal_message = "Error al capturar el micrófono WASAPI"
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
                source = "Teams" if event.source is AudioSource.TEAMS else "el micrófono"
                if event.source is not None:
                    self._degraded_sources.add(event.source)
                self._state_label.setText(
                    f"Audio de {source} retrasado; pueden faltar algunas frases"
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
                self._remove_hypothesis(event.message.source)
                self._add_message(event.message)
                if (
                    event.message.source is AudioSource.TEAMS
                    and event.message.source not in self._degraded_sources
                ):
                    self._teams_status.setText("Teams: transcripción y traducción locales activas")
                    if not self._degraded_sources:
                        self._state_label.setText("Transcripción y traducción locales activas")

    def _add_message(self, message: TranscriptMessage) -> None:
        label = message.author_label
        color = self._color_for_speaker(label)
        card = MessageCard(message, color)
        insert_at = self._chat_layout.count() - 1
        for index in range(self._chat_layout.count() - 1):
            widget = self._chat_layout.itemAt(index).widget()
            if (
                widget is not None
                and widget.objectName() == "messageCard"
                and widget.timestamp > message.timestamp
            ):
                insert_at = index
                break
        self._chat_layout.insertWidget(insert_at, card)
        self._confirmed_message_count += 1
        self._message_count.setText(f"{self._confirmed_message_count} mensajes")
        self._scroll.verticalScrollBar().setValue(self._scroll.verticalScrollBar().maximum())

    def _upsert_hypothesis(self, source: AudioSource, text: str) -> None:
        card = self._hypothesis_cards.get(source)
        if card is None:
            author = (
                self._active_local_user_name
                if source is AudioSource.LOCAL_MICROPHONE
                else "Audio de Teams"
            )
            color_key = author if source is AudioSource.LOCAL_MICROPHONE else "Teams"
            card = HypothesisCard(source, author, text, self._color_for_speaker(color_key))
            self._hypothesis_cards[source] = card
            self._chat_layout.insertWidget(self._chat_layout.count() - 1, card)
        else:
            card.set_text(text)
        self._scroll.verticalScrollBar().setValue(self._scroll.verticalScrollBar().maximum())

    def _remove_hypothesis(self, source: AudioSource) -> None:
        card = self._hypothesis_cards.pop(source, None)
        if card is not None:
            self._chat_layout.removeWidget(card)
            card.deleteLater()

    def _color_for_speaker(self, label: str) -> str:
        color = self._speaker_colors.get(label)
        if color is None:
            color = _SPEAKER_CARD_COLORS[len(self._speaker_colors) % len(_SPEAKER_CARD_COLORS)]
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
        if self._session is not None:
            session = self._session
            session.stop_and_discard()
            session.wait_until_stopped(timeout=2)
            self._session = None
        self._user_name_input.clear()
        self._clear_messages()
        self._reset_audio_levels()
        super().closeEvent(event)


def run_app(models_dir: Path) -> None:
    application = QApplication.instance() or QApplication([])
    window = MainWindow(models_dir)
    window.show()
    application.exec()
