"""Leave the Whisper model downloaded, loaded and warm before the first ceremony (AGI-163).

speaches neither downloads nor loads a model on its own (HU-01 spike): without this step
the first sentence of the daily pays 1 to 2.4 s of model loading. It runs once, every
time the service starts, inside the speaches image itself (only the standard library):

    1. wait until speaches answers /health;
    2. download the model if it is not on disk yet (POST /v1/models/<id>, idempotent);
    3. load it into memory (POST /api/ps/<id>; 409 means it already is);
    4. transcribe a short audio, which also warms up the inference kernels.

It exits 0 only when the model answered: whoever depends on it (the agent locally, the
"Listo" state on the GPU instance) waits for that.

Environment: STT_URL (http://stt:8000), STT_MODEL (the speaches model id),
STT_LANGUAGE (es), WARMUP_AUDIO (/stt/warmup.wav), WARMUP_TIMEOUT_S (900).
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

URL = os.environ.get("STT_URL", "http://stt:8000").rstrip("/")
MODEL = os.environ["STT_MODEL"]
LANGUAGE = os.environ.get("STT_LANGUAGE", "es")
AUDIO = Path(os.environ.get("WARMUP_AUDIO", "/stt/warmup.wav"))
TIMEOUT_S = float(os.environ.get("WARMUP_TIMEOUT_S", "900"))


def log(message: str) -> None:
    print(f"[warmup] {message}", flush=True)


def request(
    method: str, path: str, body: bytes | None = None, headers: dict[str, str] | None = None
) -> tuple[int, str]:
    req = urllib.request.Request(  # noqa: S310 (the URL is ours: the service on the private network)
        f"{URL}{path}", data=body, method=method, headers=headers or {}
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as response:  # noqa: S310
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def wait_until_alive(deadline: float) -> None:
    while True:
        try:
            status, _ = request("GET", "/health")
            if status == 200:
                return
        except OSError:
            pass
        if time.monotonic() > deadline:
            sys.exit(f"[warmup] speaches did not answer /health at {URL}")
        time.sleep(1)


def multipart(fields: dict[str, str], file_field: str, file: Path) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items()
    ]
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; '
        f'filename="{file.name}"\r\nContent-Type: audio/wav\r\n\r\n'.encode()
        + file.read_bytes()
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def main() -> None:
    started = time.monotonic()
    model_path = urllib.parse.quote(MODEL, safe="/")
    wait_until_alive(started + TIMEOUT_S)
    log(f"speaches is up; making sure {MODEL} is downloaded (the first time it takes minutes)")

    status, body = request("POST", f"/v1/models/{model_path}")
    if status not in (200, 201):
        sys.exit(f"[warmup] could not download {MODEL}: {status} {body}")

    status, body = request("POST", f"/api/ps/{model_path}")
    if status not in (201, 409):
        sys.exit(f"[warmup] could not load {MODEL}: {status} {body}")
    log(f"model loaded in memory ({time.monotonic() - started:.1f} s since start)")

    form, content_type = multipart({"model": MODEL, "language": LANGUAGE}, "file", AUDIO)
    first = time.monotonic()
    status, body = request(
        "POST", "/v1/audio/transcriptions", body=form, headers={"Content-Type": content_type}
    )
    if status != 200:
        sys.exit(f"[warmup] the test transcription failed: {status} {body}")
    text = json.loads(body).get("text", "")
    log(f"first transcription in {time.monotonic() - first:.2f} s: {text!r}")
    log(f"ready: {MODEL} warm in {time.monotonic() - started:.1f} s")


if __name__ == "__main__":
    main()
