"""The GPU stops itself when it is no longer needed and leaves what each session cost
(AGI-164): idle after the daily, never used, boot failed or on for too long."""

import csv
from pathlib import Path

import pytest

from stt.instance import watchdog
from stt.instance.watchdog import Limits, session_cost, stop_reason, transcription_times

MINUTE = 60.0
BOOTED = 1_000_000.0
READY = BOOTED + 3 * MINUTE  # model loaded and warm three minutes after the boot
LIMITS = Limits(idle_minutes=5, standby_minutes=30, max_minutes=120, boot_timeout_minutes=20)


def _reason(now: float, ready_at: float | None = READY, last: float | None = None) -> str | None:
    return stop_reason(now, BOOTED, ready_at, last, LIMITS)


def test_during_the_daily_the_instance_stays_on() -> None:
    assert _reason(now=READY + 20 * MINUTE, last=READY + 18 * MINUTE) is None


def test_five_minutes_without_transcribing_after_the_daily_stop_it() -> None:
    assert _reason(now=READY + 25 * MINUTE, last=READY + 20 * MINUTE) == "idle"
    assert _reason(now=READY + 25 * MINUTE - 1, last=READY + 20 * MINUTE) is None


def test_waiting_for_the_daily_to_start_does_not_stop_it() -> None:
    assert _reason(now=READY + 29 * MINUTE) is None


def test_a_daily_that_never_started_stops_it_after_the_standby_time() -> None:
    assert _reason(now=READY + 30 * MINUTE) == "never_used"


def test_the_warmup_transcription_before_ready_does_not_count_as_use() -> None:
    assert _reason(now=READY + 30 * MINUTE, last=READY - 1) == "never_used"


def test_a_model_that_never_gets_ready_stops_it_after_the_boot_timeout() -> None:
    assert _reason(now=BOOTED + 19 * MINUTE, ready_at=None) is None
    assert _reason(now=BOOTED + 20 * MINUTE, ready_at=None) == "boot_failed"


def test_two_hours_on_stop_it_even_in_the_middle_of_a_daily() -> None:
    assert _reason(now=BOOTED + 120 * MINUTE, last=BOOTED + 120 * MINUTE - 1) == "max_uptime"


def test_the_limits_come_from_the_environment_or_their_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STT_IDLE_MINUTES", "8")
    monkeypatch.setenv("STT_STANDBY_MINUTES", "")
    monkeypatch.delenv("STT_MAX_MINUTES", raising=False)

    assert Limits.from_env() == Limits(idle_minutes=8, standby_minutes=30, max_minutes=120)


def test_the_transcription_requests_are_read_from_the_speaches_access_log() -> None:
    log = "\n".join(
        [
            "2026-12-21T13:00:00.000000000Z INFO: Started server process [1]",
            '2026-12-21T13:00:05.250000000Z INFO: 172.18.0.3:5 - "POST /v1/audio/transcriptions'
            ' HTTP/1.1" 200 OK',
            '2026-12-21T13:00:06.000000000Z INFO: 172.18.0.3:5 - "GET /api/ps HTTP/1.1" 200 OK',
            'garbage "POST /v1/audio/transcriptions HTTP/1.1" 200 OK',
            '2026-12-21T13:04:00Z INFO: 172.18.0.3:5 - "POST /v1/audio/transcriptions HTTP/1.1"'
            " 200 OK",
        ]
    )

    times = transcription_times(log)

    assert times == [1_797_858_005.25, 1_797_858_240.0]


@pytest.mark.parametrize(
    ("seconds", "cost"),
    [(20 * MINUTE, 0.526 / 3), (3600.0, 0.526), (10.0, 0.526 / 60)],
)
def test_a_session_costs_its_seconds_at_the_hourly_rate_with_one_billed_minute_minimum(
    seconds: float, cost: float
) -> None:
    assert session_cost(seconds, 0.526) == pytest.approx(cost)


