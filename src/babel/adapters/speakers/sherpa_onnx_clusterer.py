from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


UNKNOWN_SPEAKER = "Voz sin clasificar"
MATCH_THRESHOLD = 0.68
NEW_SPEAKER_THRESHOLD = 0.48
MIN_SPEECH_SECONDS = 1.2


@dataclass(slots=True)
class _SpeakerCluster:
    label: str
    centroid: np.ndarray
    observations: int = 1


class SpeakerEmbeddingClusters:
    """Session-only cosine clusters; labels are acoustic pseudonyms, not identities."""

    def __init__(self) -> None:
        self._clusters: list[_SpeakerCluster] = []

    def label_embedding(self, embedding: np.ndarray) -> str:
        vector = np.asarray(embedding, dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(vector))
        if vector.size == 0 or not np.isfinite(vector).all() or norm < 1e-8:
            return UNKNOWN_SPEAKER
        vector = vector / norm

        if not self._clusters:
            return self._add(vector)

        scores = [float(np.dot(vector, item.centroid)) for item in self._clusters]
        best_index = int(np.argmax(scores))
        best_score = scores[best_index]
        if best_score >= MATCH_THRESHOLD:
            cluster = self._clusters[best_index]
            combined = cluster.centroid * cluster.observations + vector
            cluster.observations += 1
            cluster.centroid = combined / np.linalg.norm(combined)
            return cluster.label
        if best_score <= NEW_SPEAKER_THRESHOLD:
            return self._add(vector)
        return UNKNOWN_SPEAKER

    def _add(self, vector: np.ndarray) -> str:
        label = f"Participante {len(self._clusters) + 1}"
        self._clusters.append(_SpeakerCluster(label, vector.copy()))
        return label


def load_speaker_extractor(model_path: Path):
    from sherpa_onnx import SpeakerEmbeddingExtractor, SpeakerEmbeddingExtractorConfig

    return SpeakerEmbeddingExtractor(
        SpeakerEmbeddingExtractorConfig(
            model=str(model_path),
            num_threads=1,
            debug=False,
            provider="cpu",
        )
    )


class SherpaSpeakerLabeler:
    """Extracts a local voice embedding and maps it to a session-only label.

    The embedding model does not identify a Teams account or prove a person's
    identity. The initial thresholds are an unvalidated prototype. The extractor
    can be shared between sessions; the clusters cannot.
    """

    def __init__(self, model_path: Path | None = None, *, extractor=None) -> None:
        if extractor is None:
            if model_path is None:
                raise ValueError("A speaker model path or a loaded extractor is required")
            extractor = load_speaker_extractor(model_path)
        self._extractor = extractor
        self._clusters = SpeakerEmbeddingClusters()

    def label(self, audio: np.ndarray, sample_rate: int = 16000) -> str:
        samples = np.asarray(audio, dtype=np.float32).reshape(-1)
        minimum_samples = int(sample_rate * MIN_SPEECH_SECONDS)
        if len(samples) < minimum_samples or float(np.sqrt(np.mean(samples * samples))) < 0.008:
            return UNKNOWN_SPEAKER

        stream = self._extractor.create_stream()
        stream.accept_waveform(sample_rate, samples.tolist())
        stream.input_finished()
        embedding = np.asarray(self._extractor.compute(stream), dtype=np.float32)
        return self._clusters.label_embedding(embedding)
