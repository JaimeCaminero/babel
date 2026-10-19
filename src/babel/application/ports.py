from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

import numpy as np

from babel.domain.types import TranslationDirection


class SpeechRecognizer(Protocol):
    def transcribe(self, audio: np.ndarray, language: str) -> Iterable[str]: ...


class Translator(Protocol):
    def translate(self, text: str, direction: TranslationDirection) -> str: ...
