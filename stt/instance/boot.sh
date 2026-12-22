#!/usr/bin/env bash
# Brings the transcription service up on every boot of the GPU instance (AGI-163, AGI-164).
# ExecStart of agilina-stt.service. The state goes "Encendiendo" (until this runs) →
# "Cargando modelo" → "Listo", or "Error" if the model never answered: then the watchdog
# stops the instance after STT_BOOT_TIMEOUT_MINUTES instead of leaving it burning money.
# It always exits 0: a failed oneshot unit would skip its ExecStop, and the session would
# go unrecorded. The failure is in the state and in the journal.
set -uo pipefail

HOME_DIR=/opt/agilina-stt
COMPOSE=(docker compose -f "$HOME_DIR/compose.gpu.yml" --env-file "$HOME_DIR/stt.env")
WATCHDOG=(python3 "$HOME_DIR/instance/watchdog.py")

"${WATCHDOG[@]}" set-state "Cargando modelo"
"${COMPOSE[@]}" up -d stt || { "${WATCHDOG[@]}" set-state Error; exit 0; }

# The warmup waits for speaches, downloads the model the first time (turbo: ~1.6 GB) and
# loads it with a short transcription. Retried once: the first boot can lose the download.
for attempt in 1 2; do
	if "${COMPOSE[@]}" run --rm stt-warmup; then
		"${WATCHDOG[@]}" set-state Listo
		exit 0
	fi
	echo "[boot] warmup attempt $attempt failed"
done
"${WATCHDOG[@]}" set-state Error
exit 0
