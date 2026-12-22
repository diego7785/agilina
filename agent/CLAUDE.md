## Para agentes que trabajan en agent/

El worker de LiveKit Agents: todo lo que ocurre durante la ceremonia. Las reglas comunes están en
[CLAUDE.md](../CLAUDE.md); cómo entra, espera y habla Agilina, en
[ciclo-de-vida-del-agente.md](../docs/ciclo-de-vida-del-agente.md); y lo que cruza con la API, en
[contrato-worker-api.md](../docs/contrato-worker-api.md). Las pruebas viven en `tests/agent/`.

La facilitación por turnos (`domain/facilitation.py`) existe como máquina de estados. La sala la crea
con el contexto y `RoomJob.start_daily` la inicia: desde ahí se transcribe cada micrófono del roster
(`application/live_transcription.py`) y, al terminar el trabajo, se entrega la transcripción
(AGI-120). Hoy solo la inicia el disparador de desarrollo en local; el botón llega con AGI-71,
sobre los controles de AGI-65, y los turnos, con AGI-73 y siguientes.

## Límites

- **Sin base de datos, sin código de la API y sin LLM.** `import-linter` impide los dos primeros;
  el tercero es AD-19.
- El dominio no importa `livekit` ni `httpx`. Un proveedor nuevo es un adaptador del puerto
  (`Transcriber`, `SpeechSynthesizer`, `SpeechCapture`), elegido en `main.py`.
- **Permisos mínimos en la sala:** escuchar, publicar su voz y actualizar su estado. Ampliarlos es
  una decisión, no un arreglo.
- **Los detectores de LiveKit y la grabación siguen apagados de forma explícita** (AD-32), sin
  confiar en los valores por defecto de la librería.
- Una sola copia del worker por proyecto de LiveKit: con dos, cualquiera toma la sala.

## Qué dice Agilina

- Solo **plantillas** de `shared/src/agilina_shared/i18n.py`, en español y en inglés. Dependen del
  estado de la ceremonia, no de lo que alguien dijo.
- No repregunta por un reporte incompleto, no parafrasea y no contesta a lo que no sea una palabra
  clave.
- Si la voz falla o tarda más de 5 s, la frase aparece por escrito y la reunión sigue. El registro
  no puede decir que habló si no se oyó.

## La ceremonia

- **En espera no se transcribe ni se guarda nada.** La daily inicia con un botón, nunca por voz:
  las palabras clave se buscan en el texto ya transcrito, y antes de iniciar no hay texto.
- **Terminar el turno y cerrar tienen dos vías**, botón y palabra clave. La palabra clave exige
  decir «Agilina», se compara por similitud fonética y no usa el LLM.
- **Cerrar por voz es solo del Administrador:** la comparación fonética admite falsos positivos y
  el cierre no se puede deshacer.
- Cada quien termina su propio turno; el Administrador, el de cualquiera. Siempre se valida contra
  el roster.
- **El texto se atribuye por la pista de audio de la que salió**, nunca por quién tiene la palabra
  cuando llega: una transcripción tardía es de quien la dijo (AD-15).
- **Al terminar un turno se espera el texto final** del último segmento antes de seguir.
- Si quien habla se desconecta, la palabra pasa al siguiente; la sesión no se cae.
- Los umbrales llegan en el contexto y son configurables: X = 10 s de silencio antes de preguntar
  e Y = 30 s sin respuesta antes de dar el turno por trabado. No los fijes en el código.
- La ceremonia termina sola cuando todos hablaron.

## Tiempos de referencia

Del spike de voz, para reconocer una regresión: voz a texto ≈ 1,1 s en GPU, inicio de la voz
≈ 0,5 s (criterio: menos de 2 s) y respuesta completa ≈ 2 s (límite: 5 s, ideal: 3 s). En CPU la
transcripción tarda más de 3 s: no midas latencia ahí.
