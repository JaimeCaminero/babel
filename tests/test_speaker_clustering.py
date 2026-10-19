from __future__ import annotations

import unittest

import numpy as np

from babel.adapters.speakers.sherpa_onnx_clusterer import (
    UNKNOWN_SPEAKER,
    SpeakerEmbeddingClusters,
)


class SpeakerEmbeddingClusterTests(unittest.TestCase):
    def test_first_voice_gets_first_session_label_and_reuses_it(self) -> None:
        clusters = SpeakerEmbeddingClusters()
        first = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        similar = np.array([0.99, 0.02, 0.0], dtype=np.float32)

        self.assertEqual(clusters.label_embedding(first), "Participante 1")
        self.assertEqual(clusters.label_embedding(similar), "Participante 1")

    def test_dissimilar_voice_gets_next_session_label(self) -> None:
        clusters = SpeakerEmbeddingClusters()

        self.assertEqual(clusters.label_embedding(np.array([1.0, 0.0])), "Participante 1")
        self.assertEqual(clusters.label_embedding(np.array([0.0, 1.0])), "Participante 2")

    def test_embedding_between_match_and_new_threshold_stays_unclassified(self) -> None:
        clusters = SpeakerEmbeddingClusters()
        clusters.label_embedding(np.array([1.0, 0.0]))
        middle_similarity = np.array([0.55, np.sqrt(1 - 0.55**2)], dtype=np.float32)

        self.assertEqual(clusters.label_embedding(middle_similarity), UNKNOWN_SPEAKER)

    def test_invalid_embedding_stays_unclassified(self) -> None:
        clusters = SpeakerEmbeddingClusters()

        self.assertEqual(clusters.label_embedding(np.array([np.nan, 0.0])), UNKNOWN_SPEAKER)
        self.assertEqual(clusters.label_embedding(np.array([0.0, 0.0])), UNKNOWN_SPEAKER)


if __name__ == "__main__":
    unittest.main()