def test_each_session_is_appended_to_the_sessions_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    run_dir, data_dir = tmp_path / "run", tmp_path / "data"
    monkeypatch.setattr(watchdog, "RUN_DIR", run_dir)
    monkeypatch.setattr(watchdog, "DATA_DIR", data_dir)
    monkeypatch.setattr(watchdog, "booted_at", lambda: BOOTED)
    monkeypatch.setattr(watchdog.time, "time", lambda: BOOTED + 24 * MINUTE)
    monkeypatch.setattr(watchdog, "transcriptions_since", lambda _instant: [1.0, 2.0, 3.0])
    monkeypatch.setenv("STT_HOURLY_USD", "0.526")
    watchdog.write("ready_at", str(READY))
    watchdog.write("stop_reason", "idle")

    watchdog.end_session()
    watchdog.end_session()

    rows = list(csv.DictReader((data_dir / "sessions.csv").open()))
    assert len(rows) == 2
    assert rows[0] == {
        "started_at": "1970-01-12T13:46:40+00:00",
        "ended_at": "1970-01-12T14:10:40+00:00",
        "minutes": "24.0",
        "cost_usd": "0.2104",
        "hourly_usd": "0.526",
        "reason": "idle",
        "transcriptions": "3",
    }


def test_a_shutdown_from_outside_is_recorded_as_external_even_without_the_log(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(watchdog, "RUN_DIR", tmp_path / "run")
    monkeypatch.setattr(watchdog, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(watchdog, "booted_at", lambda: BOOTED)
    monkeypatch.setattr(watchdog.time, "time", lambda: BOOTED + 24 * MINUTE)
    monkeypatch.setattr(watchdog, "transcriptions_since", lambda _instant: None)
    watchdog.write("ready_at", str(READY))

    watchdog.end_session()

    row = next(csv.DictReader((tmp_path / "data" / "sessions.csv").open()))
    assert row["reason"] == "external"
    assert row["transcriptions"] == ""


def test_a_session_that_never_got_ready_transcribed_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(watchdog, "RUN_DIR", tmp_path / "run")
    monkeypatch.setattr(watchdog, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(watchdog, "booted_at", lambda: BOOTED)
    monkeypatch.setattr(watchdog.time, "time", lambda: BOOTED + 20 * MINUTE)
    watchdog.write("stop_reason", "boot_failed")

    watchdog.end_session()

    row = next(csv.DictReader((tmp_path / "data" / "sessions.csv").open()))
    assert (row["reason"], row["transcriptions"]) == ("boot_failed", "0")


def test_the_state_goes_through_loading_to_ready_and_ready_marks_the_instant(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(watchdog, "RUN_DIR", tmp_path)
    monkeypatch.setattr(watchdog.time, "time", lambda: READY)

    watchdog.main(["state"])
    watchdog.main(["set-state", "Cargando modelo"])
    watchdog.main(["state"])
    watchdog.main(["set-state", "Listo"])
    watchdog.main(["state"])

    printed = [line for line in capsys.readouterr().out.splitlines() if "[watchdog]" not in line]
    assert printed == ["Encendiendo", "Cargando modelo", "Listo"]
    assert float(watchdog.read("ready_at") or 0) == READY


def test_check_stops_the_instance_when_the_daily_is_over(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    commands: list[list[str]] = []
    monkeypatch.setattr(watchdog, "RUN_DIR", tmp_path)
    monkeypatch.setattr(watchdog, "booted_at", lambda: BOOTED)
    monkeypatch.setattr(watchdog.time, "time", lambda: READY + 40 * MINUTE)
    monkeypatch.setattr(
        watchdog,
        "transcriptions_since",
        lambda _instant: [READY + 10 * MINUTE, READY + 20 * MINUTE],
    )
    monkeypatch.setattr(watchdog.subprocess, "run", lambda command, **_: commands.append(command))
    watchdog.write("ready_at", str(READY))

    watchdog.check()

    assert commands == [["shutdown", "-h", "now"]]
    assert watchdog.read("stop_reason") == "idle"
    assert watchdog.read("state") == "Apagando"


def test_check_leaves_the_instance_on_during_the_daily(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    commands: list[list[str]] = []
    monkeypatch.setattr(watchdog, "RUN_DIR", tmp_path)
    monkeypatch.setattr(watchdog, "booted_at", lambda: BOOTED)
    monkeypatch.setattr(watchdog.time, "time", lambda: READY + 12 * MINUTE)
    monkeypatch.setattr(watchdog, "transcriptions_since", lambda _instant: [READY + 10 * MINUTE])
    monkeypatch.setattr(watchdog.subprocess, "run", lambda command, **_: commands.append(command))
    watchdog.write("ready_at", str(READY))

    watchdog.check()

    assert commands == []
