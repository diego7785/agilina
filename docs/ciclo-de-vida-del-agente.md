# Ciclo de vida del agente

Cómo llega Agilina a la sala de una ceremonia, qué hace mientras espera, cómo se entera la web de
su estado y qué pasa cuando no llega (AGI-62), cómo habla y qué pasa cuando su voz falla
(AGI-69), cómo recibe los controles de la sala y avisa el estado de la ceremonia (AGI-65, detalle
en [protocolo-sala.md](protocolo-sala.md)), y cómo transcribe la daily una vez iniciada, qué pasa si
la transcripción no responde y cómo entrega la transcripción al cerrar (AGI-120, §10). Lo que el
worker le pide a la API está en
[contrato-worker-api.md](contrato-worker-api.md); por qué Agilina no manda audio a los detectores
de LiveKit en la nube, en
[AD-32](adr/0032-no-enviar-audio-a-los-detectores-de-livekit-en-la-nube.md), y por qué corta el
audio con el VAD local, en [AD-36](adr/0036-segmentar-el-audio-con-el-vad-local.md).

```
make agent ─► worker registrado en LiveKit (sin agent_name)
                │
la API crea la sala (CreateRoom, primer token)
                │
LiveKit despacha el trabajo ─► subproceso de esa ceremonia
                                 ├─ se une con AUDIO_ONLY
                                 ├─ pide el contexto a la API (una vez)
                                 ├─ publica agilina.state = standby | no_facilitation
                                 ├─ atiende el RPC agilina.control y manda la foto
                                 │  del estado de la ceremonia (tema agilina.ceremony)
                                 ├─ espera a la primera persona y saluda una vez
                                 ├─ queda en espera, sin transcribir
                                 │    … hasta que alguien inicia la daily (start_daily)
                                 ├─ transcribe el micrófono de cada participante del roster
                                 │    (si la transcripción cae: lo anuncia y no_facilitation)
                                 └─ al cerrarse la sala, entrega la transcripción completa
                                      (POST /v1/ceremonies/{id}/result)
```

## 1. Registro del worker

