# AD-34: segmentar el audio de cada micrófono con el VAD local de livekit-agents

- **Estado:** propuesta (pasa a aceptada al integrarse este PR)
- **Fecha:** 2026-12-22
- **Deciden:** Diego, Angélica
- **Historia:** AGI-120 (subtarea AGI-168)

## Contexto

AGI-120 pide transcribir en vivo lo que dice cada participante de la daily, con un retraso de 3 a
5 s, por segmentos con resultado parcial y final, y atribuido por el canal de audio de cada
persona. Para eso hay que cortar el audio continuo de cada micrófono en segmentos:

- El puerto `Transcriber` recibe **segmentos completos** (un WAV) y speaches los transcribe con
  `stream=true` ([AD-33](0033-servir-la-transcripcion-con-speaches-en-una-gpu-bajo-demanda.md)).
  speaches no da parciales mientras la persona sigue hablando: solo mientras decodifica un
  segmento ya cerrado.
- [AD-32](0032-no-enviar-audio-a-los-detectores-de-livekit-en-la-nube.md) prohíbe mandar el audio
  de la sala a los detectores de LiveKit en la nube y dejó el VAD local (Silero) para cuando la
  facilitación lo necesitara. Ese momento es este.
- livekit-agents 1.8.4, ya bloqueado en `uv.lock`, trae `livekit.agents.inference.VAD`: Silero
  corriendo **en el propio proceso** con `livekit-local-inference`, sin red. Se comprobó fuera de
  línea con `stt/warmup.wav`: una frase da un segmento.
- El costo variable es un requisito: el equipo son dos personas y la GPU se paga por hora.

## Decisión

Cada micrófono de un participante del roster se corta con **un stream propio de
`livekit.agents.inference.VAD`** (Silero local), alimentado con `rtc.AudioStream.from_participant`
a 16 kHz mono, con los **valores por defecto de la librería**. Cada fin de voz es un segmento
(`Utterance`) con su WAV y la identidad de la pista de la que salió, y va al `Transcriber`.

El VAD vive en un adaptador propio (`VadSpeechCapture`, detrás del puerto `SpeechCapture`) y
**nunca entra en la `AgentSession` de la voz**, que sigue con `vad=None` y `audio_input=False`.
No se crea ningún `inference.STT`, `TurnDetector` ni `AdaptiveInterruptionDetector`. Solo se
escucha a quien está en el roster y solo después de iniciar la daily.

## Alternativas descartadas

| Alternativa | Por qué no |
| --- | --- |
| Ventanas fijas (cortar cada N segundos) | Parte palabras por la mitad, empeora el texto de Whisper y manda silencio a la GPU. El retraso queda atado a N y no al fin de la frase |
| `webrtcvad` o `livekit-plugins-silero` | Son dependencias nuevas para lo mismo que ya trae livekit-agents con su inferencia local |
| Mandar el audio continuo a la API realtime de speaches | Cambia el contrato del puerto `Transcriber`, tiene la GPU ocupada todo el tiempo que alguien tenga el micrófono abierto y en 0.8.3 no da parciales (AD-33) |
| Los detectores de LiveKit en la nube, o `inference.STT` | Sacan el audio de la sala a un tercero (AD-32) |

## Consecuencias

- **Retraso.** El segmento se cierra tras `min_silence_duration` (0,25 s) de silencio: es el
  compromiso entre cortar a mitad de una pausa y esperar de más. Al retraso se suma la
  transcripción (≈ 1,1 s en la GPU, HU-01). Se mide en una ceremonia real (AGI-172) antes de
  ajustar nada.
- **Tamaño.** Un segmento guarda hasta `max_buffered_speech` (60 s) de voz; lo que siga después en
  el mismo segmento se pierde y livekit-agents lo avisa en el log. Con 0,25 s de silencio, un
  monólogo de un minuto sin pausas es raro.
- **Relleno.** El WAV lleva 0,5 s de audio antes del inicio de la voz (`prefix_padding_duration`),
  para no cortar la primera sílaba.
- **CPU.** Cada micrófono seguido es un stream con su propio hilo de inferencia en el proceso del
  trabajo. Silero procesa ventanas de 32 ms en una fracción de ese tiempo; si va más lento que el
  tiempo real, livekit-agents lo registra como `VAD inference is slower than realtime`.
- **Privacidad.** El audio solo sale hacia el servicio de transcripción propio (AD-33). En espera
  no se abre ningún stream.
- **Cómo se verifica.** `tests/agent/unit/infrastructure/test_vad_speech_capture.py` corre el VAD
  real, sin red, sobre `stt/warmup.wav`; `test_speech_synthesizers.py` sigue comprobando que la
  sesión de voz no tiene VAD ni toma el audio de la sala.
- **Revertir es barato:** es un adaptador detrás de un puerto, elegido en `main.py`.
