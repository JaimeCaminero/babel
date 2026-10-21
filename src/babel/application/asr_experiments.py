"""Opt-in, in-memory helpers for ASR diagnostics and evaluation.

This module keeps only aggregate signal/latency counters. Audio buffers used by
the optional second pass are bounded and explicitly cleared after use.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, sqrt
import re
from threading import Lock

import numpy as np


PCM16_SCALE = 32768.0


@dataclass(frozen=True, slots=True)
class AsrExperimentOptions:
    """Opt-in session experiments. An empty/default instance changes no behavior."""

    diagnose_signal: bool = False
    second_pass: bool = False
    max_second_pass_seconds: float = 30.0

    def __post_init__(self) -> None:
        if not isfinite(self.max_second_pass_seconds) or self.max_second_pass_seconds <= 0:
            raise ValueError("El límite de audio para la segunda pasada debe ser positivo")


class UtteranceAudioBuffer:
    """A bounded float32 buffer that is discarded after take or reset."""

    def __init__(self, max_samples: int) -> None:
        if max_samples < 1:
            raise ValueError("max_samples debe ser positivo")
        self.max_samples = int(max_samples)
        self._chunks: list[np.ndarray] = []
        self.sample_count = 0
        self.overflowed = False

    def append(self, samples: np.ndarray) -> bool:
        if self.overflowed:
            return False
        values = np.asarray(samples, dtype=np.float32).reshape(-1)
        if values.size == 0:
            return True
        if self.sample_count + values.size > self.max_samples:
            self._chunks.clear()
            self.sample_count = 0
            self.overflowed = True
            return False
        self._chunks.append(np.array(values, dtype=np.float32, copy=True))
        self.sample_count += int(values.size)
        return True

    def take(self) -> np.ndarray | None:
        if self.overflowed or not self._chunks:
            return None
        result = np.concatenate(self._chunks).astype(np.float32, copy=False)
        self.reset()
        return result

    def reset(self) -> None:
        self._chunks.clear()
        self.sample_count = 0
        self.overflowed = False


class _SourceSignalAccumulator:
    def __init__(self) -> None:
        self.blocks = 0
        self.channel_square_sums: list[float] = []
        self.channel_sample_counts: list[int] = []
        self.channel_peaks: list[float] = []
        self.channel_clipped: list[int] = []
        self.downmix_square_sum = 0.0
        self.downmix_sample_count = 0
        self.downmix_peak = 0.0
        self.downmix_clipped = 0
        self.chunks_below_gate = 0
        self.chunks_omitted_by_gate = 0
        self.pre_roll_chunks_submitted = 0
        self.pre_roll_samples_submitted = 0
        self.discontinuities = 0
        self.overrun_blocks = 0

    def ensure_channels(self, channels: int) -> None:
        while len(self.channel_square_sums) < channels:
            self.channel_square_sums.append(0.0)
            self.channel_sample_counts.append(0)
            self.channel_peaks.append(0.0)
            self.channel_clipped.append(0)


class SignalDiagnostics:
    """Aggregates per-source signal quality and capture-path counters only."""

    def __init__(self) -> None:
        self._sources: dict[str, _SourceSignalAccumulator] = {}
        self._lock = Lock()

    def _source(self, source: str) -> _SourceSignalAccumulator:
        return self._sources.setdefault(str(source), _SourceSignalAccumulator())

    def record_block(
        self,
        source: str,
        pcm_s16le: bytes,
        *,
        channels: int,
        discontinuity: bool = False,
    ) -> None:
        if channels < 1:
            return
        raw = np.frombuffer(pcm_s16le, dtype=np.int16)
        frame_count = raw.size // channels
        with self._lock:
            stats = self._source(source)
            stats.blocks += 1
            stats.discontinuities += int(discontinuity)
            stats.ensure_channels(channels)
            if frame_count == 0:
                return
            shaped = raw[: frame_count * channels].reshape(frame_count, channels)
            for index in range(channels):
                values = shaped[:, index].astype(np.float64) / PCM16_SCALE
                stats.channel_square_sums[index] += float(np.dot(values, values))
                stats.channel_sample_counts[index] += int(values.size)
                stats.channel_peaks[index] = max(
                    stats.channel_peaks[index], float(np.max(np.abs(values)))
                )
                stats.channel_clipped[index] += int(
                    np.count_nonzero(
                        (shaped[:, index] == -32768) | (shaped[:, index] == 32767)
                    )
                )

    def record_downmix(self, source: str, samples: np.ndarray) -> None:
        values = np.asarray(samples, dtype=np.float32).reshape(-1)
        if values.size == 0:
            return
        as_float64 = values.astype(np.float64)
        with self._lock:
            stats = self._source(source)
            stats.downmix_square_sum += float(np.dot(as_float64, as_float64))
            stats.downmix_sample_count += int(values.size)
            stats.downmix_peak = max(stats.downmix_peak, float(np.max(np.abs(values))))
            stats.downmix_clipped += int(
                np.count_nonzero(np.abs(values) >= 1.0)
            )

    def record_gate_chunk(self, source: str, *, below_gate: bool, skipped_by_gate: bool) -> None:
        if not below_gate:
            return
        with self._lock:
            stats = self._source(source)
            stats.chunks_below_gate += 1
            stats.chunks_omitted_by_gate += int(skipped_by_gate)

    def record_pre_roll(self, source: str, *, chunks: int, samples: int) -> None:
        with self._lock:
            stats = self._source(source)
            stats.pre_roll_chunks_submitted += max(0, int(chunks))
            stats.pre_roll_samples_submitted += max(0, int(samples))

    def record_overrun(self, source: str, *, dropped_blocks: int) -> None:
        with self._lock:
            stats = self._source(source)
            stats.overrun_blocks += max(0, int(dropped_blocks))

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            result: dict[str, object] = {}
            for source, stats in self._sources.items():
                channel_rms = [
                    sqrt(square_sum / count) if count else 0.0
                    for square_sum, count in zip(
                        stats.channel_square_sums, stats.channel_sample_counts
                    )
                ]
                downmix_rms = (
                    sqrt(stats.downmix_square_sum / stats.downmix_sample_count)
                    if stats.downmix_sample_count
                    else 0.0
                )
                result[source] = {
                    "blocks": stats.blocks,
                    "discontinuities": stats.discontinuities,
                    "overrun_blocks": stats.overrun_blocks,
                    "channel_count": len(stats.channel_sample_counts),
                    "channel_sample_counts": list(stats.channel_sample_counts),
                    "channel_rms": channel_rms,
                    "channel_peak": list(stats.channel_peaks),
                    "channel_clipped_samples": list(stats.channel_clipped),
                    "downmix": {
                        "sample_count": stats.downmix_sample_count,
                        "rms": downmix_rms,
                        "peak": stats.downmix_peak,
                        "clipped_samples": stats.downmix_clipped,
                    },
                    "chunks_below_gate": stats.chunks_below_gate,
                    "chunks_omitted_by_gate": stats.chunks_omitted_by_gate,
                    "pre_roll_chunks_submitted": stats.pre_roll_chunks_submitted,
                    "pre_roll_samples_submitted": stats.pre_roll_samples_submitted,
                }
            return {"sources": result}


class SecondPassMetrics:
    """In-memory aggregate outcomes for the optional offline second pass."""

    _OUTCOMES = (
        "used",
        "error",
        "empty_results",
        "buffer_overflows",
        "pending_queue_limits",
        "unavailable",
    )

    def __init__(self, *, _grouped: bool = True) -> None:
        self._counts = {key: 0 for key in self._OUTCOMES}
        self._latency_ms_total = 0.0
        self._latency_ms_max = 0.0
        self._provisional_ms_total = 0.0
        self._provisional_ms_count = 0
        self._translation_ms_total = 0.0
        self._translation_ms_count = 0
        self._translation_ms_max = 0.0
        self._grouped = _grouped
        self._by_source_and_language: dict[str, SecondPassMetrics] = {}
        self._lock = Lock()

    def record(
        self,
        outcome: str,
        *,
        latency_ms: float = 0.0,
        source_and_language: str | None = None,
    ) -> None:
        if outcome not in self._counts:
            raise ValueError("Resultado de segunda pasada desconocido")
        with self._lock:
            self._counts[outcome] += 1
            if outcome in {"used", "error", "empty_results"}:
                self._latency_ms_total += max(0.0, latency_ms)
                self._latency_ms_max = max(self._latency_ms_max, latency_ms)
        if source_and_language is not None and self._grouped:
            self._group(source_and_language).record(outcome, latency_ms=latency_ms)

    def record_provisional_latency(
        self, latency_ms: float, *, source_and_language: str | None = None
    ) -> None:
        with self._lock:
            self._provisional_ms_total += max(0.0, latency_ms)
            self._provisional_ms_count += 1
        if source_and_language is not None and self._grouped:
            self._group(source_and_language).record_provisional_latency(latency_ms)

    def record_translation_latency(
        self, latency_ms: float, *, source_and_language: str | None = None
    ) -> None:
        with self._lock:
            bounded = max(0.0, latency_ms)
            self._translation_ms_total += bounded
            self._translation_ms_count += 1
            self._translation_ms_max = max(self._translation_ms_max, bounded)
        if source_and_language is not None and self._grouped:
            self._group(source_and_language).record_translation_latency(latency_ms)

    def _group(self, source_and_language: str) -> SecondPassMetrics:
        with self._lock:
            metrics = self._by_source_and_language.get(source_and_language)
            if metrics is None:
                metrics = SecondPassMetrics(_grouped=False)
                self._by_source_and_language[source_and_language] = metrics
            return metrics

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            attempts = sum(
                self._counts[key] for key in ("used", "error", "empty_results")
            )
            summary: dict[str, object] = {
                **self._counts,
                "fallbacks": sum(
                    self._counts[key]
                    for key in (
                        "error",
                        "empty_results",
                        "buffer_overflows",
                        "pending_queue_limits",
                        "unavailable",
                    )
                ),
                "attempts": attempts,
                "latency_ms_total": self._latency_ms_total,
                "latency_ms_average": self._latency_ms_total / attempts if attempts else 0.0,
                "latency_ms_max": self._latency_ms_max,
                "capture_to_provisional_ms_average": (
                    self._provisional_ms_total / self._provisional_ms_count
                    if self._provisional_ms_count
                    else 0.0
                ),
                "capture_to_provisional_count": self._provisional_ms_count,
                "capture_to_translation_ms_average": (
                    self._translation_ms_total / self._translation_ms_count
                    if self._translation_ms_count
                    else 0.0
                ),
                "capture_to_translation_ms_max": self._translation_ms_max,
                "capture_to_translation_count": self._translation_ms_count,
            }
            if self._by_source_and_language:
                summary["by_source_and_language"] = {
                    key: value.snapshot()
                    for key, value in self._by_source_and_language.items()
                }
            return summary

    def latency_snapshot(self) -> dict[str, object]:
        summary = self.snapshot()
        latency_keys = (
            "capture_to_provisional_ms_average",
            "capture_to_provisional_count",
            "capture_to_translation_ms_average",
            "capture_to_translation_ms_max",
            "capture_to_translation_count",
            "by_source_and_language",
        )
        return {key: summary[key] for key in latency_keys if key in summary}


def word_error_rate(reference: str, hypothesis: str) -> float | None:
    """Compute WER in memory; callers should retain only its numeric result."""

    tokenize = lambda value: re.findall(r"[^\W_]+(?:['’][^\W_]+)?", value.casefold())
    expected = tokenize(reference)
    actual = tokenize(hypothesis)
    if not expected:
        return None
    previous = list(range(len(actual) + 1))
    for row, expected_word in enumerate(expected, start=1):
        current = [row]
        for column, actual_word in enumerate(actual, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (expected_word != actual_word),
                )
            )
        previous = current
    return previous[-1] / len(expected)
