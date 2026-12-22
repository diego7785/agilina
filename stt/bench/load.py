"""How many simultaneous tracks the GPU transcribes within the latency threshold (AGI-167).

    uv run python stt/bench/load.py --manifest stt/bench/recordings/manifest.csv \\
        [--tracks 1,2,4,6,8] [--segments 10] [--threshold 2.0] [--label num_workers=1]

Each track stands for one ceremony with someone speaking: it waits for the length of a
segment (the person talking), sends it the moment it "ends" and measures until the whole
text is back, like the worker after the VAD closes a segment. The tracks start out of step
so they do not hit the GPU in lockstep. Use clips of 5 to 15 s, the size of the VAD
segments of a daily (HU-01). For each number of tracks it reports p50, p95 and max; the
limit is the largest number whose p95 stays within --threshold with no failed request.

The default threshold, 2.0 s, is the service's share of AGI-120's 3 s target from the end of
speech to the text: the VAD alone waits ~0.7 s before the segment leaves (HU-01).
Run it once per WHISPER__NUM_WORKERS (STT_NUM_WORKERS in stt/gpu.env, then gpu.sh deploy).
"""

import argparse
import asyncio
import random
import time
import wave
from datetime import UTC, datetime
from pathlib import Path

import httpx
from measures import concurrency_limit, percentile
from wer import RESULTS, Recording, git_commit, read_manifest


def seconds_of(path: Path) -> float:
    with wave.open(str(path)) as audio:
        return audio.getnframes() / audio.getframerate()


async def track(
    client: httpx.AsyncClient,
    url: str,
    model: str,
    clips: list[tuple[Recording, bytes, float]],
    offset: int,
    segments: int,
    latencies: list[float],
    errors: list[str],
) -> None:
    await asyncio.sleep(random.uniform(0, clips[offset % len(clips)][2]))  # noqa: S311
    for i in range(segments):
        recording, audio, speech_s = clips[(offset + i) % len(clips)]
        await asyncio.sleep(speech_s)  # the person speaking
        started = time.perf_counter()
        try:
            response = await client.post(
                f"{url}/v1/audio/transcriptions",
                files={"file": (recording.audio.name, audio)},
                data={"model": model, "language": recording.language, "response_format": "json"},
            )
            response.raise_for_status()
        except httpx.HTTPError as error:
            errors.append(repr(error))
            continue
        latencies.append(time.perf_counter() - started)


async def run(args: argparse.Namespace) -> tuple[dict[int, list[float]], dict[int, int]]:
    clips = [
        (recording, recording.audio.read_bytes(), seconds_of(recording.audio))
        for recording in read_manifest(args.manifest)
    ]
    long = [r.audio.name for r, _, s in clips if s > 30]
    if long:
        print(f"Warning: clips over 30 s are not VAD segments: {', '.join(long)}")
    latencies: dict[int, list[float]] = {}
    errors: dict[int, int] = {}
    for tracks in args.tracks:
        measured: list[float] = []
        failed: list[str] = []
        limits = httpx.Limits(max_connections=tracks)
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=5.0), limits=limits) as c:
            await asyncio.gather(
                *(
                    track(c, args.url, args.model, clips, k, args.segments, measured, failed)
                    for k in range(tracks)
                )
            )
        latencies[tracks], errors[tracks] = measured, len(failed)
        summary = (
            f"p50 {percentile(measured, 50):.2f} s · p95 {percentile(measured, 95):.2f} s · "
            f"max {max(measured):.2f} s"
            if measured
            else "no answer"
        )
        print(f"{tracks} tracks: {summary} · {len(failed)} failed", flush=True)
        if failed:
            print(f"  first failure: {failed[0]}")
    return latencies, errors


def report(
    args: argparse.Namespace,
    started: datetime,
    latencies: dict[int, list[float]],
    errors: dict[int, int],
) -> str:
    limit = concurrency_limit(latencies, errors, args.threshold)
    lines = [
        f"# Pistas simultáneas — {started:%Y-%m-%d %H:%M} UTC",
        "",
        "| | |",
        "| --- | --- |",
        f"| Servicio | `{args.url}` |",
        f"| Modelo | `{args.model}` |",
        f"| Configuración | {args.label or '—'} |",
        f"| Umbral | p95 ≤ {args.threshold:.2f} s, sin peticiones fallidas |",
        f"| Segmentos por pista | {args.segments} |",
        f"| Manifiesto | `{args.manifest}` |",
        f"| Commit | `{git_commit()}` |",
        "",
        "| Pistas | Peticiones | p50 | p95 | Máx. | Fallidas | Dentro del umbral |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for tracks in sorted(latencies):
        values = latencies[tracks]
        if values:
            p50, p95, top = percentile(values, 50), percentile(values, 95), max(values)
            row = f"{p50:.2f} s | {p95:.2f} s | {top:.2f} s"
            within = "sí" if p95 <= args.threshold and not errors[tracks] else "no"
        else:
            row, within = "— | — | —", "no"
        lines.append(f"| {tracks} | {len(values)} | {row} | {errors[tracks]} | {within} |")
    lines += [
        "",
        f"**Límite medido: {limit} pista(s) simultánea(s)**, es decir, {limit} ceremonia(s) "
        "con alguien hablando a la vez en esta GPU y con esta configuración.",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--url", default="http://localhost:8001")
    parser.add_argument("--model", default="deepdml/faster-whisper-large-v3-turbo-ct2")
    parser.add_argument(
        "--tracks", type=lambda v: [int(n) for n in v.split(",")], default=[1, 2, 4, 6, 8]
    )
    parser.add_argument("--segments", type=int, default=10)
    parser.add_argument("--threshold", type=float, default=2.0)
    parser.add_argument("--label", default="", help="e.g. num_workers=1, to tell runs apart")
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args()
    args.url = args.url.rstrip("/")

    started = datetime.now(UTC)
    latencies, errors = asyncio.run(run(args))
    args.out.mkdir(parents=True, exist_ok=True)
    destination = args.out / f"{started:%Y%m%d-%H%M}-concurrency.md"
    destination.write_text(report(args, started, latencies, errors) + "\n", encoding="utf-8")
    print(f"Report: {destination}")


if __name__ == "__main__":
    main()
