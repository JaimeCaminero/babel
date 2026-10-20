from __future__ import annotations

from pathlib import Path

import ctranslate2
import sentencepiece as spm

from babel.domain.types import TranslationDirection


class CTranslate2MarianTranslator:
    # Greedy decoding was ~10 ms faster than beam 2 with the same output quality in the
    # 2026-10-20 check; two threads leave the fastest cores to ASR.
    def __init__(self, model_root: Path, *, beam_size: int = 1, intra_threads: int = 2):
        self._model_root = model_root
        self._beam_size = beam_size
        self._intra_threads = intra_threads
        self._loaded: dict[str, tuple[ctranslate2.Translator, spm.SentencePieceProcessor, spm.SentencePieceProcessor]] = {}

    def translate(self, text: str, direction: TranslationDirection) -> str:
        model_dir = self._model_root / direction.model_slug
        ct2_dir = model_dir / "ct2"
        source_model = model_dir / "source.spm"
        target_model = model_dir / "target.spm"
        if not (ct2_dir / "model.bin").is_file() or not source_model.is_file() or not target_model.is_file():
            raise FileNotFoundError("Falta preparar el modelo local de traducción")

        loaded = self._loaded.get(direction.value)
        if loaded is None:
            translator = ctranslate2.Translator(
                str(ct2_dir), device="cpu", compute_type="int8", intra_threads=self._intra_threads
            )
            source_sp = spm.SentencePieceProcessor(model_file=str(source_model))
            target_sp = spm.SentencePieceProcessor(model_file=str(target_model))
            loaded = (translator, source_sp, target_sp)
            self._loaded[direction.value] = loaded

        translator, source_sp, target_sp = loaded
        # These pinned CTranslate2 files were converted from Transformers, whose
        # tokenizer normally appends Marian's end-of-sentence token.
        source_tokens = source_sp.encode(text, out_type=str) + ["</s>"]
        result = translator.translate_batch(
            [source_tokens], beam_size=self._beam_size, max_decoding_length=256
        )[0]
        return target_sp.decode(result.hypotheses[0]).strip()