`make agent` levanta el servicio `agent` del compose (perfil `voice`), que corre
`python -m agilina_agent.main start`. Antes de registrarse, el worker reenvía una vez los resultados
que quedaron en disco sin que la API los aceptara (ver
[entorno-local.md](entorno-local.md#resultados-pendientes-del-worker)). Después abre una conexión
**saliente** a LiveKit con `AGILINA_LIVEKIT_URL`, `AGILINA_LIVEKIT_API_KEY` y
`AGILINA_LIVEKIT_API_SECRET`: no escucha en ningún puerto.

- **Modo `start`**, no `dev`: `dev` está deprecado, recarga el código y enciende por defecto los
  detectores en la nube (AD-32). `start` precalienta procesos para que el subproceso de una sala
  arranque rápido, escribe logs en `INFO` y **no se recarga solo**: después de cambiar `agent/src`
  hay que reiniciar el contenedor (`docker compose -f infra/docker-compose.yml --env-file .env
  restart agent`).
- **Carga:** con `start` el worker se declara no disponible cuando la carga de la máquina supera
  `load_threshold` (0,7 por defecto en livekit-agents). En un portátil muy cargado LiveKit puede
  dejar de despacharle salas; la web lo verá como «No disponible».
- **Sin `agent_name`:** el worker se registra sin nombre, así que LiveKit le despacha **toda sala
  nueva** del proyecto (despacho automático). Nadie tiene que invitar a Agilina.
- **Permisos** (`worker_options`, AGI-145): son los que LiveKit pone en el token del agente cuando
  le despacha una sala. El worker declara el mínimo que usa:

  | Permiso | Valor | Para qué |
  | --- | --- | --- |
  | `can_publish` | sí, solo la fuente `MICROPHONE` | La voz de Agilina; ni cámara ni pantalla |
  | `can_subscribe` | sí | Recibir el audio de la sala (en espera no se lee; tras iniciar la daily se transcribe, §10) |
  | `can_update_metadata` | sí | Publicar su atributo `agilina.state` |
  | `can_publish_data` | sí | Responder el RPC de los controles y publicar el estado de la ceremonia en el tema `agilina.ceremony` (AGI-65) |
  | `hidden` | no | Aparece en la sala, como participante de tipo agente |

  `WorkerPermissions` no ofrece `roomAdmin`, así que el agente nunca lo tiene: no silencia ni saca
  a nadie.

## 2. Despacho al crear la sala

La API crea la sala `<tenant>-<ceremony_id>` en LiveKit (`CreateRoom`, solo con el nombre) cuando
emite el primer token de la daily ([sala-y-emision-del-token.md](sala-y-emision-del-token.md)).
LiveKit despacha en ese momento un trabajo al worker registrado, emite el token del agente con los
permisos de arriba y el worker lanza un **subproceso dedicado a esa ceremonia** (`entrypoint`). Un
fallo en una sala no afecta a las demás.

El despacho ocurre **una vez por sala**: mientras la sala siga abierta LiveKit no vuelve a
despachar, aunque el subproceso haya caído. Si Agilina cae, vuelve en la siguiente sala.

## 3. El subproceso de la ceremonia

`RoomJob.run` (`agent/src/agilina_agent/presentation/room_job.py`):

1. **Se conecta** con `AutoSubscribe.AUDIO_ONLY`: nunca recibe video.
2. **Pide el contexto** a la API (`GET /v1/ceremonies/{id}/context`), con el tenant y la ceremonia
   que salen del nombre de la sala. Es una sola petición, **sin reintento**: cualquier fallo, o una
   sala que no se llama como una ceremonia, deja la ceremonia sin facilitación.
3. **Publica su estado** en el atributo `agilina.state`: `standby` con contexto, `no_facilitation`
   sin él.
4. **Espera a la primera persona** (`wait_for_participant`, una sola vez): la API crea la sala justo
   antes de que la persona entre y el agente puede llegar primero. Así nunca saluda a una sala
   vacía, y saluda **una vez por sala**, no cada vez que alguien entra.
5. **Saluda** por voz:
   - con contexto, `standby_greeting` en el idioma del equipo (`context.language`), con el día N de
     M del sprint, e invita a pulsar «Iniciar reunión diaria»;
   - sin contexto, `context_unavailable` en el idioma por defecto del worker
     (`AGILINA_DEFAULT_LANGUAGE`): no va a facilitar y pueden continuar sin ella.

   Las plantillas están en `shared/src/agilina_shared/i18n.py`. La voz es real con
   `AGILINA_ELEVENLABS_API_KEY` (`ElevenLabsSynthesizer`, §9); sin llave es simulada
   (`RecordingSynthesizer`) y el texto sale en el log del worker como `[simulated voice · es] …`.
   Si la voz real no suena en 5 s o ElevenLabs la rechaza, el saludo se publica por escrito en
   `agilina.text` (§6), se registra el motivo y la reunión sigue.

## 4. En espera, sin transcribir, hasta que inicia la daily

En `standby` Agilina está suscrita al audio de la sala, pero **no lo lee**:

- el transcriptor (`SpeachesTranscriber`) y la captura de voz (`VadSpeechCapture`) se inyectan en
  `RoomJob` y en espera nunca se llaman: no se abre ningún stream de audio ni de VAD, no hay
  peticiones al servicio de transcripción ni consumo de GPU;
- la `AgentSession` de la voz solo habla: sin STT, sin LLM, `vad=None`, `audio_input=False`,
  fin de turno manual e interrupciones apagadas (AD-32);
- la sesión se abre con `record=False`: LiveKit no graba nada, aunque el proyecto lo tenga
  habilitado.

Nada de lo que se dice antes de iniciar la ceremonia se transcribe, se guarda ni se registra.

Desde AGI-65 Agilina atiende los controles de la sala (el RPC `agilina.control`): valida al emisor
contra el roster y su rol, y responde con el resultado. Mientras ninguna historia implemente un
control, un control válido se responde `not_available`; «Iniciar reunión diaria» llega con AGI-71.
Con el contexto, al entrar manda a todos la foto del estado de la ceremonia (`waiting`) y después a
cada persona que entra ([protocolo-sala.md](protocolo-sala.md)).

### Iniciar la daily

`RoomJob.start_daily(ctx, room_identity)` es **la única entrada a la daily**. Valida al emisor con
la máquina de facilitación (`FacilitationMachine.start`: hoy solo el Administrador del roster; un
segundo inicio no cambia nada), crea el registro de la ceremonia (`CeremonyRecord`, con la hora de
inicio en UTC), empieza a transcribir (§10) y dice la plantilla `greeting` en el idioma del
equipo. A la sala le avisa el estado de la ceremonia con la fase `in_progress`; el atributo
`agilina.state` sigue en `standby`.

Mientras no exista el botón «Iniciar reunión diaria» (AGI-71), la llama un **disparador de
desarrollo**: con `AGILINA_DEV_START_DAILY_AFTER_SECONDS=N` en el `.env`, el agente inicia la daily
N segundos después de su saludo de espera, en nombre del primer Administrador del roster, y lo
deja en el log como `Development trigger: starting the daily …` (WARNING). Solo vale con
`AGILINA_ENVIRONMENT=local`; en otro entorno se ignora y el log lo avisa al despachar cada sala.
Sin la variable, la daily no inicia nunca. No es una regla de producto sobre quién inicia la daily,
que sigue por decidir. Cuando llegue AGI-71, el manejador del control `start_daily` (AGI-65)
llamará al mismo `start_daily` con la identidad firmada de quien pulsó, y el disparador se retira.

## 5. Fallo y salida

- **Si Agilina no llega**, o cae antes de decir su estado, la web no se bloquea: la tarjeta
  «Estado de Agilina» dice «Llegando…» y, **30 s** después de que la persona quedó conectada
  (`AGILINA_ARRIVAL_BUDGET_MS`), pasa a «No disponible» con el aviso «Agilina no pudo unirse; la
  reunión puede continuar sin ella». Si después llega con un estado, la tarjeta pasa a ese estado.
  Si sale de la sala después de quedar en espera, la tarjeta pasa a «No disponible» con el aviso
  y no vuelve en esa sala: LiveKit despacha una sola vez por sala (§2).
- **Si el subproceso falla** (por ejemplo, LiveKit rechaza la conexión), LiveKit termina el trabajo
  y corre sus *shutdown callbacks*: se cierran el cliente HTTP de la API, el del transcriptor y,
  con voz real, la sesión de ElevenLabs. Las personas siguen en la sala.
- **Salida normal:** el subproceso vive mientras viva la sala. La API crea la sala sin
  `empty_timeout`, así que LiveKit la cierra con su valor por defecto cuando se vacía; con eso
  termina el trabajo y corren los mismos *shutdown callbacks*.
- **Entrega al cerrar (AGI-120):** si la daily se inició, el trabajo entrega su resultado **una
  vez**, al terminar. Es un **solo** *shutdown callback*, en orden: `RoomJob.finish()` deja de
  capturar, espera hasta 3 s (`FINALS_GRACE_SECONDS`) el texto final de los segmentos ya enviados,
  arma el `CeremonyResult` y lo entrega con `POST /v1/ceremonies/{id}/result`; después se cierran
  el transcriptor y el cliente de la API. Va en un solo callback porque LiveKit corre los
  *shutdown callbacks* a la vez: separados, el cliente HTTP podría cerrarse antes de entregar. Se
  registra antes de unirse a la sala, así que un fallo al unirse también cierra lo abierto (y no
  entrega nada). La entrega guarda el resultado en disco antes del primer intento; si LiveKit
  mata el proceso al vencer su `shutdown_process_timeout` (10 s por defecto), el worker lo reenvía
  idéntico al arrancar ([contrato-worker-api.md](contrato-worker-api.md)). Un fallo de la entrega
  se registra sin el contenido y no impide cerrar los clientes. En espera no se entrega nada.

## 6. Contrato con la web: `agilina.state`

Agilina publica su estado como **atributo de participante**, no como mensaje: es estado, no un
evento, y quien entra tarde lo lee de la presencia. El estado **de la ceremonia** (fase y turno) no
va aquí: va por el tema `agilina.ceremony` ([protocolo-sala.md](protocolo-sala.md)).

| Clave | Valor | Lo publica | La web muestra |
| --- | --- | --- | --- |
| `agilina.state` | `standby` | El agente, con contexto | «En espera» |
| `agilina.state` | `no_facilitation` | El agente, sin contexto, o en modo degradado cuando la transcripción no responde (§10) | «Sin facilitación» |
| — | sin atributo, dentro del plazo | — | «Llegando…» |
| — | sin atributo, plazo vencido | — | «No disponible» y el aviso |
| `agilina.text` | la última frase que su voz no pudo decir | El agente, cuando ElevenLabs falla o no suena en 5 s | «Agilina no pudo hablar y lo dejó por escrito:» y la frase, en una región `aria-live` |
| `agilina.text` | vacío | El agente, cuando su voz vuelve a sonar | Nada: el texto viejo desaparece |

- Cada clave vive en dos constantes, una en cada desplegable: `STATE_ATTRIBUTE` y
  `TEXT_ATTRIBUTE` en `agent/src/agilina_agent/presentation/room_job.py`, y
  `AGENT_STATE_ATTRIBUTE` y `AGENT_TEXT_ATTRIBUTE` en
  `web/src/app/features/ceremonies/infrastructure/livekit-room.adapter.ts`. No hay catálogo
  compartido entre Python y TypeScript: un valor nuevo se agrega en los dos lados en el mismo
  cambio.
- La web solo cuenta el atributo de un participante **agente** (`participant.isAgent`) con un valor
  que conoce: una persona no puede falsear el estado de Agilina ni escribir como ella, y un valor
  desconocido se trata como si no hubiera llegado.
- `agilina.text` es estado, no un evento: quien entra tarde ve la última frase no dicha. Lleva una
  plantilla en el idioma del equipo (no es transcripción) y la web la muestra escapada, nunca como
  HTML. Usa el mismo permiso que `agilina.state` (`can_update_metadata`).
- Las claves `lk.*` (como `lk.agent.state`, que escribe `AgentSession`) son de LiveKit: no se usan
  ni se escriben como contrato propio.

## 7. Una sola copia por entorno

LiveKit **reparte las salas entre todos los workers registrados** en un proyecto con despacho
automático. Con dos copias encendidas contra las mismas claves, una ceremonia puede caer en el
worker equivocado (otra máquina, otra versión del código, el del spike de HU-01) sin que nadie lo
note. Por eso:

- **un proyecto de LiveKit por entorno y por desarrollador**: nadie comparte las claves de LiveKit
  de su `.env` con otra persona ni con otro entorno;
- **un solo servicio `agent`**, con `container_name: agilina-agent` fijo en el compose, que impide
  levantar una segunda copia con `--scale`;
- **no correr a la vez** el spike de voz, otro `make agent` (otro checkout, otra máquina) ni un
  worker a mano contra el mismo proyecto.

El `container_name` solo protege dentro de un compose: LiveKit no impide dos workers con las
mismas claves. Si algún día hace falta compartir un proyecto, el despacho se vuelve explícito
con un nombre de agente (`LIVEKIT_AGENT_NAME`, o `LIVEKIT_AGENT_NAME_OVERRIDE`, que livekit-agents
lee al registrarse); eso exige que la API lo despache al crear la sala y no se hace hoy.

## 8. Cómo se verifica

- **Registro:** `make logs s=agent` muestra el registro del worker y, por cada sala, `received job
  request` con `"agent_name": ""` y `"enable_recording": false`. Un `true` ahí quiere decir que el
  proyecto de LiveKit tiene la grabación habilitada; la sesión igual no graba (`record=False`), pero
  se revisa en la consola de LiveKit Cloud que la observabilidad del proyecto siga apagada: se
  enciende desde la consola sin cambiar código.
- **Saludo:** «Agilina joined room …» y, sin llave de ElevenLabs, la línea `[simulated voice · …]`
  con el saludo; con llave, las líneas de la voz de §9 («ElevenLabs started speaking in N ms …» y
  «ElevenLabs spoke N characters …»).
- **Transcripción:** `The daily of room … started`, una línea `Segment … final text N s after the
  end of speech` por segmento (§10) y, al cerrar, `Result of ceremony … delivered`. En modo
  degradado, `The transcription service did not answer segment …: degraded`.
- **Pruebas automáticas:** las de `tests/agent/` y las de la sala en Karma y en la e2e, descritas en
  [testing.md](testing.md#de-punta-a-punta). La verificación con varias personas está en
  [sala-y-emision-del-token.md](sala-y-emision-del-token.md#probar-la-sala-contra-livekit).

## 9. Voz de Agilina y consumo de ElevenLabs

Lo que dice Agilina sale de las plantillas (AD-19) y suena con ElevenLabs (AGI-69), en
`ElevenLabsSynthesizer` (`agent/src/agilina_agent/infrastructure/speech_synthesizers.py`).

- **Modelo y voz:** `eleven_v4_turbo` (`AGILINA_ELEVENLABS_MODEL`; `eleven_flash_v2_5` es la
  alternativa si el arranque se vuelve lento), con la voz predeterminada del plugin
  (`hpp4J3VqNfWAUOO0d1Us`) mientras `AGILINA_ELEVENLABS_VOICE_ES` y `…_VOICE_EN` estén vacías. El
  plan gratuito solo permite las voces predeterminadas: las de la *Voice Library* fallan con
  `paid_plan_required`.
- **Idioma:** antes de cada frase se fijan la voz y el código del idioma del equipo (`es`, `en`),
  que obliga al modelo a pronunciar y normalizar en ese idioma. El idioma sale del contexto, que se
  pide una vez por sala: si el equipo cambia de idioma, la siguiente ceremonia ya habla en el nuevo.
- **Latencia (criterio: menos de 2 s):** se mide desde que el agente decide la frase hasta que la
  sesión pasa a `speaking`, es decir, hasta que el primer audio está en la pista de la sala. Queda en
  el log como `ElevenLabs started speaking in N ms in room … (es)`, en `WARNING` si pasa de 2 s. El
  tiempo hasta el primer audio de ElevenLabs (TTFB, ≈ 0,5 s en el spike HU-01) va en la línea de
  consumo. Lo que tarda el audio en llegar a cada navegador depende de su red y no se mide aquí.
- **Cuando la voz no suena:** la sesión no reintenta (`max_retry=0`, conexión de 5 s). Si en
  **5 s** no hay audio, la frase se corta (con `interrupt(force=True)`, porque las interrupciones
  están apagadas por AD-32) y se muestra por escrito (§6). La sala sigue en todos los casos:

  | Respuesta de ElevenLabs | Motivo en el log | Nivel | En la sala |
  | --- | --- | --- | --- |
  | Audio en flujo | `started speaking in N ms` | INFO (WARNING si > 2 s) | Se oye |
  | 401, llave inválida | `rejected the API key` | ERROR | La frase por escrito |
  | 429, o `quota_exceeded` / `too_many_concurrent_requests` en el WebSocket | `quota or rate limit … after N characters (≈ C credits)` | WARNING | La frase por escrito |
  | 5xx, otro código u otro error (`paid_plan_required`) | `did not speak … (provider_error)` | WARNING | La frase por escrito |
  | Sin audio en 5 s | `did not speak … (timeout)` | WARNING | La frase por escrito |

  Después de cuatro fallos seguidos `AgentSession` se cierra sola; la siguiente frase abre otra, así
  que si el servicio vuelve, Agilina vuelve a hablar y el texto escrito desaparece.
- **Consumo:** `eleven_v4_turbo` y `eleven_flash_v2_5` cobran **0,5 créditos por carácter**. Cada
  frase deja `ElevenLabs spoke N characters (≈ C credits), first audio from ElevenLabs in N ms`, y
  al cerrar la sala, `ElevenLabs used N characters (≈ C credits) in room …`. Para ver lo gastado:
  `make logs s=agent | grep "ElevenLabs used"`. El saldo del mes se ve en la cuenta de ElevenLabs
  (*Subscription* o *Usage*).
- **Cupo (confirmado el 2026-10-28, AGI-155):** el plan gratuito trae **10.000 créditos al mes por
  cuenta**. Angélica y Diego tienen cada uno su cuenta y su llave. Con ≈ 160 créditos por daily de 6
  personas (estimación U6 del spike: ≈ 315 caracteres), caben **≈ 62 dailies al mes por cuenta**;
  una daily por día hábil (≈ 22 al mes) usa ≈ 3.520 créditos, el 35 % del cupo. Si el cupo se agota,
  Agilina sigue en la sala y sus frases salen por escrito hasta que se renueve.
- **La llave:** solo en el `.env` de cada desarrollador (`AGILINA_ELEVENLABS_API_KEY`), que git
  ignora. El worker la lee como `SecretStr`: no aparece en logs ni en `repr`. Se crea en
  elevenlabs.io → *Developers* → *API Keys*; si la cuenta lo permite, conviene restringirla a *Text
  to Speech* y ponerle un límite de créditos.

## 10. Transcripción en vivo (AGI-120)

Desde que la daily inicia (§4) hasta que el trabajo termina (§5), Agilina transcribe lo que dice
cada participante. El flujo vive en `LiveTranscription`
(`agent/src/agilina_agent/application/live_transcription.py`).

- **Una captura por micrófono.** Al iniciar la daily se sigue a cada participante **del roster** que
  ya está en la sala, y después a cada uno que entra. Agilina, otros agentes y quien no está en el
  roster nunca se capturan: su audio no llega al servicio. `VadSpeechCapture` abre la pista del
  micrófono de esa persona a 16 kHz mono y la pasa por un stream propio del VAD local de
  livekit-agents (Silero, en el proceso, sin red,
  [AD-36](adr/0036-segmentar-el-audio-con-el-vad-local.md)). Si la persona sale, su captura se
  cierra; si vuelve, se abre otra.
- **Segmentos.** Cada fin de voz del VAD (0,25 s de silencio) es un segmento (`Utterance`): el WAV
  de lo dicho, la identidad de la pista y los instantes de inicio y fin de la voz. El worker le pone
  su identificador, `<room_identity>-<n>`, y lo manda al servicio de transcripción (speaches,
  [AD-33](adr/0033-servir-la-transcripcion-con-speaches-en-una-gpu-bajo-demanda.md)) en una tarea
  propia: un segmento lento no frena al VAD ni a otra persona.
- **Parcial y final.** Mientras speaches decodifica, cada parcial reemplaza al anterior en memoria
  (`LiveTranscription.partials`); el final lo reemplaza y queda en el registro de la ceremonia.
  Los parciales **nunca salen del worker**: no se registran en el log, no se muestran en la sala y no
  van a la API. Un final vacío (un segmento sin palabras) no se guarda.
- **Atribución por pista.** El texto se atribuye a la identidad capturada con el audio, nunca a
  quien tiene la palabra cuando llega: una transcripción tardía es de quien la dijo (AD-15). El
  `user_id` sale del roster por `room_identity`.
- **Habla solapada (AGI-67).** Si varias personas hablan a la vez, cada micrófono tiene su captura y
  cada segmento su tarea de transcripción, así que ninguna voz espera a otra ni se mezcla con ella:
  cada final queda con la identidad de su pista y sus propios tiempos, aunque los intervalos se
  crucen. Lo que llega a la API y cómo se guarda está en
  [atribución por hablante](contrato-worker-api.md#atribución-por-hablante-agi-67) y
  [la transcripción guardada](contrato-worker-api.md#la-transcripción-guardada).
- **Una sola línea de tiempo.** `start_ms` y `end_ms` son milisegundos desde que inició la daily
  (`started_at` del resultado), para todos; lo dicho antes del inicio queda en 0.
- **Retraso (AGI-172).** Cada final deja en el log `Segment <id>: final text N s after the end of
  speech`: el segmento y los segundos desde el fin de la voz hasta el texto final, **nunca el
  texto**. Pasa a `WARNING` por encima de 5 s (criterio de AGI-120: de 3 a 5 s, objetivo 3 s).
- **Un segmento sin respuesta no es el servicio caído.** El adaptador lanza
  `TranscriptionUnavailableError` también por un 503 pasajero, un evento mal formado o un segmento
  largo que agota los 10 s de lectura en CPU. Por eso, cuando un segmento falla así, el worker
  pregunta al servicio si está listo (`Transcriber.is_available`, `GET /health` y `GET /api/ps`):
  si lo está, ese segmento se pierde (el log dice `Segment … was lost`, nunca el texto) y la daily
  sigue transcribiéndose. Un error inesperado de un segmento también lo pierde solo a él.
- **Modo degradado.** Si tras un segmento sin respuesta el servicio tampoco dice estar listo,
  Agilina deja de capturar (no se manda más audio), la máquina pasa a `DEGRADED`, el registro
  guarda el instante, `agilina.state` pasa a `no_facilitation` (la web muestra «Sin facilitación»),
  la sala recibe la fase `degraded` y Agilina dice la plantilla `degraded` en el idioma del equipo («… Continúen sin mí»); si su voz
  falla, la frase sale por escrito en `agilina.text`. La sala, las personas y el trabajo siguen
  hasta que la sala se cierra, y el resultado se entrega igual, con estado `degraded` y lo que ya
  se había transcrito antes de la caída. AGI-120 **no recupera** la transcripción en esa daily: no
  se sondea el servicio ni se anuncia su regreso, y por eso la plantilla ya no promete «yo aviso
  cuando vuelva». Si debe haber recuperación está **por decidir**; se propone como ticket aparte.
  El detalle que va en el resultado es una frase fija, nunca la respuesta del servicio.
- **Al cerrar.** Ver §5: se espera el final de los segmentos en curso y se entrega una vez.

### Medir el retraso (AGI-172, manual)

La medición del criterio 1 se hace en una ceremonia real, no en las pruebas:

1. Encender la GPU (`stt/gpu.sh`, [AD-33](adr/0033-servir-la-transcripcion-con-speaches-en-una-gpu-bajo-demanda.md))
   y apuntar `AGILINA_STT_URL` a ella. **No se mide en CPU**: ahí la transcripción sola tarda más
   de 3 s.
2. En el `.env`, `AGILINA_ENVIRONMENT=local` y `AGILINA_DEV_START_DAILY_AFTER_SECONDS` (por
   ejemplo, 10). `make agent`.
3. Dos personas entran a la daily desde dispositivos distintos, cada una con audífonos (para que
   el micrófono de una no recoja la voz de la otra), y hablan por turnos y también encima.
4. Leer las líneas de retraso con `make logs s=agent | grep "after the end of speech"`. El criterio
   es de 3 a 5 s por segmento, con 3 s como objetivo; una línea en `WARNING` pasó de 5 s.
5. Comprobar en la base del tenant que el resultado tiene los segmentos de cada persona, en orden.

### Probar la atribución con tres personas (AGI-177, manual)

La prueba del DoD de AGI-67 se hace en una ceremonia real, con personas hablando encima unas de
otras:

1. En el `.env`, `AGILINA_ENVIRONMENT=local` y `AGILINA_DEV_START_DAILY_AFTER_SECONDS` (por
   ejemplo, 10). `make up`, `make stt` (deja el modelo cargado) y `make agent`. Conviene hacerla con
   la GPU encendida (`stt/gpu.sh`): en CPU, tres segmentos decodificados a la vez pueden agotar el
   tiempo de lectura de 10 s y perderse, y eso parecería una intervención sin atribuir.
2. Tres personas del roster del sprint activo entran a la daily desde tres dispositivos, cada una
   con audífonos (para que el micrófono de una no recoja la voz de otra).
3. Una vez iniciada la daily, siguen este guion:
   1. una persona habla sola;
   2. dos personas hablan a la vez;
   3. las tres hablan a la vez;
   4. alguien dice en voz alta el nombre de otra persona («Angélica está bloqueada»).
4. Todas salen. Al vaciarse la sala el worker entrega el resultado (`make logs s=agent` muestra
   `Result of ceremony … delivered`, con el identificador de la ceremonia).
5. En pgAdmin (URL y credenciales con `make credentials`), en la base del tenant (por ejemplo,
   `agilina_acme`):

   ```sql
   SELECT position, user_id, start_ms, end_ms
   FROM transcript_segment
   WHERE ceremony_id = '<id de la ceremonia>'
   ORDER BY position;
   ```

   Antes de concluir, `make logs s=agent | grep "was lost"` no debe mostrar nada: si se perdió
   un segmento, o la daily pasó a modo degradado, el problema es de capacidad y no de atribución,
   y la prueba se repite.

   Comprobar que cada intervención quedó con el `user_id` de quien la dijo, que las solapadas
   tienen cada una su propio hablante con tiempos que se cruzan, y que decir el nombre de otra
   persona no cambió la atribución.
6. La evidencia que va al pull request o al ticket lleva la posición, el hablante y los tiempos,
   **nunca el texto**: las transcripciones son datos personales.
