from __future__ import annotations

from argparse import ArgumentParser
import hashlib
from pathlib import Path
import os
import subprocess
from tempfile import TemporaryDirectory
import shutil

from huggingface_hub import snapshot_download
from babel.adapters.asr.nemo_speech_cpp import MODEL_ID, resolve_runtime_home


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODELS_ROOT = PROJECT_ROOT / ".models"
MT_REPOSITORIES = {
    # Pinned CTranslate2 conversions of the Helsinki-NLP OPUS models. The
    # original Tatoeba archives currently return 404; these model cards label
    # the converted artifacts CC-BY-4.0 and identify the Helsinki source model.
    "en-es": ("Sams200/opus-mt-en-es", "646c28fa04b86baa3b2e0c29f905538c78025c91"),
    "es-en": ("Sams200/opus-mt-es-en", "e31f0d588a56845e438da07dfd59ef1ca8b3148a"),
}
SPEAKER_MODEL_REPOSITORY = "csukuangfj/speaker-embedding-models"
SPEAKER_MODEL_REVISION = "8be2a75"
SPEAKER_MODEL_FILENAME = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"
SPEAKER_MODEL_SHA256 = "aa3cfc16963a10586a9393f5035d6d6b57e98d358b347f80c2a30bf4f00ceba2"


def prepare_asr() -> None:
    runtime_home = resolve_runtime_home(MODELS_ROOT)
    if runtime_home is None:
        raise FileNotFoundError(
            "Falta NeMo-Speech.cpp. Ejecuta primero tools/install_nemo_speech.ps1."
        )
    executable = runtime_home / "bin" / "nemo-speech.exe"
    if not executable.is_file():
        raise FileNotFoundError(f"No se encontró el CLI local de NeMo-Speech en {executable}")
    model_store = MODELS_ROOT / "asr" / "nemo-speech"
    model_store.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment["NEMO_SPEECH_MODEL_DIR"] = str(model_store)
    print(f"Descargando modelo ASR streaming {MODEL_ID} a {model_store}…")
    subprocess.run([str(executable), "pull", MODEL_ID], check=True, env=environment)


def prepare_translation(direction: str) -> None:
    repository, revision = MT_REPOSITORIES[direction]
    destination = MODELS_ROOT / "mt" / direction
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="babel-model-") as temporary:
        model_dir = Path(temporary) / "source"
        print(f"Descargando traducción {direction} desde {repository} ({revision[:7]})…")
        snapshot_download(
            repo_id=repository,
            revision=revision,
            local_dir=str(model_dir),
            allow_patterns=(
                "model.bin",
                "shared_vocabulary.json",
                "source.spm",
                "target.spm",
                "README.md",
                "config.json",
            ),
        )

        required = (
            model_dir / "model.bin",
            model_dir / "config.json",
            model_dir / "shared_vocabulary.json",
            model_dir / "source.spm",
            model_dir / "target.spm",
        )
        if not all(path.is_file() for path in required):
            raise FileNotFoundError(f"El repositorio {repository} no contiene los archivos CTranslate2 esperados")

        converted = destination / "ct2"
        if converted.exists():
            shutil.rmtree(converted)
        converted.mkdir()
        for filename in ("model.bin", "config.json", "shared_vocabulary.json"):
            shutil.copy2(model_dir / filename, converted / filename)
        shutil.copy2(model_dir / "source.spm", destination / "source.spm")
        shutil.copy2(model_dir / "target.spm", destination / "target.spm")
        if (model_dir / "README.md").is_file():
            shutil.copy2(model_dir / "README.md", destination / "UPSTREAM_README.md")
        (destination / "ATTRIBUTION.md").write_text(
            "Pesos de traducción CTranslate2 descargados de "
            f"https://huggingface.co/{repository}/tree/{revision}.\n"
            "El repositorio indica licencia CC-BY-4.0 y conversión del modelo Helsinki-NLP OPUS-MT. "
            "Conservar atribución y revisar las condiciones antes de redistribuir estos pesos.\n",
            encoding="utf-8",
        )
    print(f"Modelo de traducción {direction} preparado en {destination}.")


def prepare_speaker_model() -> None:
    destination = MODELS_ROOT / "speakers"
    destination.mkdir(parents=True, exist_ok=True)
    print("Descargando modelo local de embeddings de voz para diarización experimental…")
    snapshot_download(
        repo_id=SPEAKER_MODEL_REPOSITORY,
        revision=SPEAKER_MODEL_REVISION,
        local_dir=str(destination),
        allow_patterns=(SPEAKER_MODEL_FILENAME,),
    )
    model_path = destination / SPEAKER_MODEL_FILENAME
    if not model_path.is_file():
        raise FileNotFoundError("No se descargó el modelo de embeddings de voz esperado")
    digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
    if digest != SPEAKER_MODEL_SHA256:
        model_path.unlink(missing_ok=True)
        raise ValueError("La huella del modelo de embeddings no coincide con la revisión fijada")
    (destination / "ATTRIBUTION.md").write_text(
        "Modelo ONNX CAM++ de 3D-Speaker, descargado de "
        f"https://huggingface.co/{SPEAKER_MODEL_REPOSITORY}/tree/{SPEAKER_MODEL_REVISION}.\n"
        "El toolkit 3D-Speaker declara Apache-2.0, pero la ficha de este archivo ONNX no declara "
        "explícitamente la licencia de los pesos ni los derechos completos de los datos de entrenamiento. "
        "Uso local experimental; verificar los términos del artefacto y de sus datos antes de distribuirlo.\n",
        encoding="utf-8",
    )
    print(f"Modelo de embeddings preparado en {model_path}.")


def main() -> None:
    parser = ArgumentParser(description="Descarga modelos locales; no descarga ni envía contenido del usuario.")
    parser.add_argument(
        "--asr",
        choices=("nemo-streaming",),
        default="nemo-streaming",
        help="prepara el modelo NeMo streaming en CPU",
    )
    parser.add_argument("--translation", choices=("both", *MT_REPOSITORIES), required=True)
    parser.add_argument("--speakers", action="store_true", help="descarga el modelo local experimental de voz")
    args = parser.parse_args()
    prepare_asr()
    directions = tuple(MT_REPOSITORIES) if args.translation == "both" else (args.translation,)
    for direction in directions:
        prepare_translation(direction)
    if args.speakers:
        prepare_speaker_model()


if __name__ == "__main__":
    main()
