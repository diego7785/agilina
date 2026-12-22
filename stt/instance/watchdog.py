"""Keeps the GPU on only while there is a daily (AGI-164).

Runs on the GPU instance, with the standard library only, as root under systemd:

    watchdog.py set-state <state>   boot.sh marks each step: Cargando modelo, Listo, Error
    watchdog.py state               prints the state (gpu.sh status reads it over SSH)
    watchdog.py check               every minute (agilina-stt-idle.timer): stops the instance
                                    when it is no longer needed
    watchdog.py end-session         when the instance shuts down, for whatever reason
                                    (ExecStop of agilina-stt.service): writes what the
                                    session lasted and cost in sessions.csv

The instance is launched with "shutdown behavior: stop" (gpu.sh create), so ``shutdown -h``
stops it instead of terminating it, and stopped it is not billed for compute. That is the
control the HU-01 spike asked for: AWS's own spending limit acts on the *projected* spend of
the month and paused the GPU with USD 0.48 spent.

When it stops itself (``check``), the first rule that applies wins:

    max_uptime    on for STT_MAX_MINUTES (120) whatever happens: a forgotten instance costs
                  at most that
    boot_failed   the model never got ready in STT_BOOT_TIMEOUT_MINUTES (20)
    never_used    ready but no one transcribed anything in STT_STANDBY_MINUTES (30): the
                  daily did not happen
    idle          no transcription in the last STT_IDLE_MINUTES (5): the daily ended

Activity is read from speaches' own access log (one line per POST /v1/audio/transcriptions):
nothing has to report it and nothing can forget to. The warmup's transcription happens
before "Listo", so it does not count.
"""

import csv
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

RUN_DIR = Path(os.environ.get("STT_RUN_DIR", "/run/agilina-stt"))
DATA_DIR = Path(os.environ.get("STT_DATA_DIR", "/var/lib/agilina-stt"))
CONTAINER = "agilina-stt"
TRANSCRIPTION_REQUEST = '"POST /v1/audio/transcriptions'
SESSION_FIELDS = [
    "started_at",
    "ended_at",
    "minutes",
    "cost_usd",
    "hourly_usd",
    "reason",
    "transcriptions",
]
# EC2 bills Linux on-demand instances per second, with a minimum of one minute.
MINIMUM_BILLED_SECONDS = 60

STARTING = "Encendiendo"
LOADING_MODEL = "Cargando modelo"
READY = "Listo"
FAILED = "Error"
STOPPING = "Apagando"


@dataclass(frozen=True)
class Limits:
    idle_minutes: float = 5
    standby_minutes: float = 30
    max_minutes: float = 120
    boot_timeout_minutes: float = 20

    @classmethod
    def from_env(cls) -> "Limits":
        def minutes(key: str, default: float) -> float:
            return float(os.environ.get(key) or default)

        return cls(
            idle_minutes=minutes("STT_IDLE_MINUTES", cls.idle_minutes),
            standby_minutes=minutes("STT_STANDBY_MINUTES", cls.standby_minutes),
            max_minutes=minutes("STT_MAX_MINUTES", cls.max_minutes),
            boot_timeout_minutes=minutes("STT_BOOT_TIMEOUT_MINUTES", cls.boot_timeout_minutes),
        )


def stop_reason(
    now: float,
    booted_at: float,
    ready_at: float | None,
    last_transcription_at: float | None,
    limits: Limits,
) -> str | None:
    """Why the instance must stop now, or None while it is still needed. Times in seconds."""
    if now - booted_at >= limits.max_minutes * 60:
        return "max_uptime"
    if ready_at is None:
        return "boot_failed" if now - booted_at >= limits.boot_timeout_minutes * 60 else None
    if last_transcription_at is None or last_transcription_at < ready_at:
        return "never_used" if now - ready_at >= limits.standby_minutes * 60 else None
    if now - last_transcription_at >= limits.idle_minutes * 60:
        return "idle"
    return None


