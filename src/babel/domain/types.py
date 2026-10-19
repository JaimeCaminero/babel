from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from uuid import uuid4


class AudioSource(str, Enum):
    TEAMS = "teams"
    LOCAL_MICROPHONE = "local_microphone"


class TranslationDirection(str, Enum):
    ENGLISH_TO_SPANISH = "en-es"
    SPANISH_TO_ENGLISH = "es-en"

    @property
    def source_language(self) -> str:
        return "en" if self is self.ENGLISH_TO_SPANISH else "es"

    @property
    def model_slug(self) -> str:
        return self.value

    @property
    def display_name(self) -> str:
        if self is self.ENGLISH_TO_SPANISH:
            return "Inglés → español"
        return "Español → inglés"


@dataclass(frozen=True, slots=True)
class TranscriptMessage:
    source: AudioSource
    original_text: str
    translated_text: str
    timestamp: datetime = field(default_factory=datetime.now)
    participant_name: str | None = None
    speaker_label: str | None = None
    local_user_name: str | None = None
    message_id: str = field(default_factory=lambda: str(uuid4()))

    def __post_init__(self) -> None:
        if not self.original_text.strip():
            raise ValueError("A transcript message must contain recognized text")
        if not self.translated_text.strip():
            raise ValueError("A transcript message must contain translated text")
        if self.source is AudioSource.TEAMS and not (
            (self.participant_name or "").strip() or (self.speaker_label or "").strip()
        ):
            raise ValueError("Remote Teams messages require a participant name or acoustic label")

    @property
    def author_label(self) -> str:
        if self.source is AudioSource.LOCAL_MICROPHONE:
            return (self.local_user_name or "").strip() or "Micrófono local"
        # Acoustic labels are intentionally distinct from real Teams identities.
        return self.participant_name or self.speaker_label or "Voz sin clasificar"
