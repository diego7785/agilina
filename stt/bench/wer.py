"""Word error rate of the transcription service, per language (AGI-166, AGI-68).

    uv run python stt/bench/wer.py --manifest stt/bench/recordings/manifest.csv \\
        [--url http://localhost:8001] [--model deepdml/faster-whisper-large-v3-turbo-ct2] \\
        [--vocabulary "Keycloak, Jira, realm"]

The manifest (see manifest.example.csv) lists each recording with its language and the
file of its reference transcript, written by hand from the audio. Each recording goes to
speaches exactly as the worker would send it; the report goes to stt/bench/results/ with
the WER per language and per file, the hypotheses and the SHA-256 of each audio, so every
number can be traced back to the recording it came from (the audio itself is not versioned).
Against the GPU: `stt/gpu.sh tunnel` in another terminal, and the default --url.
"""

import argparse
import csv
import hashlib
import subprocess
import sys
import time
import wave
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
from measures import WordErrors, total, word_errors

RESULTS = Path(__file__).parent / "results"
MINIMUM_PER_LANGUAGE = 3  # AGI-66, CA5


@dataclass(frozen=True)
class Recording:
    audio: Path
    language: str
    reference: str
    notes: str


@dataclass(frozen=True)
class Measured:
    recording: Recording
    hypothesis: str
    errors: WordErrors
    audio_s: float
    elapsed_s: float
    sha256: str


def read_manifest(path: Path) -> list[Recording]:
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    return [
        Recording(
            audio=path.parent / row["audio"],
            language=row["language"].strip(),
            reference=(path.parent / row["reference"]).read_text(encoding="utf-8").strip(),
            notes=row.get("notes", "").strip(),
        )
        for row in rows
    ]


def audio_seconds(path: Path) -> float:
    try:
        with wave.open(str(path)) as audio:
            return audio.getnframes() / audio.getframerate()
    except wave.Error:
        return float("nan")  # not a WAV: speaches still takes it (ffmpeg)


def transcribe(
    client: httpx.Client, url: str, model: str, recording: Recording, vocabulary: str
) -> tuple[str, float]:
    fields = {"model": model, "language": recording.language, "response_format": "json"}
    if vocabulary:
        fields["prompt"] = vocabulary
    started = time.perf_counter()
    response = client.post(
        f"{url}/v1/audio/transcriptions",
        files={"file": (recording.audio.name, recording.audio.read_bytes())},
        data=fields,
    )
    elapsed = time.perf_counter() - started
    response.raise_for_status()
    return str(response.json()["text"]).strip(), elapsed


def report(measured: list[Measured], args: argparse.Namespace, started: datetime) -> str:
    languages = sorted({m.recording.language for m in measured})
    lines = [
        f"# Tasa de error de palabras — {started:%Y-%m-%d %H:%M} UTC",
        "",
        "| | |",
        "| --- | --- |",
        f"| Servicio | `{args.url}` |",
        f"| Modelo | `{args.model}` |",
        f"| Vocabulario (prompt) | {f'`{args.vocabulary}`' if args.vocabulary else 'sin prompt'} |",
        f"| Manifiesto | `{args.manifest}` |",
        f"| Commit | `{git_commit()}` |",
        "",
        "## Por idioma",
        "",
        "| Idioma | Grabaciones | Palabras | Sustituciones | Borrados | Inserciones | WER |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for language in languages:
        of_language = [m for m in measured if m.recording.language == language]
        errors = total(m.errors for m in of_language)
        lines.append(
            f"| {language} | {len(of_language)} | {errors.reference_words} | "
            f"{errors.substitutions} | {errors.deletions} | {errors.insertions} | "
            f"{errors.rate:.1%} |"
        )
    short = [
        lang
        for lang in languages
        if sum(m.recording.language == lang for m in measured) < MINIMUM_PER_LANGUAGE
    ]
    if short:
        lines += [
            "",
            f"**Faltan grabaciones:** el criterio pide al menos {MINIMUM_PER_LANGUAGE} "
            f"por idioma ({', '.join(short)}).",
        ]
    lines += [
        "",
        "## Por grabación",
        "",
        "| Audio | SHA-256 | Idioma | Duración | Respuesta | WER | Notas |",
        "| --- | --- | --- | ---: | ---: | ---: | --- |",
    ]
    for m in measured:
        lines.append(
            f"| `{m.recording.audio.name}` | `{m.sha256[:12]}` | {m.recording.language} | "
            f"{m.audio_s:.1f} s | {m.elapsed_s:.2f} s | {m.errors.rate:.1%} | {m.recording.notes} |"
        )
    lines += ["", "## Transcripciones", ""]
    for m in measured:
        lines += [
            f"### `{m.recording.audio.name}`",
            "",
            f"- Referencia: {m.recording.reference}",
            f"- Whisper: {m.hypothesis}",
            "",
        ]
    return "\n".join(lines)


def git_commit() -> str:
    result = subprocess.run(  # noqa: S603
        ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() or "?"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--url", default="http://localhost:8001")
    parser.add_argument("--model", default="deepdml/faster-whisper-large-v3-turbo-ct2")
    parser.add_argument("--vocabulary", default="")
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args()

    started = datetime.now(UTC)
    measured = []
    with httpx.Client(timeout=httpx.Timeout(300.0, connect=5.0)) as client:
        for recording in read_manifest(args.manifest):
            hypothesis, elapsed = transcribe(
                client, args.url.rstrip("/"), args.model, recording, args.vocabulary
            )
            errors = word_errors(recording.reference, hypothesis)
            measured.append(
                Measured(
                    recording,
                    hypothesis,
                    errors,
                    audio_seconds(recording.audio),
                    elapsed,
                    hashlib.sha256(recording.audio.read_bytes()).hexdigest(),
                )
            )
            print(f"{recording.audio.name}: WER {errors.rate:.1%} ({elapsed:.2f} s)", flush=True)

    args.out.mkdir(parents=True, exist_ok=True)
    destination = args.out / f"{started:%Y%m%d-%H%M}-wer.md"
    destination.write_text(report(measured, args, started) + "\n", encoding="utf-8")
    print(f"Report: {destination}")
    if not measured:
        sys.exit("the manifest lists no recording")


if __name__ == "__main__":
    main()