def transcription_times(log: str) -> list[float]:
    """The instants of the transcription requests in ``docker logs --timestamps`` output."""
    times = []
    for line in log.splitlines():
        if TRANSCRIPTION_REQUEST not in line:
            continue
        stamp = line.split(" ", 1)[0]
        try:
            times.append(parse_docker_timestamp(stamp))
        except ValueError:
            continue
    return times


def parse_docker_timestamp(stamp: str) -> float:
    """``2026-12-21T13:05:00.123456789Z`` (nanoseconds, which datetime does not take)."""
    stamp = stamp.removesuffix("Z")
    whole, _, fraction = stamp.partition(".")
    parsed = datetime.fromisoformat(whole).replace(tzinfo=UTC)
    return parsed.timestamp() + (float(f"0.{fraction}") if fraction.isdigit() else 0.0)


def session_cost(seconds: float, hourly_usd: float) -> float:
    return max(seconds, MINIMUM_BILLED_SECONDS) / 3600 * hourly_usd


def session_row(
    booted_at: float, ended_at: float, hourly_usd: float, reason: str, transcriptions: int | None
) -> dict[str, str]:
    seconds = ended_at - booted_at
    return {
        "started_at": iso(booted_at),
        "ended_at": iso(ended_at),
        "minutes": f"{seconds / 60:.1f}",
        "cost_usd": f"{session_cost(seconds, hourly_usd):.4f}",
        "hourly_usd": f"{hourly_usd:.3f}",
        "reason": reason,
        "transcriptions": "" if transcriptions is None else str(transcriptions),
    }


def iso(instant: float) -> str:
    return datetime.fromtimestamp(instant, UTC).isoformat(timespec="seconds")


# ------------------------------------------------------------------ on the instance --
def booted_at() -> float:
    for line in Path("/proc/stat").read_text().splitlines():
        if line.startswith("btime "):
            return float(line.split()[1])
    raise RuntimeError("no btime in /proc/stat")


def read(name: str) -> str | None:
    path = RUN_DIR / name
    return path.read_text().strip() if path.exists() else None


def write(name: str, value: str) -> None:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    (RUN_DIR / name).write_text(value + "\n")


def set_state(state: str) -> None:
    write("state", state)
    if state == READY:
        write("ready_at", str(time.time()))
    print(f"[watchdog] state: {state}", flush=True)


def transcriptions_since(instant: float) -> list[float] | None:
    """None if the log cannot be read (Docker already stopped, no container)."""
    result = subprocess.run(  # noqa: S603 (fixed command, no user input)
        ["docker", "logs", "--timestamps", "--since", str(int(instant)), CONTAINER],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    return [t for t in transcription_times(result.stdout + result.stderr) if t >= instant]


def check() -> None:
    now = time.time()
    ready = read("ready_at")
    ready_at = float(ready) if ready else None
    times = transcriptions_since(ready_at) if ready_at is not None else None
    last = max(times) if times else None
    reason = stop_reason(now, booted_at(), ready_at, last, Limits.from_env())
    if reason is None:
        return
    write("stop_reason", reason)
    set_state(STOPPING)
    print(f"[watchdog] stopping the instance: {reason}", flush=True)
    subprocess.run(["shutdown", "-h", "now"], check=False)  # noqa: S603, S607


def end_session() -> None:
    started = booted_at()
    ready = read("ready_at")
    times = transcriptions_since(float(ready)) if ready else []
    row = session_row(
        started,
        time.time(),
        float(os.environ.get("STT_HOURLY_USD") or 0.526),
        read("stop_reason") or "external",
        None if times is None else len(times),
    )
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    sessions = DATA_DIR / "sessions.csv"
    new = not sessions.exists()
    with sessions.open("a", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=SESSION_FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(row)
    print(f"[watchdog] session: {row}", flush=True)


def main(argv: list[str]) -> None:
    match argv:
        case ["set-state", state]:
            set_state(state)
        case ["state"]:
            print(read("state") or STARTING)
        case ["check"]:
            check()
        case ["end-session"]:
            end_session()
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
